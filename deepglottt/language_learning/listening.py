"""Listening drills: hear a sentence, type or say what you heard, see which words you caught.

A set is eight sentences at the learner's level, written mostly from words they have
started (Claude through the Mac bridge, else the local model; without either, sentences are
taken from the learner's graded readings). The browser reads each sentence with the
device's voice; the answer is compared with the sentence word by word (speech.compare).
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import logging
import re
from uuid import uuid4

from deepglottt.language_learning import ai_choice
from deepglottt.language_learning.graded_reading import vocabulary
from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.speech import compare
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.tutor import claude_complete, learner_summary, parse_json_object

logger = logging.getLogger(__name__)

SET_SIZE = 8
# Sentence length (words) by level: short and slow first.
LENGTH_BY_LEVEL = {
    "A0": "3 to 5",
    "A1": "4 to 7",
    "A2": "6 to 10",
    "B1": "8 to 13",
    "B2": "10 to 16",
    "C1": "12 to 20",
    "C2": "14 to 24",
}
PASS = 0.9  # a sentence counts as caught at this word score
MAX_ANSWER = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS listening (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    level TEXT NOT NULL,
    focus TEXT,
    data TEXT NOT NULL,             -- JSON: {"items": [{"text", "translation", "reading"?}]}
    source TEXT NOT NULL,           -- claude | local | readings
    results TEXT NOT NULL DEFAULT '{}',  -- JSON: {index: best score}
    best REAL,                      -- mean of the best scores once every sentence was tried
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS listening_lang ON listening(lang, created_at);
"""


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def listening_prompt(store: LanguageStore, code: str, focus: str | None) -> tuple[str, str, str]:
    lang = require_language(code)
    level = store.profile(code)["level"]
    known, fresh = vocabulary(store, code)
    system = (
        f"You write {lang.name} sentences for a listening exercise. Each is natural, correct "
        "and easy to say aloud, at exactly the learner's level. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {level}.\n"
        + (
            f"Words they already know (build the sentences from these): {', '.join(known)}.\n"
            if known
            else ""
        )
        + (f"A few new words you may use: {', '.join(fresh)}.\n" if fresh else "")
        + (f"Focus: {focus}.\n" if focus else "")
        + f"Write {SET_SIZE} different sentences of {LENGTH_BY_LEVEL.get(level, '6 to 12')} words each, "
        "about everyday situations, each one a complete sentence that makes sense on its own. "
        "Vary them: questions and statements, different people and tenses the level allows. "
        "Avoid names, numbers written as digits, and abbreviations (they are hard to type from audio).\n"
        'Return JSON: {"items": [{"text": "<the sentence>", "translation": "<English>"'
        + (', "reading": "<the whole sentence in hiragana>"' if code == "ja" else "")
        + "}]}"
    )
    return system, prompt, level


def clean_items(data: dict | None, code: str) -> list[dict]:
    items = []
    seen: set[str] = set()
    for item in (data or {}).get("items") or []:
        if not isinstance(item, dict):
            continue
        text = re.sub(r"\s+", " ", str(item.get("text") or "")).strip()[:300]
        if len(text) < 3 or text.casefold() in seen or re.search(r"\d", text):
            continue
        seen.add(text.casefold())
        entry = {"text": text, "translation": str(item.get("translation") or "").strip()[:300]}
        if code == "ja" and item.get("reading"):
            entry["reading"] = str(item["reading"]).strip()[:300]
        items.append(entry)
    return items[:SET_SIZE]


_SENTENCE = re.compile(r"[^.!?。！？]+[.!?。！？]")


def from_readings(store: LanguageStore, code: str) -> list[dict]:
    """Sentences from the learner's own graded readings, for when no model can write a set."""
    try:
        with store.connect() as conn:
            rows = conn.execute(
                "SELECT data FROM readings WHERE lang=? ORDER BY created_at DESC LIMIT 10", (code,)
            ).fetchall()
    except Exception:
        return []
    items = []
    for row in rows:
        text = json.loads(row["data"]).get("text") or ""
        for match in _SENTENCE.finditer(text):
            sentence = match.group(0).strip()
            words = len(sentence) if code == "ja" else len(sentence.split())
            if (8 <= words <= 40 if code == "ja" else 3 <= words <= 16) and not re.search(
                r"\d", sentence
            ):
                items.append({"text": sentence, "translation": ""})
    return clean_items({"items": items}, code)


