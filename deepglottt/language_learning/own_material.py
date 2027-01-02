"""Learning from the learner's own material: Kindle lookups, pasted texts and subtitles.

Every source comes down to the same steps:

1. split the text into words (Japanese: longest known word first, with conjugations undone);
2. map each surface form to a dictionary word: the starter deck, then the look-up dictionary
   (``data/dict/<code>.json.gz``, built by ``scripts/build_dictionary.py``: ~25,000 more words
   and an index from inflected forms such as "ging" to their word);
3. keep the words the learner doesn't know yet, most useful first, each with the sentence it
   came from;
4. on "add", queue them as new words (a word past the deck gets its own card) and keep the
   sentence, which the card then shows under "From your reading".
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from functools import cache
import gzip
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import uuid

from deepglottt.language_learning.store import LanguageStore, lexeme_id

DATA = Path(__file__).parent / "data" / "dict"
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
JAPANESE = re.compile(r"[぀-ヿ一-鿿㐀-䶿々ー]+")
SENTENCE_END = re.compile(r"(?<=[.!?…。！？])\s*")
MAX_TEXT = 60_000
MAX_WORDS = 200
# A word is "at your level" up to this rank (the next words a learner meets).
# Closed-class words: learned from use, not worth a pick or a pre-teach slot.
FUNCTION_POS = {"article", "det", "pron", "prep", "postp", "conj", "particle", "contraction"}
LEVEL_REACH = {
    "A0": 1500,
    "A1": 2500,
    "A2": 4000,
    "B1": 7000,
    "B2": 12000,
    "C1": 20000,
    "C2": 30000,
}
OWN = "own"

SCHEMA = """
CREATE TABLE IF NOT EXISTS word_contexts (
    lexeme_id TEXT NOT NULL,
    text TEXT NOT NULL,
    source TEXT NOT NULL,           -- book title, file name or "pasted text"
    created_at TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, text)
);
"""


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(UTC).isoformat()


# ---------- dictionary ----------


@cache
def dictionary(code: str) -> dict:
    path = DATA / f"{code}.json.gz"
    if not path.exists():
        return {"words": {}, "forms": {}, "lower": {}}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    data["lower"] = {}
    for word in data["words"]:
        data["lower"].setdefault(word.casefold(), word)
    return data


@cache
def _deck_forms(code: str) -> dict[str, list[str]]:
    """Inflected forms of the deck's words from the forms trainer's tables."""
    from deepglottt.language_learning import inflection

    out: dict[str, list[str]] = defaultdict(list)
    for word, entry in inflection.tables(code).items():
        if code == "ja":
            for para in inflection.PARADIGMS["ja"]:
                for forms in inflection.cells(code, word, para).values():
                    for form in forms:
                        out[form].append(word)
            continue
        for table in (entry.get("tables") or {}).values():
            for forms in table.values():
                for form in forms:
                    key = form.split()[-1].casefold()  # "habe gemacht" -> "gemacht"
                    if word not in out[key]:
                        out[key].append(word)
    return dict(out)


# Japanese endings and the dictionary endings they may come from (godan, ichidan, する, い-adj).
JA_ENDINGS: list[tuple[str, tuple[str, ...]]] = [
    ("ませんでした", ("る", "う", "く", "ぐ", "す", "つ", "ぬ", "ぶ", "む")),
    ("なかった", ("る", "う", "く", "ぐ", "す", "つ", "ぬ", "ぶ", "む")),
    ("くなかった", ("い",)),
    ("かった", ("い",)),
    ("くない", ("い",)),
    ("くて", ("い",)),
    ("ました", ("る",)),
    ("ません", ("る",)),
    ("ます", ("る",)),
    ("ない", ("る",)),
    ("った", ("う", "つ", "る", "く")),
    ("って", ("う", "つ", "る", "く")),
    ("んだ", ("ぬ", "ぶ", "む")),
    ("んで", ("ぬ", "ぶ", "む")),
    ("いた", ("く",)),
    ("いて", ("く",)),
    ("いだ", ("ぐ",)),
    ("いで", ("ぐ",)),
    ("した", ("す", "する")),
    ("して", ("す", "する")),
    ("た", ("る",)),
    ("て", ("る",)),
]
I_ROW = dict(zip("いきぎしちにびみり", "うくぐすつぬぶむる", strict=True))
A_ROW = dict(zip("わかがさたなばまら", "うくぐすつぬぶむる", strict=True))


def ja_candidates(surface: str) -> list[str]:
    """Dictionary forms a conjugated Japanese word may come from (食べました -> 食べる)."""
    out = []
    for ending, bases in JA_ENDINGS:
        if not surface.endswith(ending) or len(surface) <= len(ending):
            continue
        stem = surface[: -len(ending)]
        out += [stem + b for b in bases]
        # godan: 書きます -> 書く, 書かない -> 書く
        if ending in ("ます", "ました", "ません", "ませんでした") and stem[-1:] in I_ROW:
            out.append(stem[:-1] + I_ROW[stem[-1]])
        if ending in ("ない", "なかった") and stem[-1:] in A_ROW:
            out.append(stem[:-1] + A_ROW[stem[-1]])
    return out


class Resolver:
    """Surface form -> dictionary word, for one language and one learner's store."""

    def __init__(self, store: LanguageStore, code: str) -> None:
        self.store = store
        self.code = code
        self._resolved: dict[tuple[str, bool], dict | None] = {}
        self.dict = dictionary(code)
        self.deck_forms = _deck_forms(code)
        with store.connect() as conn:
            rows = conn.execute(
                "SELECT l.id, l.word, l.rank, l.pos, l.data, c.status FROM deck_words l "
                "LEFT JOIN cards c ON c.lexeme_id=l.id WHERE l.lang=? AND l.pos!='kana'",
                (code,),
            ).fetchall()
        self.deck: dict[str, dict] = {}
        self.deck_lower: dict[str, str] = {}
        for row in rows:
            data = json.loads(row["data"])
            entry = {
                "id": row["id"],
                "word": row["word"],
                "rank": row["rank"],
                "pos": row["pos"],
                "meaning": "; ".join(g.get("text", "") for g in (data.get("glosses") or [])[:2]),
                "status": row["status"],
                "reading": data.get("reading") or "",
            }
            for key in {row["word"], data.get("key") or row["word"], data.get("reading") or ""}:
                if key and (key not in self.deck or row["rank"] < self.deck[key]["rank"]):
                    self.deck[key] = entry
            self.deck_lower.setdefault(row["word"].casefold(), row["word"])

    def known_surface(self, surface: str) -> bool:
        return (
            surface in self.deck
            or surface in self.dict["words"]
            or surface in self.dict["forms"]
            or surface in self.deck_forms
        )

    def _word(self, word: str) -> dict | None:
        if word in self.deck:
            return self.deck[word]
        lowered = word.casefold()
        # An exact-case dictionary word (Laden, the shop) before a deck word of other case (laden).
        if lowered in self.deck_lower and word not in self.dict["words"]:
            return self.deck[self.deck_lower[lowered]]
        found = self.dict["words"].get(word) or (
            self.dict["words"].get(self.dict["lower"].get(lowered, ""))
        )
        if found:
            name = word if word in self.dict["words"] else self.dict["lower"][lowered]
            rank, pos, meaning, gender, reading = found
            return {
                "id": None,
                "word": name,
                "rank": rank,
                "pos": pos,
                "meaning": meaning,
                "status": None,  # a word already added would have been found in the deck
                "gender": gender,
                "reading": reading,
            }
        return None

    def resolve(self, surface: str, noun: bool = False) -> dict | None:
        """``_resolve``, remembered: texts say the same words again and again."""
        key = (surface, noun)
        if key not in self._resolved:
            self._resolved[key] = self._resolve(surface, noun)
        return self._resolved[key]

    def _resolve(self, surface: str, noun: bool) -> dict | None:
        """The dictionary word behind a surface form. When it could be several, a closed-class
        reading wins (German "einen" is ein, not the verb einen), then the word itself unless an
        inflected reading is far more common (French "as" is avoir; "leer" and Dutch "huis" stay
        themselves: a word's rank counts all its forms, so inflected readings look commoner).
        ``noun``: a German word capitalised mid-sentence, so a noun (Laden, not laden)."""
        lowered = surface.casefold()
        targets = [
            *(self.deck_forms.get(lowered) or self.deck_forms.get(surface) or []),
            *(self.dict["forms"].get(lowered) or self.dict["forms"].get(surface) or []),
        ]
        forms = [w for w in (self._word(t) for t in dict.fromkeys(targets)) if w]
        direct = self._word(surface)
        if noun:
            forms = [w for w in forms if w["word"][:1].isupper()]
            if direct and not direct["word"][:1].isupper():
                direct = None
        forms = [w for w in forms if not direct or w["word"] != direct["word"]]
        if direct and (direct["pos"] in FUNCTION_POS or self.code == "ja"):
            return direct  # "dans" is dans, "tu" is tu; Japanese forms are only conjugations
        closed = [w for w in forms if w["pos"] in FUNCTION_POS or w["pos"] == "num"]
        if closed:
            return min(closed, key=lambda w: w["rank"])
        if forms:
            best = min(forms, key=lambda w: w["rank"])
            if not direct or best["rank"] * 10 < direct["rank"]:
                return best
        if direct:
            return direct
        if self.code == "ja":
            found = [w for w in (self._word(c) for c in ja_candidates(surface)) if w]
            if found:
                return min(found, key=lambda w: w["rank"])
        return None


