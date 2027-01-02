"""Japanese script track: kana first, then the kanji of the learner's own words.

``data/script/ja.json.gz`` (built by ``scripts/build_script_data.py`` from KanjiVG and
KANJIDIC2) holds every kana and every kanji of the starter deck with its strokes in order,
its parts (radical marked), meanings and readings. The kanji list follows the learner: a
kanji joins it with the first word they learn that uses it, so kanji are met in words, never
as a bare list. Writing practice is recorded per character (strokes drawn, mistakes made).
"""

from __future__ import annotations

from datetime import UTC, datetime
from functools import cache
import gzip
import json
from pathlib import Path
import re

from deepglottt.language_learning.store import LanguageStore

DATA = Path(__file__).parent / "data" / "script" / "ja.json.gz"
KANJI = re.compile(r"[一-鿿㐀-䶿々]")
NEXT_WORDS = 30  # how far ahead in the deck "coming up" looks
WORDS_SHOWN = 6

SCHEMA = """
CREATE TABLE IF NOT EXISTS script_practice (
    char TEXT PRIMARY KEY,
    drawn INTEGER NOT NULL,         -- times written to the end
    clean INTEGER NOT NULL,         -- of those, without a wrong stroke
    last_mistakes INTEGER NOT NULL,
    last_at TEXT NOT NULL
);
"""


@cache
def data() -> dict:
    if not DATA.exists():
        return {"kana": [], "kanji": {}}
    with gzip.open(DATA, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _practice(store: LanguageStore) -> dict[str, dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM script_practice").fetchall()
    return {r["char"]: dict(r) for r in rows}


def _practice_view(row: dict | None) -> dict:
    if not row:
        return {"drawn": 0, "clean": 0}
    return {"drawn": row["drawn"], "clean": row["clean"], "last_at": row["last_at"]}


def _gloss(data_json: str) -> str:
    glosses = json.loads(data_json).get("glosses") or []
    return str(glosses[0].get("text", "")) if glosses else ""


def overview(store: LanguageStore) -> dict:
    """Kana with the learner's card status, the kanji of their words in the order they met
    them, and the kanji coming up in the next words of the deck."""
    store.ensure_seeded("ja")
    practice = _practice(store)
    with store.connect() as conn:
        kana_cards = {
            r["word"]: r["status"]
            for r in conn.execute(
                "SELECT l.word, c.status FROM lexemes l JOIN cards c ON c.lexeme_id=l.id "
                "WHERE l.lang='ja' AND l.pos='kana'"
            )
        }
        mine = conn.execute(
            "SELECT l.word, l.data, c.status FROM shown_words l JOIN cards c ON c.lexeme_id=l.id "
            "WHERE l.lang='ja' AND l.pos!='kana' AND c.status IN ('learning','known') "
            "ORDER BY COALESCE(c.introduced_at, ''), l.rank"
        ).fetchall()
        upcoming = conn.execute(
            "SELECT l.word FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id "
            "WHERE l.lang='ja' AND l.pos!='kana' AND c.lexeme_id IS NULL ORDER BY l.rank LIMIT ?",
            (NEXT_WORDS,),
        ).fetchall()
    table = data()
    kana = [
        {
            "char": k["char"],
            "romaji": k["romaji"],
            "script": k["script"],
            "strokes": len(k["strokes"]),
            "status": kana_cards.get(k["char"]),
            **_practice_view(practice.get(k["char"])),
        }
        for k in table["kana"]
    ]
    kanji: dict[str, dict] = {}
    for row in mine:
        for char in KANJI.findall(row["word"]):
            info = table["kanji"].get(char)
            if not info:
                continue
            entry = kanji.setdefault(
                char,
                {
                    "char": char,
                    "meanings": (info.get("meanings") or [])[:2],
                    "strokes": len(info["strokes"]),
                    "words": [],
                    "known": False,
                    **_practice_view(practice.get(char)),
                },
            )
            if len(entry["words"]) < 3 and row["word"] not in entry["words"]:
                entry["words"].append(row["word"])
            entry["known"] = entry["known"] or row["status"] == "known"
    coming: list[dict] = []
    for row in upcoming:
        for char in KANJI.findall(row["word"]):
            info = table["kanji"].get(char)
            if info and char not in kanji and all(c["char"] != char for c in coming):
                coming.append(
                    {
                        "char": char,
                        "meanings": (info.get("meanings") or [])[:2],
                        "strokes": len(info["strokes"]),
                        "word": row["word"],
                    }
                )
    kana_known = sum(1 for k in kana if k["status"] in ("learning", "known"))
    return {
        "kana": kana,
        "kana_learned": kana_known,
        "kanji": list(kanji.values()),
        "coming": coming[:12],
    }


def character(store: LanguageStore, char: str) -> dict:
    """One kana or kanji in full: strokes, parts, readings, and the words it's in."""
    table = data()
    kana = next((k for k in table["kana"] if k["char"] == char), None)
    practice = _practice(store).get(char)
    if kana:
        return {"char": char, "kind": "kana", **kana, "practice": _practice_view(practice)}
    info = table["kanji"].get(char)
    if not info:
        raise KeyError("No stroke data for that character.")
    store.ensure_seeded("ja")
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word, l.data, c.status FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id "
            "WHERE l.lang='ja' AND l.word LIKE ? ORDER BY (c.status IN ('learning','known')) DESC, l.rank "
            "LIMIT ?",
            (f"%{char}%", WORDS_SHOWN),
        ).fetchall()
    words = [
        {
            "word": r["word"],
            "reading": json.loads(r["data"]).get("reading") or "",
            "gloss": _gloss(r["data"]),
            "status": r["status"],
        }
        for r in rows
    ]
    return {
        "char": char,
        "kind": "kanji",
        "strokes": info["strokes"],
        "parts": info.get("parts") or [],
        "meanings": info.get("meanings") or [],
        "on": info.get("on") or [],
        "kun": info.get("kun") or [],
        "grade": info.get("grade"),
        "jlpt": info.get("jlpt"),
        "words": words,
        "practice": _practice_view(practice),
    }


def record(store: LanguageStore, char: str, mistakes: int) -> dict:
    """One time writing the character to the end, with how many strokes went wrong."""
    table = data()
    if char not in table["kanji"] and all(k["char"] != char for k in table["kana"]):
        raise KeyError("No stroke data for that character.")
    ensure_schema(store)
    now = datetime.now(UTC).isoformat()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO script_practice(char, drawn, clean, last_mistakes, last_at) "
            "VALUES (?, 1, ?, ?, ?) ON CONFLICT(char) DO UPDATE SET drawn=drawn+1, "
            "clean=clean+excluded.clean, last_mistakes=excluded.last_mistakes, last_at=excluded.last_at",
            (char, int(mistakes == 0), mistakes, now),
        )
        row = conn.execute("SELECT * FROM script_practice WHERE char=?", (char,)).fetchone()
    return _practice_view(dict(row))
