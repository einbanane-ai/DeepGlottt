"""Backend registry — the single place that knows which subagents exist.

Add a new subagent by writing a :class:`SubagentBackend` and listing it here;
the capability, API and UI all discover it through these helpers. Local-CLI
backends (Claude Code, Codex, Grok CLI, Antigravity CLI, Kimi CLI, opencode,
MiMo Code, Hermes Agent, OpenClaw, DeepSeek Harness, a configured ACP host),
configured remote backends, and the in-process partner backend live in the
same registry. ``local_cli`` and ``detectable`` control which backends
participate in connection discovery.
"""

from __future__ import annotations

import asyncio

from deepglottt.services.subagent.acp import AcpBackend
from deepglottt.services.subagent.antigravity import AntigravityBackend
from deepglottt.services.subagent.base import SubagentBackend
from deepglottt.services.subagent.claude_code import ClaudeCodeBackend
from deepglottt.services.subagent.codex import CodexBackend
from deepglottt.services.subagent.deepseek_harness import DeepSeekHarnessBackend
from deepglottt.services.subagent.grok import GrokBackend
from deepglottt.services.subagent.hermes import HermesBackend
from deepglottt.services.subagent.hermes_remote import HermesRemoteBackend
from deepglottt.services.subagent.kimi import KimiBackend
from deepglottt.services.subagent.openclaw import OpenClawBackend
from deepglottt.services.subagent.opencode_family import MimoBackend, OpencodeBackend
from deepglottt.services.subagent.types import DetectResult

_BACKENDS: dict[str, SubagentBackend] = {
    backend.kind: backend
    for backend in (
        ClaudeCodeBackend(),
        CodexBackend(),
        GrokBackend(),
        AntigravityBackend(),
        KimiBackend(),
        OpencodeBackend(),
        MimoBackend(),
        HermesBackend(),
        HermesRemoteBackend(),
        OpenClawBackend(),
        DeepSeekHarnessBackend(),
        AcpBackend(),
    )
}


def list_backend_kinds() -> list[str]:
    """Return every connectable local, remote, and Partner backend kind."""
    return list(_BACKENDS.keys())


def get_backend(kind: str) -> SubagentBackend | None:
    return _BACKENDS.get(str(kind or "").strip())


def _detectable_backends() -> list[SubagentBackend]:
    return [
        backend
        for backend in _BACKENDS.values()
        if getattr(backend, "local_cli", True) or getattr(backend, "detectable", False)
    ]


async def detect_all() -> list[DetectResult]:
    """Probe local CLIs and configured remote backends."""
    backends = _detectable_backends()
    results = await asyncio.gather(
        *(backend.detect() for backend in backends),
        return_exceptions=True,
    )
    detections: list[DetectResult] = []
    for backend, result in zip(backends, results, strict=True):
        if isinstance(result, DetectResult):
            detections.append(result)
        else:
            detections.append(
                DetectResult(
                    kind=backend.kind,
                    display_name=backend.display_name,
                    available=False,
                    detail=str(result),
                )
            )
    return detections


__all__ = ["list_backend_kinds", "get_backend", "detect_all"]