def own_id(code: str, word: str) -> str:
    return lexeme_id(code, f"{OWN}:{word}")


# ---------- text ----------


def split_sentences(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        out += [s.strip() for s in SENTENCE_END.split(line) if s.strip()]
    return out


def tokens(resolver: Resolver, sentence: str) -> list[str]:
    if resolver.code != "ja":
        return WORD.findall(sentence)
    out = []
    for run in JAPANESE.findall(sentence):
        i = 0
        while i < len(run):
            for size in range(min(10, len(run) - i), 0, -1):
                piece = run[i : i + size]
                if resolver.known_surface(piece) or (
                    size > 1 and any(resolver._word(c) for c in ja_candidates(piece))
                ):
                    out.append(piece)
                    i += size
                    break
            else:
                i += 1  # no word starts here
    return out


def analyze(store: LanguageStore, code: str, text: str) -> dict:
    """The words in a text the learner doesn't know yet, most useful first, each with its
    first sentence; and how much of the text they already know."""
    text = text[:MAX_TEXT]
    store.ensure_seeded(code)
    resolver = Resolver(store, code)
    level = store.profile(code).get("level", "A1")
    reach = LEVEL_REACH.get(level, 4000)
    found: dict[str, dict] = {}
    total = familiar = 0
    for sentence in split_sentences(text):
        for index, surface in enumerate(tokens(resolver, sentence)):
            noun = code == "de" and index > 0 and surface[:1].isupper()
            word = resolver.resolve(surface, noun=noun)
            if word is None:
                continue
            total += 1
            if word["status"] in ("learning", "known", "skipped"):
                familiar += 1
                continue
            entry = found.setdefault(
                word["word"],
                {
                    "word": word["word"],
                    "lexeme_id": word["id"],
                    "in_deck": word["id"] is not None,
                    "rank": word["rank"],
                    "pos": word["pos"],
                    "meaning": word["meaning"],
                    "reading": word.get("reading") or "",
                    "count": 0,
                    "seen_as": [],
                    "sentence": sentence[:300],
                    "at_level": word["rank"] <= reach and word["pos"] not in FUNCTION_POS,
                },
            )
            entry["count"] += 1
            if (
                surface.casefold() != word["word"].casefold()
                and surface not in entry["seen_as"]
                and len(entry["seen_as"]) < 3
            ):
                entry["seen_as"].append(surface)
    words = sorted(found.values(), key=lambda w: (not w["at_level"], w["rank"], -w["count"]))
    return {
        "words": words[:MAX_WORDS],
        "unknown": len(found),
        "tokens": total,
        "known_share": round(familiar / total, 3) if total else None,
        "level": level,
    }


# ---------- adding words ----------


def add_words(store: LanguageStore, code: str, items: list[dict], source: str) -> dict:
    """Queue words as new cards, each with the sentence it came from."""
    store.ensure_seeded(code)
    ensure_schema(store)
    resolver = Resolver(store, code)
    found, sentences = [], []
    for item in items[:MAX_WORDS]:
        word = resolver._word(str(item.get("word") or "").strip())
        if not word:
            continue
        found.append(word)
        sentences.append(str(item.get("sentence") or "").strip()[:300])
    ids, now = word_ids(store, code, found), _now()
    contexts = [
        (ident, sentence, source[:120] or "your material", now)
        for ident, sentence in zip(ids, sentences, strict=True)
        if sentence
    ]
    with store.connect() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO word_contexts(lexeme_id, text, source, created_at) VALUES (?,?,?,?)",
            contexts,
        )
    queued = store.queue(ids)
    return {"added": len(ids), "queued": queued}


