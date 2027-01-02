"""Graded reading: short texts at the learner's level, built from words they know.

The instructor writes a text mostly from the learner's started words, slipping in a
few of the next words from their deck, with a glossary for every word worth tapping,
an English translation and three comprehension questions. Tapping a word shows its
meaning and can add it to the review queue.

Input you mostly understand is what builds a language, so a text aims at about 97% words the
learner knows (from their cards); each reading shows its coverage. Texts can also form a series
(narrow reading): the same characters and setting part after part, so words come back.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import logging
import re
from typing import Any
from uuid import uuid4

from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.tutor import (
    TOPICS,
    claude_complete,
    learner_summary,
    parse_json_object,
)

logger = logging.getLogger(__name__)

# Text length by level: short and simple first, longer as the learner grows.
WORDS_BY_LEVEL = {"A0": 60, "A1": 80, "A2": 120, "B1": 170, "B2": 230, "C1": 280, "C2": 320}
# Started words offered to the writer: more as the learner knows more.
KNOWN_SAMPLE = {"A0": 80, "A1": 80, "A2": 150, "B1": 250, "B2": 300, "C1": 300, "C2": 300}
TARGET_COVERAGE = 0.97  # share of running words the learner should know
NEW_SHARE = 0.015  # new deck words per running word, leaving room for the odd unknown form
PASS_SCORE = 0.66
SERIES = "series"  # plan target / topic: continue the latest series (or start one)
MAX_PARTS = 8  # a series after this many parts: start a new one
WORD = re.compile(r"\w+(?:['’-]\w+)*")

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    topic TEXT NOT NULL,
    level TEXT NOT NULL,
    session_id TEXT,
    data TEXT NOT NULL,             -- JSON: title, text, translation, romaji, glossary, questions
    source TEXT NOT NULL,
    best REAL,
    passed_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS readings_lang ON readings(lang, created_at);
"""
COLUMNS = {
    "series": "TEXT",
    "part": "INTEGER",
}  # added later: series id (its first part) and number


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)
        have = {r[1] for r in conn.execute("PRAGMA table_info(readings)")}
        for name, kind in COLUMNS.items():
            if name not in have:
                conn.execute(f"ALTER TABLE readings ADD COLUMN {name} {kind}")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def new_word_count(length: int) -> int:
    return max(2, round(length * NEW_SHARE))


def vocabulary(
    store: LanguageStore, code: str, known_limit: int = 80, new_limit: int = 3
) -> tuple[list[str], list[str]]:
    """(words the learner has started, most frequent first; the next unseen deck words)."""
    with store.connect() as conn:
        known = conn.execute(
            "SELECT l.word FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
            "WHERE c.lang=? AND c.status IN ('learning', 'known') AND l.pos != 'kana' "
            "ORDER BY l.rank LIMIT ?",
            (code, known_limit),
        ).fetchall()
        fresh = conn.execute(
            "SELECT l.word FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id "
            "WHERE l.lang=? AND c.lexeme_id IS NULL AND l.pos != 'kana' AND l.rank < 100000 "
            "ORDER BY l.rank LIMIT ?",
            (code, new_limit),
        ).fetchall()
    return [r["word"] for r in known], [r["word"] for r in fresh]


def series_brief(store: LanguageStore, previous: list[dict]) -> str:
    """What the writer needs to continue a series: the earlier parts and their words still new."""
    if not previous:
        return (
            "This is part 1 of a story series: introduce two or three characters and a setting "
            "that later parts will come back to, and end so the story can go on.\n"
        )
    parts = "\n".join(
        f"Part {r['part']}: {r['title']}: {r['text'][:400].replace(chr(10), ' ')}"
        for r in previous[-3:]
    )
    recycle = [
        g["lemma"]
        for r in previous[-3:]
        for g in r["glossary"]
        if g.get("status") not in ("learning", "known")
    ]
    return (
        f"This is part {previous[-1]['part'] + 1} of a story series. The story so far:\n{parts}\n"
        "Continue it with the same characters and setting; a reader of the earlier parts should "
        "feel at home.\n"
        + (
            f"Reuse these words from earlier parts: {', '.join(dict.fromkeys(recycle[:15]))}.\n"
            if recycle
            else ""
        )
    )


