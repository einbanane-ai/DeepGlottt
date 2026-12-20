"""Which AI the tutor uses: the learner's choice (v2.5 "Any AI").

Modes (a learner setting, so each account chooses for itself):

- ``auto``: Claude through DeepGlottt.app on a Mac when that's set up and open, otherwise the
  model chosen in Settings → Models.
- ``model``: always the model from Settings → Models (any provider: a cloud key, Ollama, LM Studio).
- ``off``: no AI. Reviews, words, forms, listening from the learner's own texts and everything
  else that needs no model keep working; the AI tools say they're off.

Hard tasks (lesson tests, splitting a textbook into lessons, weekly review notes, grammar notes)
need a capable model. Claude does them; so does the learner's model when it runs in the cloud.
A small local model gets them wrong more than it helps, so by default it is left out of them;
``hard_tasks`` overrides that either way.
"""

from __future__ import annotations

import os
from typing import Any

from deepglottt.language_learning.store import LanguageStore

KEY = "tutor_ai"
MODES = ("auto", "model", "off")
LOCAL_PROVIDERS = {"ollama", "lm_studio", "lmstudio", "vllm", "llama_cpp", "llamacpp", "local"}


def default_mode() -> str:
    """The choice before a learner makes one: what the installer was told (DEEPGLOTTT_TUTOR_DEFAULT)."""
    value = os.environ.get("DEEPGLOTTT_TUTOR_DEFAULT", "").strip().lower()
    return value if value in MODES else "auto"


def settings(store: LanguageStore) -> dict[str, Any]:
    saved = store.learner().get(KEY) or {}
    mode = saved.get("mode") if saved.get("mode") in MODES else default_mode()
    hard = saved.get("hard_tasks")
    return {"mode": mode, "hard_tasks": hard if isinstance(hard, bool) else None}


def save(store: LanguageStore, mode: str | None = None, hard_tasks: Any = ...) -> dict[str, Any]:
    current = settings(store)
    if mode is not None:
        if mode not in MODES:
            raise ValueError("Unknown AI tutor setting.")
        current["mode"] = mode
    if hard_tasks is not ...:
        current["hard_tasks"] = hard_tasks if isinstance(hard_tasks, bool) else None
    store.update_learner({KEY: current})
    return current


def is_off(store: LanguageStore) -> bool:
    return settings(store)["mode"] == "off"


def model_info() -> dict[str, Any]:
    """The model from Settings → Models: whether one is set up, its name, whether it runs locally."""
    from deepglottt.services.llm.config import get_llm_config
    from deepglottt.services.llm.utils import is_local_llm_server

    try:
        config = get_llm_config()
    except Exception as exc:  # LLMConfigError and anything a broken catalog raises
        return {
            "configured": False,
            "name": None,
            "provider": None,
            "local": False,
            "error": str(exc),
        }
    provider = (config.provider_name or config.binding or "").lower()
    url = config.effective_url or config.base_url or ""
    local = provider in LOCAL_PROVIDERS or bool(
        url and is_local_llm_server(url, allow_private=True)
    )
    return {
        "configured": True,
        "name": config.model,
        "provider": provider,
        "local": local,
        "error": None,
    }


def model_does_hard_tasks(store: LanguageStore, info: dict[str, Any] | None = None) -> bool:
    choice = settings(store)
    if choice["mode"] == "off":
        return False
    info = info or model_info()
    if not info["configured"]:
        return False
    if choice["hard_tasks"] is not None:
        return choice["hard_tasks"]
    return not info["local"]


def status(store: LanguageStore) -> dict[str, Any]:
    from deepglottt.language_learning.tutor import claude_bridge_url

    info = model_info()
    choice = settings(store)
    return {
        **choice,
        "model": info,
        "claude_available": bool(claude_bridge_url()),
        "hard_tasks_on_model": model_does_hard_tasks(store, info),
    }


async def test_model() -> dict[str, Any]:
    """One tiny request to the model from Settings → Models: does it answer, and how fast."""
    import time

    from deepglottt.services.llm import complete

    started = time.monotonic()
    try:
        reply = await complete(
            prompt="Reply with the single word: ready",
            system_prompt="You answer with one word.",
            temperature=0,
            max_tokens=20,
            max_retries=0,
        )
    except Exception as exc:
        return {"ok": False, "seconds": None, "error": str(exc)[:300]}
    return {
        "ok": bool(str(reply or "").strip()),
        "seconds": round(time.monotonic() - started, 1),
        "error": None if str(reply or "").strip() else "The model answered with nothing.",
    }