def word_ids(store: LanguageStore, code: str, words: list[dict]) -> list[str]:
    """The id of each resolved word; words past the deck get their own card first."""
    rows = [_own_row(code, w) for w in words if not w["id"]]
    if rows:
        with store.connect() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO lexemes(id, lang, word, rank, pos, data) VALUES (?,?,?,?,?,?)",
                rows,
            )
    return [w["id"] or own_id(code, w["word"]) for w in words]


def _own_row(code: str, word: dict) -> tuple:
    glosses = [
        {"text": part.strip(), "tags": [], "pos": word["pos"]}
        for part in (word["meaning"] or "—").split("; ")
        if part.strip()
    ]
    data = {
        "word": word["word"],
        "pos": word["pos"],
        "glosses": glosses or [{"text": "—", "tags": [], "pos": word["pos"]}],
        "source": OWN,
    }
    if word.get("gender"):
        data["gender"] = word["gender"]
    if word.get("reading"):
        data["reading"] = word["reading"]
    return (
        own_id(code, word["word"]),
        code,
        word["word"],
        word["rank"],
        word["pos"],
        json.dumps(data, ensure_ascii=False),
    )


def contexts(store: LanguageStore, ids: list[str]) -> dict[str, list[dict]]:
    if not ids:
        return {}
    ensure_schema(store)
    marks = ",".join("?" for _ in ids)
    with store.connect() as conn:
        rows = conn.execute(
            f"SELECT lexeme_id, text, source FROM word_contexts WHERE lexeme_id IN ({marks}) "
            "ORDER BY created_at DESC",
            ids,
        ).fetchall()
    out: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if len(out[row["lexeme_id"]]) < 2:
            out[row["lexeme_id"]].append({"text": row["text"], "source": row["source"]})
    return out


