"""The chat's Language choice is kept on the conversation and reaches the prompt."""

from __future__ import annotations

from pathlib import Path

import pytest

from deepglottt.services.session.sqlite_store import SQLiteSessionStore
from deepglottt.services.session.turn_runtime import TurnRuntimeManager
from tests.services.session.test_create_target_plumbing import _configure_runtime, _run_turn


@pytest.mark.asyncio
async def test_focus_is_saved_reaches_the_turn_and_clears(tmp_path: Path, monkeypatch) -> None:
    captured: dict = {}
    _configure_runtime(monkeypatch, captured, tmp_path)
    monkeypatch.setattr(
        "deepglottt.language_learning.chat_focus.focus_prompt", lambda focus: f"about {focus}"
    )
    runtime = TurnRuntimeManager(SQLiteSessionStore(tmp_path / "sessions.db"))
    _turn, session = await _run_turn(runtime, {"study_focus": "pl:book-1"})
    assert captured["metadata"]["study_focus_prompt"] == "about pl:book-1"
    assert session["preferences"]["study_focus"] == "pl:book-1"
    _turn, session = await _run_turn(runtime, {"session_id": session["id"], "study_focus": None})
    assert captured["metadata"]["study_focus_prompt"] == ""
    assert session["preferences"]["study_focus"] == ""