async def make_set(store: LanguageStore, code: str, focus: str | None = None) -> dict:
    from deepglottt.services.llm import complete

    ensure_schema(store)
    require_language(code)
    focus = (focus or "").strip()[:200] or None
    system, prompt, level = listening_prompt(store, code, focus)
    reply = await claude_complete(system, prompt)
    source = "claude"
    items = clean_items(parse_json_object(reply), code) if reply else []
    if len(items) < 4 and not ai_choice.is_off(store):
        source = "local"
        try:
            raw = await complete(
                prompt=prompt,
                system_prompt=system,
                temperature=0.7,
                max_tokens=1500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            items = clean_items(parse_json_object(raw), code)
        except Exception:
            logger.warning("local model could not write listening sentences", exc_info=True)
            items = []
    if len(items) < 4:
        source = "readings"
        items = from_readings(store, code)
    if len(items) < 2:
        raise ValueError("No sentences could be written right now. Try again in a moment.")
    set_id = uuid4().hex[:12]
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO listening(id, lang, level, focus, data, source, created_at) VALUES (?,?,?,?,?,?,?)",
            (
                set_id,
                code,
                level,
                focus,
                json.dumps({"items": items}, ensure_ascii=False),
                source,
                _now(),
            ),
        )
    return get_set(store, set_id)  # type: ignore[return-value]


def _set_dict(row) -> dict:
    results = {int(k): v for k, v in json.loads(row["results"] or "{}").items()}
    items = json.loads(row["data"])["items"]
    return {
        "id": row["id"],
        "lang": row["lang"],
        "level": row["level"],
        "focus": row["focus"],
        "source": row["source"],
        "created_at": row["created_at"],
        "best": row["best"],
        "results": [results.get(i) for i in range(len(items))],
        # The page needs each sentence to speak it; it shows the text only with the result.
        "items": items,
    }


def get_set(store: LanguageStore, set_id: str) -> dict | None:
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM listening WHERE id=?", (set_id,)).fetchone()
    return _set_dict(row) if row else None


def recent_sets(store: LanguageStore, code: str, limit: int = 10) -> list[dict]:
    require_language(code)
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM listening WHERE lang=? ORDER BY created_at DESC LIMIT ?", (code, limit)
        ).fetchall()
    out = []
    for row in rows:
        data = _set_dict(row)
        out.append(
            {
                "id": data["id"],
                "created_at": data["created_at"],
                "focus": data["focus"],
                "best": data["best"],
                "count": len(data["items"]),
                "done": sum(1 for r in data["results"] if r is not None),
            }
        )
    return out


def check(store: LanguageStore, set_id: str, index: int, answer: str) -> dict | None:
    """Score one answer; keeps each sentence's best score and the set's mean once all are tried."""
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM listening WHERE id=?", (set_id,)).fetchone()
        if row is None:
            return None
        items = json.loads(row["data"])["items"]
        if not 0 <= index < len(items):
            raise ValueError("No such sentence.")
        item = items[index]
        answer = answer.strip()[:MAX_ANSWER]
        result = compare(item["text"], answer, row["lang"])
        if item.get("reading"):
            # Japanese typed in kana counts as well as kanji.
            by_reading = compare(item["reading"], answer, row["lang"])
            if by_reading["score"] > result["score"]:
                result = by_reading
        results = json.loads(row["results"] or "{}")
        best = max(result["score"], results.get(str(index)) or 0.0)
        results[str(index)] = best
        set_best = (
            round(sum(results.values()) / len(items), 3)
            if len(results) == len(items)
            else row["best"]
        )
        conn.execute(
            "UPDATE listening SET results=?, best=? WHERE id=?",
            (json.dumps(results), set_best, set_id),
        )
    return {
        **result,
        "passed": result["score"] >= PASS,
        "text": item["text"],
        "translation": item.get("translation", ""),
        "reading": item.get("reading"),
        "answer": answer,
        "set_best": set_best,
    }


def stats(store: LanguageStore, code: str, since: str) -> dict:
    """Listening accuracy since a time, for the Progress tab."""
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT results FROM listening WHERE lang=? AND created_at >= ?", (code, since)
        ).fetchall()
    scores = [s for row in rows for s in json.loads(row["results"] or "{}").values()]
    return {
        "sentences": len(scores),
        "caught": sum(1 for s in scores if s >= PASS),
        "average": round(sum(scores) / len(scores), 3) if scores else None,
    }