def with_contexts(store: LanguageStore, cards: list[dict]) -> list[dict]:
    found = contexts(store, [c["id"] for c in cards if c.get("id")])
    for card in cards:
        if card.get("id") in found:
            card["contexts"] = found[card["id"]]
    return cards


# ---------- keeping a text as a reading ----------


def keep_as_reading(
    store: LanguageStore, code: str, title: str, text: str, words: list[dict]
) -> str:
    """Save a pasted text in Read, with its unknown words as the glossary."""
    from deepglottt.language_learning import graded_reading

    graded_reading.ensure_schema(store)
    reading_id = uuid.uuid4().hex[:12]
    glossary = [
        {
            "form": (w.get("seen_as") or [w["word"]])[0],
            "lemma": w["word"],
            "meaning": w.get("meaning", ""),
        }
        for w in words[:80]
    ]
    data = {
        "title": title[:120] or text[:40],
        "text": text[:20_000],
        "glossary": glossary,
        "questions": [],
    }
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO readings(id, lang, topic, level, session_id, data, source, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                reading_id,
                code,
                OWN,
                store.profile(code).get("level", "A1"),
                None,
                json.dumps(data, ensure_ascii=False),
                OWN,
                _now(),
            ),
        )
    return reading_id


# ---------- Kindle ----------


def _sentence_around(before: str, word: str, after: str) -> str:
    before = re.split(r"[.!?…。！？]\s", before or "")[-1]
    after_part = re.split(r"(?<=[.!?…。！？])\s", after or "")[0]
    return " ".join(f"{before}{word}{after_part}".split())[:300]