def reading_prompt(
    store: LanguageStore, code: str, topic: str, previous: list[dict] | None = None
) -> tuple[str, str, str]:
    from deepglottt.language_learning.lesson_tests import LESSON_TOPIC, lesson_topic

    lang = require_language(code)
    level = store.profile(code)["level"]
    if topic.startswith(LESSON_TOPIC):
        about = lesson_topic(store, code, topic) or TOPICS["daily"]
    else:
        about = TOPICS.get(topic, topic)
    length = WORDS_BY_LEVEL.get(level, 150)
    known, fresh = vocabulary(store, code, KNOWN_SAMPLE.get(level, 150), new_word_count(length))
    system = (
        f"You write graded {lang.name} reading texts for a learner. The text must be natural, "
        "correct and interesting, at exactly their level. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {level}.\n"
        + (f"Topic: {about}.\n" if topic != SERIES else "")
        + (series_brief(store, previous or []) if previous is not None else "")
        + (f"Words they already know (use many of them): {', '.join(known)}.\n" if known else "")
        + (
            f"New words to introduce naturally (use each once): {', '.join(fresh)}.\n"
            if fresh
            else ""
        )
        + f"Apart from the new words, use only words a {level} learner surely knows, so that about "
        f"{round(TARGET_COVERAGE * 100)}% of the running words are familiar: reading should flow.\n"
        + f"Write about {length} words of {lang.name}"
        + (" in simple present-tense sentences" if level in {"A0", "A1"} else "")
        + ", in 2 to 4 short paragraphs separated by a blank line.\n"
        "Return JSON with exactly these keys:\n"
        '{"title": "<short title in the language>",\n'
        ' "title_en": "<the title in English>",\n'
        ' "text": "<the text>",\n'
        ' "translation": "<English translation, same paragraphs>",\n'
        + (' "romaji": "<romaji of the whole text, same paragraphs>",\n' if code == "ja" else "")
        + ' "glossary": [{"form": "<a word exactly as written in the text>", "lemma": "<dictionary form>", '
        '"meaning": "<short English meaning in this context>"'
        + (', "reading": "<hiragana reading>"' if code == "ja" else "")
        + "}],\n"
        ' "questions": [{"prompt": "<comprehension question in English>", '
        '"choices": ["a", "b", "c", "d"], "answer": "<one of the choices>"}]}\n'
        "The glossary covers every content word that is not very basic, plus all the new words (up to 30 "
        "entries; forms must appear verbatim in the text). Exactly 3 questions, answerable from the text."
    )
    return system, prompt, level


def clean_reading(data: dict, code: str) -> dict | None:
    text = str(data.get("text") or "").strip()
    if len(text) < 20:
        return None
    glossary = []
    seen: set[str] = set()
    for item in data.get("glossary") or []:
        if not isinstance(item, dict):
            continue
        form = str(item.get("form") or "").strip()[:60]
        if not form or form in seen or form not in text:
            continue  # a form the text doesn't contain can't be highlighted
        seen.add(form)
        entry = {
            "form": form,
            "lemma": str(item.get("lemma") or form).strip()[:60],
            "meaning": str(item.get("meaning") or "").strip()[:160],
        }
        if code == "ja" and item.get("reading"):
            entry["reading"] = str(item["reading"]).strip()[:60]
        glossary.append(entry)
    questions = []
    for item in data.get("questions") or []:
        if not isinstance(item, dict):
            continue
        choices = [str(c).strip()[:200] for c in item.get("choices") or [] if str(c).strip()][:5]
        answer = str(item.get("answer") or "").strip()[:200]
        prompt = str(item.get("prompt") or "").strip()[:300]
        if prompt and answer in choices and len(choices) >= 2:
            questions.append(
                {"type": "choice", "prompt": prompt, "choices": choices, "answer": answer}
            )
    return {
        "title": str(data.get("title") or "").strip()[:120],
        "title_en": str(data.get("title_en") or "").strip()[:120],
        "text": text[:6000],
        "translation": str(data.get("translation") or "").strip()[:6000],
        "romaji": str(data.get("romaji") or "").strip()[:6000] if code == "ja" else "",
        "glossary": glossary[:40],
        "questions": questions[:5],
    }


