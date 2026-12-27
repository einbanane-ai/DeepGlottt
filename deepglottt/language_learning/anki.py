"""Anki decks in and out.

Import: an ``.apkg`` (or ``.colpkg``) from any Anki version: the newest packs the collection as
``collection.anki21b`` (zstd), older ones as ``collection.anki21`` or ``collection.anki2``. The
notes' fields are cleaned of HTML, sound tags, cloze marks and furigana brackets, and the field
that holds words of the language (the one whose entries resolve best, articles taken off) is
picked automatically. Each word goes by its Anki progress: cards with an interval of 21 days or
more count as known, cards being learned or reviewed are started here, new cards are queued. A
field that is a sentence containing the word is kept as the word's context. Nothing is written
before the learner confirms the preview.

Export: the learner's started and known words as a legacy ``.apkg`` (collection.anki2, which
every Anki version reads), one note per word with its reading, meaning, gender and an example,
all as new cards: Anki schedules them afresh.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import hashlib
import html
import io
import json
from pathlib import Path
import random
import re
import shutil
import sqlite3
import tempfile
import time
from uuid import uuid4
import zipfile

from deepglottt.language_learning import own_material
from deepglottt.language_learning.languages import require_language, without_article
from deepglottt.language_learning.srs import CardState
from deepglottt.language_learning.store import LanguageStore

MAX_NOTES = 20_000
KNOWN_IVL = 21  # days: an Anki interval from here counts as known
PREVIEWS: dict[str, dict] = {}  # token -> parsed deck, until confirmed (one server process)
PREVIEW_TTL = 3600
MAX_COLLECTION = 1024 * 1024 * 1024  # unpacked: a small zip must not fill the disk

# ---------- reading a package ----------


def _clean(field: str) -> str:
    text = re.sub(r"\[sound:[^\]]*\]", " ", field)
    text = re.sub(r"\{\{c\d+::(.*?)(?:::[^}]*)?\}\}", r"\1", text)
    text = re.sub(r"<br\s*/?>|<div>|</div>|<p>|</p>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r" ?([^\s\[\]]+)\[[^\]]*\]", r"\1", text)  # furigana: 漢字[かんじ] -> 漢字
    return re.sub(r"\s+", " ", text).strip()


def _unpack(packed, out, *, zstd: bool) -> None:
    if zstd:
        import zstandard

        packed = zstandard.ZstdDecompressor().stream_reader(packed, read_across_frames=True)
    size = 0
    while chunk := packed.read(1024 * 1024):
        size += len(chunk)
        if size > MAX_COLLECTION:
            raise ValueError("That Anki collection is too large to import.")
        out.write(chunk)


def _open_collection(blob: bytes) -> tuple[sqlite3.Connection, Path]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        raise ValueError("That isn't an Anki package (.apkg).") from exc
    names = set(archive.namelist())
    kinds = ("collection.anki21b", "collection.anki21", "collection.anki2")
    name = next((n for n in kinds if n in names), None)
    if name is None:
        raise ValueError("No Anki collection in that file.")
    folder = Path(tempfile.mkdtemp(prefix="deepglottt-anki-"))
    path = folder / "collection.db"
    try:
        with archive.open(name) as packed, path.open("wb") as out:
            _unpack(packed, out, zstd=name.endswith("b"))
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        if isinstance(exc, (OSError, ValueError)):
            raise
        raise ValueError("The Anki collection could not be read.") from exc
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn, folder


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def read_package(blob: bytes) -> dict:
    """{"decks": [names], "fields": {model_id: [names]}, "notes": [{"mid", "fields", "cards"}]}."""
    conn, folder = _open_collection(blob)
    try:
        tables = _tables(conn)
        if "notes" not in tables or "cards" not in tables:
            raise ValueError("No Anki collection in that file.")
        fields: dict[int, list[str]] = {}
        decks: dict[int, str] = {}
        if "notetypes" in tables and "fields" in tables:  # Anki 2.1.28+
            for row in conn.execute("SELECT ntid, ord, name FROM fields ORDER BY ntid, ord"):
                fields.setdefault(row["ntid"], []).append(row["name"])
            for row in conn.execute("SELECT id, name FROM decks"):
                decks[row["id"]] = row["name"].replace("\x1f", "::")
        else:
            col = conn.execute("SELECT models, decks FROM col").fetchone()
            for mid, model in json.loads(col["models"] or "{}").items():
                fields[int(mid)] = [
                    f["name"] for f in sorted(model["flds"], key=lambda f: f["ord"])
                ]
            for did, deck in json.loads(col["decks"] or "{}").items():
                decks[int(did)] = deck["name"]
        cards: dict[int, list[dict]] = {}
        used_decks: set[int] = set()
        # Review cards are due a number of days after the collection was made.
        created = conn.execute("SELECT crt FROM col").fetchone()[0] if "col" in tables else 0
        for row in conn.execute("SELECT nid, did, type, queue, ivl, due, odue, odid FROM cards"):
            due = row["odue"] if row["odid"] else row["due"]  # odue: lent to a filtered deck
            cards.setdefault(row["nid"], []).append(
                {
                    "type": row["type"],
                    "queue": row["queue"],
                    "ivl": row["ivl"],
                    "due": created + due * 86400 if created and row["type"] == 2 else None,
                }
            )
            used_decks.add(row["did"])
        notes = []
        for row in conn.execute(
            "SELECT id, mid, flds FROM notes ORDER BY id LIMIT ?", (MAX_NOTES,)
        ):
            notes.append(
                {
                    "mid": row["mid"],
                    "fields": [_clean(f) for f in row["flds"].split("\x1f")],
                    "cards": cards.get(row["id"], []),
                }
            )
    except sqlite3.DatabaseError as exc:
        raise ValueError("The Anki collection could not be read.") from exc
    finally:
        conn.close()
        shutil.rmtree(folder, ignore_errors=True)
    names = sorted({decks.get(d, "") for d in used_decks} - {"", "Default"})
    return {"decks": names, "fields": fields, "notes": notes}


# ---------- matching notes to words ----------


def _candidate(text: str, code: str) -> str | None:
    """A field as a single word (article taken off), or None for sentences and blanks."""
    text = text.strip(' .,;:!?¡¿"()').rstrip("'")
    if not text or len(text) > 40:
        return None
    text = without_article(text, code)
    if code == "ja":
        return text if " " not in text and len(text) <= 12 else None
    parts = text.split()
    return text if len(parts) <= 2 else None


def _progress(cards: list[dict]) -> str:
    """known | learning | new | suspended, from a note's cards (the most advanced one)."""
    live = [c for c in cards if c["queue"] != -1]
    if not live:
        return "suspended"
    if any(c["type"] == 2 and c["ivl"] >= KNOWN_IVL for c in live):
        return "known"
    if any(c["type"] in (1, 2, 3) for c in live):
        return "learning"
    return "new"


