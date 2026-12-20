"""Agentic chat capability."""

from __future__ import annotations

from deepglottt.agents.chat.agentic_pipeline import AgenticChatPipeline
from deepglottt.core.capability_protocol import TurnCapability
from deepglottt.core.context import UnifiedContext
from deepglottt.runtime.bootstrap.builtin_capabilities import builtin_capability_manifest
from deepglottt.runtime.stream_bus import StreamBus


class ChatCapability(TurnCapability):
    manifest = builtin_capability_manifest("chat")

    async def run(self, context: UnifiedContext, stream: StreamBus) -> None:
        pipeline = AgenticChatPipeline(language=context.language)
        await pipeline.run(context, stream)
