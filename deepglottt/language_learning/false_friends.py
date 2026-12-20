"""Corrections to the decks' false-friend links, and false friends between target languages.

The seed builder calls a word a false friend when it is spelled like an English word but its
dictionary meanings don't contain that English word. That misses synonyms: Polish *mama*
("mum, mother") and *super* ("great") mean what the English words mean. Each false-friend link
was checked once (scripts/audit_false_friends.py) and the verdicts live in
data/false_friend_audit.json; a link judged "same" becomes a same-meaning English cognate.
The builder applies this to every seed it writes, so a rebuild keeps the corrections.

False friends *between* the learner's languages (v1.3) work the same way. Candidates are pairs
across the decks that look alike: the seed builder's same-spelling look-alikes, relatives whose
dictionary meanings share no word, and close spellings (``skeleton``: German *Gericht* and Dutch
*gedicht*). Each pair was judged once (data/cross_false_friend_audit.json): *false_friend* when a
learner could take one for the other and their main meanings clearly differ, *same* when the
meanings match, *unlike* when they wouldn't be confused. A *false_friend* pair gets a
``false_friend`` link on both words, naming the other language, so the card warns and the
mix-up drills use it.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata

AUDIT_PATH = Path(__file__).with_name("data") / "false_friend_audit.json"
SAME = "same"
FALSE_FRIEND = "false_friend"


def audit_key(code: str, word: str, term: str) -> str:
    return f"{code}|{word}|{term}"


def load_audit(path: Path = AUDIT_PATH) -> dict[str, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def apply_audit(code: str, rows: list[dict], audit: dict[str, str] | None = None) -> int:
    """Turn audited same-meaning "false friends" into same-meaning cognates; returns how many."""
    audit = load_audit() if audit is None else audit
    changed = 0
    for row in rows:
        links = row.get("links") or []
        for index, link in enumerate(links):
            if link.get("kind") != FALSE_FRIEND or link.get("lang") != "en":
                continue
            if audit.get(audit_key(code, row["word"], link.get("term") or "")) == SAME:
                links[index] = {
                    "kind": "cognate",
                    "lang": link["lang"],
                    "term": link["term"],
                    "same": True,
                }
                changed += 1
    return changed


# ---------- false friends between target languages ----------

CROSS_AUDIT_PATH = Path(__file__).with_name("data") / "cross_false_friend_audit.json"
# Japanese is written in another script, so nothing in it looks like a word in the others.
CROSS_CODES = ("de", "fr", "pl", "nl")
UNLIKE = "unlike"
CROSS_VERDICTS = {FALSE_FRIEND, SAME, UNLIKE}
CONTENT_POS = {"noun", "verb", "adj", "adv"}
MIN_SIMILAR = 0.75  # close spellings must also be this alike before normalising
MAX_PER_WORD = 3  # false friends shown on one card
STOP_WORDS = {
    "to", "a", "the", "of", "be", "one", "an", "in", "or", "and", "for", "with", "as", "on", "at",
    "by", "is", "it", "s",
}  # fmt: skip
# Spellings that sound alike across German, Dutch, French and Polish.
SOUND_ALIKE = (
    ("sch", "s"), ("ij", "ei"), ("ie", "i"), ("qu", "k"), ("ph", "f"), ("th", "t"), ("sz", "s"),
    ("cz", "c"), ("ch", "k"), ("ck", "k"), ("oe", "u"), ("ou", "u"), ("y", "i"), ("w", "v"),
    ("c", "k"), ("z", "s"), ("ł", "l"),
)  # fmt: skip


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().lstrip("*"))
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def gloss_words(row: dict) -> set[str]:
    words: set[str] = set()
    for gloss in row.get("glosses", []):
        words.update(re.findall(r"[a-z]+", fold(gloss["text"])))
    return words - STOP_WORDS


def short_gloss(row: dict) -> str:
    text = row["glosses"][0]["text"] if row.get("glosses") else ""
    return re.sub(r"\s*\(.*?\)", "", text).split(";")[0].strip()[:60]


def skeleton(word: str) -> str:
    """A rough sound shape: alike spellings merged, double letters and infinitive endings off."""
    text = fold(word)
    for a, b in SOUND_ALIKE:
        text = text.replace(a, b)
    text = re.sub(r"(.)\1+", r"\1", text)
    return re.sub(r"(en|er|ir|re|ac|ic|yc|e)$", "", text)


def one_edit(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def similar(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, fold(a), fold(b)).ratio()


def row_id(code: str, row: dict) -> str:
    return f"{code}:{row.get('key') or row['word']}"


def cross_key(code: str, word: str, other_code: str, other_word: str) -> str:
    """One key per pair, whichever side it is seen from."""
    first, second = sorted(((code, word), (other_code, other_word)))
    return f"{first[0]}|{first[1]}|{second[0]}|{second[1]}"


def load_cross_audit(path: Path = CROSS_AUDIT_PATH) -> dict[str, str]:
    return load_audit(path)


def cross_candidates(
    decks: dict[str, list[dict]], audit: dict[str, str] | None = None
) -> list[dict]:
    """Look-alike pairs across the decks not judged yet (all of them with ``audit=None``)."""
    audit = {} if audit is None else audit
    codes = [c for c in CROSS_CODES if c in decks]
    by_id = {row_id(c, r): (c, r) for c in codes for r in decks[c]}
    found: dict[str, dict] = {}

    def offer(code: str, row: dict, other_code: str, other: dict, source: str) -> None:
        key = cross_key(code, row["word"], other_code, other["word"])
        if key in audit or key in found or fold(row["word"]) == "" or row.get("pos") == "kana":
            return
        (c1, w1), (c2, w2) = sorted(
            ((code, row), (other_code, other)), key=lambda x: (x[0], x[1]["word"])
        )
        found[key] = {"key": key, "source": source,
                      "a": {"code": c1, "word": w1["word"], "glosses": _glosses(w1)},
                      "b": {"code": c2, "word": w2["word"], "glosses": _glosses(w2)}}  # fmt: skip

    # 1. The builder's links: same spelling (unrelated), or relatives whose meanings share no word.
    for code in codes:
        for row in decks[code]:
            for link in row.get("links") or []:
                if link.get("lang") not in codes or link.get("target") not in by_id:
                    continue
                other_code, other = by_id[link["target"]]
                if link["kind"] == "look_alike" and len(fold(row["word"])) >= 2:
                    offer(code, row, other_code, other, "look_alike")
                elif link["kind"] == "shared" and not (gloss_words(row) & gloss_words(other)):
                    offer(code, row, other_code, other, "shared")
    # 2. Close spellings: the same sound shape, or one letter apart in longer words.
    shapes: dict[str, dict[str, list[dict]]] = {c: {} for c in codes}
    for code in codes:
        for row in decks[code]:
            if row.get("pos") in CONTENT_POS and len(fold(row["word"])) >= 4:
                shapes[code].setdefault(skeleton(row["word"]), []).append(row)
    for i, code in enumerate(codes):
        for other_code in codes[i + 1 :]:
            theirs = shapes[other_code]
            for shape, rows in shapes[code].items():
                if len(shape) < 3:
                    continue
                near = [shape] + (
                    [s for s in theirs if s != shape and one_edit(shape, s)]
                    if len(shape) >= 5
                    else []
                )
                for other_shape in near:
                    for row in rows:
                        for other in theirs.get(other_shape, []):
                            if (
                                fold(row["word"]) == fold(other["word"])
                                or row["pos"] != other["pos"]
                                or similar(row["word"], other["word"]) < MIN_SIMILAR
                                or gloss_words(row) & gloss_words(other)
                            ):
                                continue
                            offer(code, row, other_code, other, "spelling")
    return list(found.values())


def _glosses(row: dict) -> str:
    return "; ".join(g["text"] for g in row.get("glosses", [])[:3])[:200]


def apply_cross_audit(decks: dict[str, list[dict]], audit: dict[str, str] | None = None) -> int:
    """Put a false_friend link on both words of every pair judged a false friend (at most
    MAX_PER_WORD per word, the closest spellings first); a look-alike or relative link between
    them gives way to it. Returns how many links were written."""
    audit = load_cross_audit() if audit is None else audit
    lookup = {(c, r["word"]): r for c in decks for r in decks[c]}
    pending: dict[int, tuple[dict, list[tuple[float, str, dict]]]] = {}
    for key, verdict in sorted(audit.items()):
        if verdict != FALSE_FRIEND:
            continue
        code, word, other_code, other_word = key.split("|")
        a, b = lookup.get((code, word)), lookup.get((other_code, other_word))
        if a is None or b is None:
            continue  # the word left a deck
        closeness = similar(a["word"], b["word"])
        for row, o_code, other in ((a, other_code, b), (b, code, a)):
            pending.setdefault(id(row), (row, []))[1].append((closeness, o_code, other))
    written = 0
    for row, pairs in pending.values():
        pairs.sort(key=lambda x: (-x[0], x[1], x[2]["word"]))
        new = []
        for _closeness, o_code, other in pairs[:MAX_PER_WORD]:
            target = row_id(o_code, other)
            link = {"kind": FALSE_FRIEND, "lang": o_code, "term": other["word"],
                    "gloss": short_gloss(other), "means": short_gloss(row), "target": target}  # fmt: skip
            if any(
                x.get("kind") == "shared" and x.get("target") == target
                for x in row.get("links") or []
            ):
                link["related"] = True
            new.append(link)
        taken = {(x["lang"], fold(x["term"])) for x in new}
        kept = [
            x for x in row.get("links") or []
            if (x.get("lang"), fold(x.get("term") or "")) not in taken
        ]  # fmt: skip
        row["links"] = [*new, *kept]
        written += len(new)
    return written