def link_glossary(store: LanguageStore, code: str, glossary: list[dict]) -> list[dict]:
    """Attach the deck word (and its progress) behind each glossary lemma."""
    linked = []
    ids = []
    found = store.find_words(code, [e[key] for e in glossary for key in ("lemma", "form")])
    for entry in glossary:
        lexeme = found.get(entry["lemma"]) or found.get(entry["form"])
        linked.append({**entry, "lexeme_id": lexeme})
        if lexeme:
            ids.append(lexeme)
    if not ids:
        return linked
    marks = ",".join("?" for _ in ids)
    with store.connect() as conn:
        statuses = {
            r["lexeme_id"]: r["status"]
            for r in conn.execute(
                f"SELECT lexeme_id, status FROM cards WHERE lexeme_id IN ({marks})", ids
            ).fetchall()
        }
    queued = store.is_queued(ids)
    for entry in linked:
        lexeme = entry["lexeme_id"]
        entry["status"] = statuses.get(lexeme) or ("queued" if lexeme in queued else None)
    return linked


def series_parts(store: LanguageStore, series: str) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM readings WHERE series=? ORDER BY part", (series,)
        ).fetchall()
    return [reading_dict(store, r) for r in rows]


def latest_series(store: LanguageStore, code: str) -> str | None:
    """The newest series of this language that still has room for a part."""
    with store.connect() as conn:
        row = conn.execute(
            "SELECT series, MAX(part) AS parts FROM readings WHERE lang=? AND series IS NOT NULL "
            "GROUP BY series ORDER BY MAX(created_at) DESC LIMIT 1",
            (code,),
        ).fetchone()
    return row["series"] if row and row["parts"] < MAX_PARTS else None


async def make_reading(
    store: LanguageStore,
    code: str,
    topic: str | None = None,
    session_id: str | None = None,
    continue_from: str | None = None,
) -> dict:
    """A new reading. topic "series" (or continue_from, a reading of a series) makes the next part
    of a series: of the given one, else the newest with room, else part 1 of a new one."""
    from deepglottt.services.llm import complete

    ensure_schema(store)
    require_language(code)
    if session_id:
        with store.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM readings WHERE session_id=? ORDER BY created_at DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        if existing:
            return reading_dict(store, existing)
        if not topic:
            try:
                with store.connect() as conn:
                    row = conn.execute(
                        "SELECT target FROM plan_sessions WHERE id=?", (session_id,)
                    ).fetchone()
                topic = row["target"] if row else None
            except Exception:
                topic = None
    topic = (topic or "daily").strip()[:200]
    series, previous = None, None
    if continue_from:
        with store.connect() as conn:
            row = conn.execute(
                "SELECT series, lang FROM readings WHERE id=?", (continue_from,)
            ).fetchone()
        if row is None or row["lang"] != code or row["series"] is None:
            raise ValueError("That reading is not part of a series.")
        series, topic = row["series"], SERIES
    elif topic == SERIES:
        series = latest_series(store, code)
    if topic == SERIES:
        previous = series_parts(store, series) if series else []
    system, prompt, level = reading_prompt(store, code, topic, previous)
    reply = await claude_complete(system, prompt)
    source = "claude"
    data = parse_json_object(reply) if reply else None
    if data is None:
        source = "local"
        try:
            raw = await complete(
                prompt=prompt,
                system_prompt=system,
                temperature=0.6,
                max_tokens=2500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            data = parse_json_object(raw)
        except Exception:
            logger.warning("local model could not write a reading", exc_info=True)
            data = None
    reading = clean_reading(data, code) if data else None
    if reading is None:
        raise ValueError("The text could not be written. Try again.")
    reading_id = uuid4().hex[:12]
    reading["coverage"] = coverage(
        reading["text"], link_glossary(store, code, reading["glossary"]), code
    )
    part = None
    if previous is not None:
        series = series or reading_id  # part 1 names its series
        part = (previous[-1]["part"] + 1) if previous else 1
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO readings(id, lang, topic, level, session_id, data, source, created_at, "
            "series, part) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                reading_id,
                code,
                topic,
                level,
                session_id,
                json.dumps(reading, ensure_ascii=False),
                source,
                _now(),
                series,
                part,
            ),
        )
        row = conn.execute("SELECT * FROM readings WHERE id=?", (reading_id,)).fetchone()
    return reading_dict(store, row)


