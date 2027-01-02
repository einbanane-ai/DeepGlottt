"""What the learner is working on in their languages, as traces for the chat starter.

The chat's starter suggestion is built from traces of recent activity. A learner of
this app spends most of their time in the language area, which leaves no chat or
memory traces, so without these the starter would know nothing about it. Each trace
is one short line: the next textbook lesson, a recent mistake, a word that keeps
slipping, or (with nothing else to go on) just which language at which level.
"""

from __future__ import annotations

import logging

from deepglottt.language_learning.languages import LANGUAGES
from deepglottt.language_learning.store import LanguageStore

logger = logging.getLogger(__name__)

MAX_TRACES = 8
MISTAKES_PER_LANGUAGE = 2
WEAK_WORDS_PER_LANGUAGE = 2
MIN_LAPSES = 2


def _weak_words(store: LanguageStore, code: str) -> list[str]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
            "WHERE l.lang=? AND c.lapses>=? ORDER BY c.lapses DESC, c.last_review DESC LIMIT ?",
            (code, MIN_LAPSES, WEAK_WORDS_PER_LANGUAGE),
        ).fetchall()
    return [r["word"] for r in rows if r["word"]]


def _traces_for(store: LanguageStore, profile: dict) -> list[str]:
    from deepglottt.language_learning.instructor import open_lessons

    code = profile["lang"]
    name = LANGUAGES[code].name
    level = profile.get("level") or ""
    traces: list[str] = []
    lessons = open_lessons(store, code, limit=1)
    if lessons:
        lesson = lessons[0]
        grammar = ", ".join(lesson["grammar"][:3])
        traces.append(
            f"{name} ({level}) next textbook lesson: {lesson['title']}"
            + (f" (grammar: {grammar})" if grammar else "")
        )
    for item in store.mistakes(code, MISTAKES_PER_LANGUAGE):
        kind = str(item.get("type") or "other").replace("_", " ")
        traces.append(f"{name} mistake ({kind}): {item['wrong']} → {item['right']}")
    for word in _weak_words(store, code):
        traces.append(f"{name} word I keep forgetting: {word}")
    if not traces:
        if level in ("", "A0"):
            traces.append(f"Learning {name} from scratch")
        elif profile.get("mode") == "reactivation":
            traces.append(f"Reactivating rusty {name} at level {level}")
        else:
            traces.append(f"Learning {name} at level {level}")
    return traces


def starter_traces(store: LanguageStore | None = None) -> list[str]:
    """Up to MAX_TRACES lines across the active languages, taking turns between them."""
    if store is None:
        from deepglottt.language_learning.store import get_language_store

        store = get_language_store()
    per_language: list[list[str]] = []
    for profile in store.profiles():
        if not profile.get("active"):
            continue
        try:
            per_language.append(_traces_for(store, profile))
        except Exception:
            logger.debug("starter traces failed for %s", profile.get("lang"), exc_info=True)
    traces: list[str] = []
    depth = 0
    while len(traces) < MAX_TRACES and any(depth < len(t) for t in per_language):
        for items in per_language:
            if depth < len(items) and len(traces) < MAX_TRACES:
                traces.append(items[depth])
        depth += 1
    return traces