def _schedule(cards: list[dict], now: datetime) -> CardState | None:
    """Where a word already in review in Anki goes on here: due when Anki would have shown it,
    remembered about as long as its interval. None: still in its first steps."""
    reviewed = [c for c in cards if c["queue"] != -1 and c["type"] == 2 and c["ivl"] > 0]
    if not reviewed:
        return None
    card = max(reviewed, key=lambda c: c["ivl"])
    interval = timedelta(days=card["ivl"])
    due = now
    if card.get("due"):
        latest = now + interval  # a due date can't be further off than the interval itself
        due = min(datetime.fromtimestamp(card["due"], UTC), latest)
    return CardState("review", None, float(card["ivl"]), 5.0, due, due - interval)


def _best_field(
    resolver: own_material.Resolver, code: str, notes: list[dict], mid: int, count: int
) -> tuple[int, float]:
    sample = [n for n in notes if n["mid"] == mid][:300]
    best, rate = 0, 0.0
    for index in range(count):
        hits = 0
        for note in sample:
            text = note["fields"][index] if index < len(note["fields"]) else ""
            word = _candidate(text, code)
            if word and resolver.resolve(word):
                hits += 1
        share = hits / len(sample) if sample else 0.0
        if share > rate:
            best, rate = index, share
    return best, rate


