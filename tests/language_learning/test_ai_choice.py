from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import ai_choice, tutor
from deepglottt.language_learning import store as store_module
from deepglottt.language_learning.store import LanguageStore

CLOUD = {"configured": True, "name": "gpt-x", "provider": "openai", "local": False, "error": None}
LOCAL = {"configured": True, "name": "gemma", "provider": "ollama", "local": True, "error": None}
NONE = {"configured": False, "name": None, "provider": None, "local": False, "error": "No model"}


@pytest.fixture
def store(tmp_path: Path, monkeypatch) -> LanguageStore:
    store = LanguageStore(tmp_path / "languages.db")
    monkeypatch.setattr(store_module, "get_language_store", lambda: store)
    return store


@pytest.fixture
def calls(monkeypatch):
    """Record which AI answered: the Mac bridge or the learner's model."""

    class Seen(list):
        bridge = None

    seen = Seen()

    async def bridge(system, prompt, model):
        seen.append("bridge")
        return "from claude" if bridge.up else None

    async def model(system, prompt, size):
        seen.append("model")
        return "from model"

    bridge.up = True
    monkeypatch.setattr(tutor, "_bridge_complete", bridge)
    monkeypatch.setattr(tutor, "_model_complete", model)
    seen.bridge = bridge
    return seen


def _model(monkeypatch, info):
    monkeypatch.setattr(ai_choice, "model_info", lambda: dict(info))


def test_defaults_and_saving(store):
    assert ai_choice.settings(store) == {"mode": "auto", "hard_tasks": None}
    ai_choice.save(store, "model", True)
    assert ai_choice.settings(store) == {"mode": "model", "hard_tasks": True}
    ai_choice.save(store, hard_tasks=None)
    assert ai_choice.settings(store)["hard_tasks"] is None
    with pytest.raises(ValueError):
        ai_choice.save(store, "claude-only")


def test_the_installer_sets_the_starting_choice(store, monkeypatch):
    monkeypatch.setenv("DEEPGLOTTT_TUTOR_DEFAULT", "off")
    assert ai_choice.settings(store)["mode"] == "off"
    ai_choice.save(store, "model")  # the learner's own choice wins
    assert ai_choice.settings(store)["mode"] == "model"
    monkeypatch.setenv("DEEPGLOTTT_TUTOR_DEFAULT", "nonsense")
    ai_choice.save(store, hard_tasks=True)
    assert ai_choice.settings(store)["mode"] == "model"


def test_auto_prefers_claude_then_a_cloud_model(store, calls, monkeypatch):
    _model(monkeypatch, CLOUD)
    assert asyncio.run(tutor.claude_complete("s", "p")) == "from claude"
    calls.bridge.up = False
    assert asyncio.run(tutor.claude_complete("s", "p")) == "from model"
    assert calls == ["bridge", "bridge", "model"]


def test_a_small_local_model_skips_hard_tasks_unless_trusted(store, calls, monkeypatch):
    _model(monkeypatch, LOCAL)
    calls.bridge.up = False
    assert asyncio.run(tutor.claude_complete("s", "p")) is None
    ai_choice.save(store, hard_tasks=True)
    assert asyncio.run(tutor.claude_complete("s", "p")) == "from model"


def test_model_mode_never_asks_claude(store, calls, monkeypatch):
    _model(monkeypatch, CLOUD)
    ai_choice.save(store, "model")
    assert asyncio.run(tutor.claude_complete("s", "p")) == "from model"
    assert calls == ["model"]


def test_off_asks_nobody(store, calls, monkeypatch):
    _model(monkeypatch, CLOUD)
    ai_choice.save(store, "off")
    assert asyncio.run(tutor.claude_complete("s", "p")) is None
    assert calls == []
    assert not ai_choice.model_does_hard_tasks(store)


def test_no_model_configured(store, monkeypatch):
    _model(monkeypatch, NONE)
    assert not ai_choice.model_does_hard_tasks(store)
    ai_choice.save(store, hard_tasks=True)
    assert not ai_choice.model_does_hard_tasks(store)


def test_journal_keeps_entries_when_the_tutor_is_off(store):
    from deepglottt.language_learning import journal

    ai_choice.save(store, "off")
    entry = asyncio.run(journal.write(store, "de", "Ich bin müde."))
    assert entry["pending"] is True
    assert entry["text"] == "Ich bin müde."


def test_router(store, monkeypatch):
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    _model(monkeypatch, CLOUD)
    app = FastAPI()
    app.include_router(languages.router)
    client = TestClient(app)

    status = client.get("/ai-status").json()["tutor"]
    assert status["mode"] == "auto" and status["hard_tasks_on_model"] is True
    assert status["model"]["name"] == "gpt-x"

    off = client.put("/ai-tutor", json={"mode": "off"}).json()
    assert off["mode"] == "off" and off["hard_tasks_on_model"] is False
    blocked = client.post("/de/practice/sentence", json={"lexeme_id": "x", "sentence": "Hallo"})
    assert blocked.status_code == 409
    assert "AI tutor is off" in blocked.json()["detail"]

    on = client.put("/ai-tutor", json={"mode": "model", "hard_tasks": False}).json()
    assert on["mode"] == "model" and on["hard_tasks"] is False
    reset = client.put("/ai-tutor", json={"reset_hard_tasks": True}).json()
    assert reset["hard_tasks"] is None and reset["mode"] == "model"
