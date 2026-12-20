"""Which local model is answering right now: the Mac's (heavy) or the Pi's (light).

The LLM gateway (deploy/pi/llm-gateway.conf) sends "main" model calls to the Mac
when it's reachable and to the Pi otherwise. This probes the same two Ollama
servers so the UI can show which one is active. URLs come from the environment
(set in deploy/pi/compose.yaml); without them the status is "unconfigured".
"""

from __future__ import annotations

import os
import threading
import time

import httpx

CACHE_SECONDS = 15
PROBE_TIMEOUT = 1.5

_cache: dict = {"at": 0.0, "value": None}
_lock = threading.Lock()


def _online(base_url: str | None) -> bool:
    if not base_url:
        return False
    try:
        return httpx.get(base_url.rstrip("/") + "/api/version", timeout=PROBE_TIMEOUT).is_success
    except httpx.HTTPError:
        return False


def ai_status(force: bool = False) -> dict:
    with _lock:
        if not force and _cache["value"] and time.monotonic() - _cache["at"] < CACHE_SECONDS:
            return _cache["value"]
    mac_url = os.environ.get("DEEPGLOTTT_MAC_LLM")
    pi_url = os.environ.get("DEEPGLOTTT_PI_LLM")
    if not mac_url and not pi_url:
        value = {"active": "unconfigured", "mac": None, "pi": None}
    else:
        mac, pi = _online(mac_url), _online(pi_url)
        from deepglottt.language_learning.tutor import claude_bridge_online, claude_bridge_url

        value = {
            "active": "mac" if mac else "pi" if pi else "offline",
            "mac": {"online": mac, "model": "Gemma 4 12B"} if mac_url else None,
            "pi": {"online": pi, "model": "Gemma 4 E2B"} if pi_url else None,
            "claude": {"online": claude_bridge_online()} if claude_bridge_url() else None,
        }
    with _lock:
        _cache.update(at=time.monotonic(), value=value)
    return value