def preview(store: LanguageStore, code: str, blob: bytes, filename: str = "") -> dict:
    """What importing a deck would do; keeps it for ``apply`` under the returned token."""
    require_language(code)
    store.ensure_seeded(code)
    package = read_package(blob)
    if not package["notes"]:
        raise ValueError("That deck has no notes.")
    resolver = own_material.Resolver(store, code)
    started = datetime.now(UTC)
    words: dict[str, dict] = {}
    unmatched: list[str] = []
    fields_used: list[str] = []
    order = {"known": 3, "learning": 2, "new": 1, "suspended": 0}
    for mid, names in package["fields"].items():
        if not any(n["mid"] == mid for n in package["notes"]):
            continue
        index, rate = _best_field(resolver, code, package["notes"], mid, len(names))
        if rate < 0.2:
            continue
        fields_used.append(names[index] if index < len(names) else f"#{index + 1}")
        for note in package["notes"]:
            if note["mid"] != mid:
                continue
            text = note["fields"][index] if index < len(note["fields"]) else ""
            surface = _candidate(text, code)
            word = resolver.resolve(surface) if surface else None
            if not word:
                if text:
                    unmatched.append(text[:60])
                continue
            progress = _progress(note["cards"])
            if progress == "suspended":
                continue
            # A sentence in another field that contains the word: kept as its context.
            sentence = next(
                (
                    f
                    for i, f in enumerate(note["fields"])
                    if i != index
                    and 3 <= len(f.split()) <= 40
                    and (surface.lower() in f.lower() or word["word"].lower() in f.lower())
                ),
                "",
            )
            entry = words.get(word["word"])
            if entry is None or order[progress] > order[entry["progress"]]:
                words[word["word"]] = {
                    "word": word["word"],
                    "in_deck": word["id"] is not None,
                    "progress": progress,
                    "schedule": _schedule(note["cards"], started),
                    "meaning": word["meaning"],
                    "sentence": sentence[:300] or (entry or {}).get("sentence", ""),
                    "status": word["status"],
                }
    if not words:
        raise ValueError("None of the notes look like words in this language.")
    counts = {"known": 0, "learning": 0, "new": 0}
    for entry in words.values():
        counts[entry["progress"]] += 1
    token = uuid4().hex
    now = time.time()
    for key in [k for k, v in PREVIEWS.items() if now - v["at"] > PREVIEW_TTL]:
        PREVIEWS.pop(key, None)
    source = (package["decks"][0] if package["decks"] else Path(filename).stem) or "Anki"
    PREVIEWS[token] = {
        "at": now,
        "lang": code,
        "db": str(store.db_path),  # only the account that uploaded it can import it
        "words": list(words.values()),
        "source": source[:120],
    }
    return {
        "token": token,
        "decks": package["decks"],
        "notes": len(package["notes"]),
        "fields": fields_used,
        "matched": len(words),
        "past_deck": sum(1 for w in words.values() if not w["in_deck"]),
        "counts": counts,
        "unmatched": len(unmatched),
        "unmatched_sample": unmatched[:12],
        "sample": [
            {k: w[k] for k in ("word", "meaning", "progress")} for w in list(words.values())[:12]
        ],
    }


def apply(store: LanguageStore, code: str, token: str) -> dict:
    """Bring a previewed deck in: known words marked known, started ones started, new ones queued."""
    require_language(code)
    parsed = PREVIEWS.get(token)
    if not parsed or parsed["lang"] != code or parsed.get("db") != str(store.db_path):
        raise ValueError("That import has expired. Upload the deck again.")
    PREVIEWS.pop(token, None)
    resolver = own_material.Resolver(store, code)
    now = datetime.now(UTC)
    done = {"known": 0, "learning": 0, "queued": 0, "kept": 0}
    contexts: list[tuple] = []
    queue: list[str] = []
    cards: list[tuple[str, str, CardState | None]] = []
    found = [(e, w) for e in parsed["words"] if (w := resolver._word(e["word"]))]
    idents = own_material.word_ids(store, code, [w for _entry, w in found])
    for (entry, word), ident in zip(found, idents, strict=True):
        if entry["sentence"]:
            contexts.append((ident, entry["sentence"], parsed["source"], now.isoformat()))
        current = word.get("status")
        if entry["progress"] == "known" and current != "known":
            cards.append((ident, "known", None))
            done["known"] += 1
        elif entry["progress"] == "learning" and current not in ("learning", "known"):
            cards.append((ident, "learning", entry["schedule"]))
            done["learning"] += 1
        elif entry["progress"] == "new" and not current:
            queue.append(ident)
        else:
            done["kept"] += 1  # already as far along here
    store.import_cards(code, cards)
    own_material.ensure_schema(store)
    with store.connect() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO word_contexts(lexeme_id, text, source, created_at) VALUES (?,?,?,?)",
            contexts,
        )
    done["queued"] = store.queue(queue) if queue else 0
    return done


