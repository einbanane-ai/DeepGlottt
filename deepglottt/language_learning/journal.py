"""Writing journal: a few sentences a day in the language, corrected by the tutor.

An entry is saved first, then corrected (Claude, else the local model, as in sentence
practice). The correction keeps the learner's meaning, and each mistake goes to the mistake
log, so the journal feeds the same weak points as everything else. An entry the tutor couldn't
reach stays saved and can be corrected later.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import uuid

from deepglottt.language_learning.languages import LANGUAGES, require_language
from deepglottt.language_learning.store import LanguageStore

MAX_CHARS = 1500
LIST = 30
KIND = "journal"

SCHEMA = """
CREATE TABLE IF NOT EXISTS journal (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    text TEXT NOT NULL,
    feedback TEXT,                  -- JSON: corrected, issues, note (null until corrected)
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS journal_lang ON journal(lang, created_at);
"""


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _entry(row) -> dict:
    return {
        "id": row["id"],
        "lang": row["lang"],
        "text": row["text"],
        "feedback": json.loads(row["feedback"]) if row["feedback"] else None,
        "created_at": row["created_at"],
    }


def entries(store: LanguageStore, code: str) -> list[dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM journal WHERE lang=? ORDER BY created_at DESC LIMIT ?", (code, LIST)
        ).fetchall()
    return [_entry(r) for r in rows]


def journal_prompt(store: LanguageStore, code: str, text: str) -> tuple[str, str]:
    from deepglottt.language_learning.tutor import ISSUE_TYPES, learner_summary

    lang = require_language(code)
    level = store.profile(code).get("level", "A1")
    others = [LANGUAGES[p["lang"]].name for p in store.profiles() if p["lang"] != code]
    system = (
        "You are a precise, encouraging language teacher correcting a learner's journal entry. "
        "Reply with JSON only, no other text."
    )
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {level}.\n"
        f"The learner wrote this {lang.name} journal entry:\n«{text}»\n\n"
        "Return JSON with exactly these keys:\n"
        '{"correct": true|false, "corrected": "<the whole entry fixed: natural, minimal changes, '
        "the learner's meaning and voice kept>\",\n"
        ' "issues": [{"type": "<one of: ' + ", ".join(ISSUE_TYPES) + '>", '
        '"wrong": "<the learner\'s words>", "right": "<the fix>", "why": "<one short English sentence>", '
        '"interference": "<English|' + "|".join(others) + '|none>"}],\n'
        ' "note": "<one or two short English sentences: what went well, and one thing to work on>"}\n'
        "Rules: report real errors only, not style preferences, at most 8, the most important "
        f"first. Expect {level} writing: don't rewrite simple but correct sentences."
    )
    return system, prompt


async def correct(store: LanguageStore, code: str, text: str) -> dict:
    from deepglottt.language_learning import ai_choice
    from deepglottt.language_learning.tutor import (
        claude_complete,
        clean_feedback,
        parse_json_object,
    )
    from deepglottt.services.llm import complete

    if ai_choice.is_off(store):
        return {}  # saved uncorrected; corrected once the tutor is back on
    system, prompt = journal_prompt(store, code, text)
    data = None
    reply = await claude_complete(system, prompt)
    if reply:
        data = parse_json_object(reply)
    for attempt in range(0 if data is not None else 2):
        try:
            reply = await complete(
                prompt=prompt if attempt == 0 else prompt + "\n\nReply with the JSON object only.",
                system_prompt=system,
                temperature=0.2,
                max_tokens=1500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
        except Exception:
            reply = ""
        data = parse_json_object(reply or "")
        if data is not None:
            break
    if data is None:
        return {}
    feedback = clean_feedback(data, text)
    feedback["corrected"] = str(data.get("corrected") or text)[: MAX_CHARS * 2]
    return feedback


async def write(store: LanguageStore, code: str, text: str) -> dict:
    """Save an entry, then try to correct it."""
    require_language(code)
    text = text.strip()[:MAX_CHARS]
    if not text:
        raise ValueError("Write something first.")
    ensure_schema(store)
    entry_id = uuid.uuid4().hex[:12]
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO journal(id, lang, text, feedback, created_at) VALUES (?,?,?,?,?)",
            (entry_id, code, text, None, datetime.now(UTC).isoformat()),
        )
    return await recorrect(store, entry_id)


async def recorrect(store: LanguageStore, entry_id: str) -> dict:
    """Correct a saved entry that has no correction yet (the tutor was away)."""
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM journal WHERE id=?", (entry_id,)).fetchone()
    if row is None:
        raise KeyError("Entry not found.")
    if row["feedback"]:
        return _entry(row)
    feedback = await correct(store, row["lang"], row["text"])
    if not feedback:
        return {**_entry(row), "pending": True}
    store.log_practice(row["lang"], None, KIND, row["text"], feedback)
    with store.connect() as conn:
        conn.execute(
            "UPDATE journal SET feedback=? WHERE id=?",
            (json.dumps(feedback, ensure_ascii=False), entry_id),
        )
        row = conn.execute("SELECT * FROM journal WHERE id=?", (entry_id,)).fetchone()
    return _entry(row)
