"""A notice about a failure must say what failed.

#1356 was reported as "knowledge retrieval hides embedding connectivity
failures". The adapter had always raised a `ConnectionError` naming the
endpoint and the remedy, and the dispatcher had always caught it — the text
was discarded one layer above, where a template said "An unknown error
occurred while executing rag." and had no placeholder to put the cause in.

That is the whole failure mode: the code passes a cause the template cannot
accept, and nothing complains. This test is the thing that complains. A key
listed here is one the runtime formats with `error=`, so every locale that
defines it has to have somewhere to put it.
"""

from __future__ import annotations

import pathlib

import pytest
import yaml

# Notice keys the runtime formats with a cause. Adding a key here without
# adding `{error}` to its templates fails; adding the placeholder without
# passing the cause is caught by the call-site tests next to each capability.
CAUSE_BEARING_NOTICES = (
    "tool_error",
    "loop_error_finish",
    "tool_summarizer_failed",
)

_PROMPTS = pathlib.Path(__file__).resolve().parents[2] / "deepglottt" / "agents"


def _notice_definitions(key: str) -> list[tuple[pathlib.Path, str]]:
    found: list[tuple[pathlib.Path, str]] = []
    for path in _PROMPTS.rglob("prompts/*/*.yaml"):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:  # pragma: no cover - a broken bundle is its own test
            continue
        notices = data.get("notices")
        if isinstance(notices, dict) and isinstance(notices.get(key), str):
            found.append((path, notices[key]))
    return found