# ---------- export ----------

ANKI_SCHEMA = """
CREATE TABLE col (id integer primary key, crt integer not null, mod integer not null,
  scm integer not null, ver integer not null, dty integer not null, usn integer not null,
  ls integer not null, conf text not null, models text not null, decks text not null,
  dconf text not null, tags text not null);
CREATE TABLE notes (id integer primary key, guid text not null, mid integer not null,
  mod integer not null, usn integer not null, tags text not null, flds text not null,
  sfld integer not null, csum integer not null, flags integer not null, data text not null);
CREATE TABLE cards (id integer primary key, nid integer not null, did integer not null,
  ord integer not null, mod integer not null, usn integer not null, type integer not null,
  queue integer not null, due integer not null, ivl integer not null, factor integer not null,
  reps integer not null, lapses integer not null, left integer not null, odue integer not null,
  odid integer not null, flags integer not null, data text not null);
CREATE TABLE revlog (id integer primary key, cid integer not null, usn integer not null,
  ease integer not null, ivl integer not null, lastIvl integer not null, factor integer not null,
  time integer not null, type integer not null);
CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
CREATE INDEX ix_notes_usn on notes (usn);
CREATE INDEX ix_cards_usn on cards (usn);
CREATE INDEX ix_revlog_usn on revlog (usn);
CREATE INDEX ix_cards_nid on cards (nid);
CREATE INDEX ix_cards_sched on cards (did, queue, due);
CREATE INDEX ix_revlog_cid on revlog (cid);
CREATE INDEX ix_notes_csum on notes (csum);
"""
EXPORT_FIELDS = ["Word", "Reading", "Meaning", "Gender", "Example", "Translation"]
CSS = (
    ".card { font-family: -apple-system, 'Hiragino Sans', sans-serif; font-size: 22px;"
    " text-align: center; color: #222; background: #fff; }\n"
    ".word { font-size: 40px; } .reading, .gender { color: #888; font-size: 18px; }\n"
    ".example { margin-top: 18px; font-size: 18px; } .translation { color: #888; font-size: 15px; }\n"
)
FRONT = '<div class="word">{{Word}}</div>'
BACK = (
    '{{FrontSide}}<hr id="answer">'
    '{{#Reading}}<div class="reading">{{Reading}}</div>{{/Reading}}'
    '{{#Gender}}<div class="gender">{{Gender}}</div>{{/Gender}}'
    "<div>{{Meaning}}</div>"
    '{{#Example}}<div class="example">{{Example}}</div>'
    '<div class="translation">{{Translation}}</div>{{/Example}}'
)
GENDER = {"m": "masculine", "f": "feminine", "n": "neuter", "c": "common"}