def coverage(text: str, glossary: list[dict], code: str) -> float | None:
    """Share of the running text the learner knows: glossary words without a learning or known
    card count as unknown, everything else as known (the glossary covers the non-basic words).
    Japanese is counted in characters."""
    unknown = [g["form"] for g in glossary if g.get("status") not in ("learning", "known")]
    if code == "ja":
        total = sum(1 for ch in text if ch.isalnum())
        missing = sum(text.count(form) * len(form) for form in unknown)
    else:
        total = len(WORD.findall(text))
        lowered = text.lower()
        missing = sum(
            len(re.findall(rf"(?<!\w){re.escape(form.lower())}(?!\w)", lowered))
            * len(WORD.findall(form))
            for form in unknown
        )
    if not total:
        return None
    return round(max(0.0, 1 - missing / total), 3)


def reading_dict(store: LanguageStore, row, full: bool = True) -> dict:
    data = json.loads(row["data"])
    keys = row.keys()
    result = {
        "id": row["id"],
        "lang": row["lang"],
        "topic": row["topic"],
        "level": row["level"],
        "session_id": row["session_id"],
        "title": data["title"],
        "title_en": data.get("title_en", ""),
        "source": row["source"],
        "best": row["best"],
        "passed": row["passed_at"] is not None,
        "created_at": row["created_at"],
        "series": row["series"] if "series" in keys else None,
        "part": row["part"] if "part" in keys else None,
        "coverage": data.get("coverage"),
    }
    if full:
        glossary = link_glossary(store, row["lang"], data.get("glossary", []))
        result.update(
            {
                "text": data["text"],
                "translation": data.get("translation", ""),
                "romaji": data.get("romaji", ""),
                "glossary": glossary,
                "questions": data.get("questions", []),
                # Now, with the words learned since; "coverage" is when it was written.
                "coverage_now": coverage(data["text"], glossary, row["lang"]),
            }
        )
    return result


def get_reading(store: LanguageStore, reading_id: str) -> dict | None:
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM readings WHERE id=?", (reading_id,)).fetchone()
    return reading_dict(store, row) if row else None


def recent_readings(store: LanguageStore, code: str, limit: int = 20) -> list[dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM readings WHERE lang=? ORDER BY created_at DESC LIMIT ?", (code, limit)
        ).fetchall()
    return [reading_dict(store, r, full=False) for r in rows]


def check_reading(
    store: LanguageStore, reading_id: str, answers: list[dict[str, Any]]
) -> dict | None:
    from deepglottt.language_learning.courses import score_exercises

    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM readings WHERE id=?", (reading_id,)).fetchone()
    if row is None:
        return None
    questions = json.loads(row["data"]).get("questions", [])
    result = score_exercises({"data": {"exercises": questions}}, answers)
    result["passed"] = result["score"] >= PASS_SCORE  # 2 of 3 is enough to show you understood
    best = max(result["score"], row["best"] or 0.0)
    with store.connect() as conn:
        conn.execute(
            "UPDATE readings SET best=?, passed_at=COALESCE(passed_at, ?) WHERE id=?",
            (best, _now() if result["passed"] else None, reading_id),
        )
    return {**result, "best": best}


def queue_words(store: LanguageStore, code: str, lexeme_ids: list[str]) -> int:
    """Add tapped words to the review queue (only real deck words of this language)."""
    ids = [i for i in lexeme_ids if isinstance(i, str) and i.startswith(f"{code}:")]
    return store.queue(ids)