def read_vocabulary(blob: bytes, code: str) -> dict:
    """Words looked up on an e-reader: KOReader's vocabulary builder
    (``koreader/settings/vocabulary_builder.sqlite3``) or the Kindle's own ``vocab.db``."""
    with tempfile.NamedTemporaryFile(suffix=".sqlite3") as handle:
        handle.write(blob)
        handle.flush()
        try:
            conn = sqlite3.connect(f"file:{handle.name}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            tables = {
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        except sqlite3.DatabaseError as exc:
            raise ValueError("That file isn't a vocabulary database.") from exc
        try:
            if "vocabulary" in tables:
                rows = conn.execute(
                    "SELECT v.word, v.prev_context, v.next_context, v.create_time, t.name AS book "
                    "FROM vocabulary v LEFT JOIN title t ON t.id=v.title_id ORDER BY v.create_time"
                ).fetchall()
                items = [
                    {
                        "word": r["word"],
                        "sentence": _sentence_around(
                            r["prev_context"], r["word"], r["next_context"]
                        ),
                        "book": r["book"] or "",
                    }
                    for r in rows
                ]
                kind = "koreader"
            elif {"LOOKUPS", "WORDS"} <= tables:
                rows = conn.execute(
                    "SELECT w.word, w.stem, w.lang, l.usage, b.title AS book FROM LOOKUPS l "
                    "JOIN WORDS w ON w.id=l.word_key LEFT JOIN BOOK_INFO b ON b.id=l.book_key "
                    "ORDER BY l.timestamp"
                ).fetchall()
                items = [
                    {
                        "word": r["stem"] or r["word"],
                        "sentence": " ".join((r["usage"] or "").split())[:300],
                        "book": r["book"] or "",
                    }
                    for r in rows
                    if (r["lang"] or code).split("-")[0] == code
                ]
                kind = "kindle"
            else:
                raise ValueError("That file isn't a KOReader or Kindle vocabulary database.")
        except sqlite3.DatabaseError as exc:  # another version's columns, or a damaged file
            raise ValueError("That vocabulary database could not be read.") from exc
        finally:
            conn.close()
    return {"kind": kind, "items": items}


def lookups(store: LanguageStore, code: str, blob: bytes) -> dict:
    """Looked-up words, each mapped to its dictionary word; ones already known are left out."""
    found = read_vocabulary(blob, code)
    store.ensure_seeded(code)
    resolver = Resolver(store, code)
    words: dict[str, dict] = {}
    unmatched = 0
    for item in found["items"]:
        surface = (item["word"] or "").strip()
        word = resolver.resolve(surface)
        if word is None:
            unmatched += 1
            continue
        if word["status"] in ("learning", "known", "skipped") or word["word"] in words:
            continue
        words[word["word"]] = {
            "word": word["word"],
            "lexeme_id": word["id"],
            "in_deck": word["id"] is not None,
            "rank": word["rank"],
            "pos": word["pos"],
            "meaning": word["meaning"],
            "reading": word.get("reading") or "",
            "seen_as": [surface] if surface.casefold() != word["word"].casefold() else [],
            "sentence": item["sentence"],
            "book": item["book"],
            "count": 1,
            "at_level": True,
        }
    return {
        "kind": found["kind"],
        "looked_up": len(found["items"]),
        "unmatched": unmatched,
        "words": list(words.values())[-MAX_WORDS:][::-1],  # the latest lookups first
    }


# ---------- subtitles ----------

SRT_TIME = re.compile(r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->")
TAGS = re.compile(r"<[^>]+>|\{[^}]+\}")


def subtitle_text(raw: str) -> str:
    """The spoken lines of an .srt or .vtt file, one cue per line."""
    lines, cue = [], []
    for line in raw.replace("﻿", "").splitlines():
        stripped = line.strip()
        if not stripped:
            if cue:
                lines.append(" ".join(cue))
                cue = []
            continue
        if stripped.isdigit() or SRT_TIME.match(stripped) or stripped.startswith("WEBVTT"):
            continue
        cue.append(TAGS.sub("", stripped).lstrip("-– ").strip())
    if cue:
        lines.append(" ".join(cue))
    return "\n".join(line for line in lines if line)


# Encodings subtitle files come in when they aren't Unicode, by language.
OLD_ENCODINGS = {"ja": ("euc_jp", "cp932"), "pl": ("cp1250",)}


def decode_subtitles(blob: bytes, code: str) -> str:
    """The text of a subtitle file. Many are saved in an old Windows or Japanese encoding."""
    if blob.startswith((b"\xff\xfe", b"\xfe\xff")):
        return blob.decode("utf-16", errors="replace")
    for encoding in ("utf-8-sig", *OLD_ENCODINGS.get(code, ("cp1252",))):
        try:
            return blob.decode(encoding)
        except UnicodeDecodeError:
            continue
    return blob.decode("utf-8", errors="replace")


PRETEACH = 20


def subtitles(store: LanguageStore, code: str, raw: str) -> dict:
    """An episode's most useful unknown words: common ones that come up, said at least once."""
    text = subtitle_text(raw)
    if not text:
        raise ValueError("No subtitle lines found in that file.")
    result = analyze(store, code, text)
    useful = sorted(
        (
            w
            for w in result["words"]
            if w["pos"] not in FUNCTION_POS and (w["at_level"] or w["count"] >= 3)
        ),
        key=lambda w: w["rank"] - 400 * min(w["count"], 5),
    )
    return {**result, "lines": text.count("\n") + 1, "preteach": useful[:PRETEACH]}