def _guid() -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&()*+,-./:;<=>?@[]^_`{|}~"
    return "".join(random.choice(alphabet) for _ in range(10))


def _csum(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _export_rows(store: LanguageStore, code: str) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word, l.data, c.status FROM cards c JOIN lexemes l ON l.id=c.lexeme_id "
            "WHERE c.lang=? AND c.status IN ('learning', 'known') AND l.pos != 'kana' ORDER BY l.rank",
            (code,),
        ).fetchall()
    out = []
    for row in rows:
        data = json.loads(row["data"])
        glosses = [g.get("text", "") for g in data.get("glosses") or [] if g.get("text")]
        example = (data.get("examples") or [{}])[0]
        out.append(
            {
                "Word": row["word"],
                "Reading": data.get("reading") if data.get("reading") != row["word"] else "",
                "Meaning": "; ".join(glosses[:3]),
                "Gender": GENDER.get(data.get("gender") or "", data.get("gender") or ""),
                "Example": example.get("text", ""),
                "Translation": example.get("en", ""),
                "status": row["status"],
            }
        )
    return out


def export(store: LanguageStore, code: str, deck_name: str) -> tuple[bytes, int]:
    """(an .apkg of the learner's words, how many)."""
    require_language(code)
    rows = _export_rows(store, code)
    if not rows:
        raise ValueError("There are no started words to export yet.")
    now = int(time.time())
    millis = now * 1000
    model_id = 1_700_000_000_000 + int(
        hashlib.sha1(f"deepglottt-{code}".encode()).hexdigest()[:6], 16
    )
    deck_id = model_id + 1
    model = {
        "id": model_id,
        "name": "DeepGlottt word",
        "type": 0,
        "mod": now,
        "usn": -1,
        "sortf": 0,
        "did": deck_id,
        "tmpls": [
            {
                "name": "Word",
                "ord": 0,
                "qfmt": FRONT,
                "afmt": BACK,
                "did": None,
                "bqfmt": "",
                "bafmt": "",
            }
        ],
        "flds": [
            {
                "name": n,
                "ord": i,
                "sticky": False,
                "rtl": False,
                "font": "Arial",
                "size": 20,
                "media": [],
            }
            for i, n in enumerate(EXPORT_FIELDS)
        ],
        "css": CSS,
        "latexPre": "\\documentclass[12pt]{article}\n\\special{papersize=3in,5in}\n\\begin{document}\n",
        "latexPost": "\\end{document}",
        "tags": [],
        "vers": [],
        "req": [[0, "any", [0]]],
    }

    def deck(ident: int, name: str) -> dict:
        return {
            "id": ident,
            "name": name,
            "desc": "",
            "mod": now,
            "usn": -1,
            "collapsed": False,
            "newToday": [0, 0],
            "revToday": [0, 0],
            "lrnToday": [0, 0],
            "timeToday": [0, 0],
            "dyn": 0,
            "conf": 1,
            "extendNew": 10,
            "extendRev": 50,
        }

    dconf = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": 0,
            "usn": 0,
            "dyn": False,
            "maxTaken": 60,
            "timer": 0,
            "autoplay": True,
            "replayq": True,
            "new": {
                "delays": [1, 10],
                "ints": [1, 4, 7],
                "initialFactor": 2500,
                "order": 1,
                "perDay": 20,
                "bury": False,
                "separate": True,
            },
            "rev": {
                "perDay": 200,
                "ease4": 1.3,
                "fuzz": 0.05,
                "maxIvl": 36500,
                "ivlFct": 1,
                "minSpace": 1,
                "bury": False,
            },
            "lapse": {"delays": [10], "mult": 0, "minInt": 1, "leechFails": 8, "leechAction": 0},
        }
    }
    conf = {
        "activeDecks": [1],
        "curDeck": 1,
        "newSpread": 0,
        "collapseTime": 1200,
        "timeLim": 0,
        "estTimes": True,
        "dueCounts": True,
        "curModel": None,
        "nextPos": len(rows) + 1,
        "sortType": "noteFld",
        "sortBackwards": False,
        "addToCur": True,
    }
    folder = Path(tempfile.mkdtemp(prefix="deepglottt-anki-"))
    path = folder / "collection.anki2"
    try:
        conn = sqlite3.connect(path)
        conn.executescript(ANKI_SCHEMA)
        conn.execute(
            "INSERT INTO col VALUES (1,?,?,?,11,0,0,0,?,?,?,?,?)",
            (
                now - now % 86400,
                millis,
                millis,
                json.dumps(conf),
                json.dumps({str(model_id): model}),
                json.dumps(
                    {
                        "1": deck(1, "Default"),
                        str(deck_id): deck(deck_id, deck_name[:100] or "DeepGlottt"),
                    }
                ),
                json.dumps(dconf),
                "{}",
            ),
        )
        for position, row in enumerate(rows):
            note_id, card_id = millis + position * 2, millis + position * 2 + 1
            fields = [html.escape(row[name] or "") for name in EXPORT_FIELDS]
            tags = f" deepglottt {row['status']} "
            conn.execute(
                "INSERT INTO notes VALUES (?,?,?,?,?,?,?,?,?,0,'')",
                (
                    note_id,
                    _guid(),
                    model_id,
                    now,
                    -1,
                    tags,
                    "\x1f".join(fields),
                    fields[0],
                    _csum(row["Word"]),
                ),
            )
            conn.execute(
                "INSERT INTO cards VALUES (?,?,?,0,?,-1,0,0,?,0,0,0,0,0,0,0,0,'')",
                (card_id, note_id, deck_id, now, position + 1),
            )
        conn.commit()
        conn.close()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(path, "collection.anki2")
            archive.writestr("media", "{}")
        return buffer.getvalue(), len(rows)
    finally:
        for item in folder.iterdir():
            item.unlink()
        folder.rmdir()
