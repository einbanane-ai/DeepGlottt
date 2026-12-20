from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from deepglottt.core.stream import StreamEvent, StreamEventType
from deepglottt.services.session.sqlite_store import SQLiteSessionStore
from deepglottt.services.session.turn_runtime import TurnRuntimeManager


async def _noop_async(*_args, **_kwargs):
    return None


def _fake_skill_service() -> SimpleNamespace:
    return SimpleNamespace(
        summary_entries=lambda: [],
        load_always_for_context=lambda: "",
        load_for_context=lambda _skills: "",
        list_skills=lambda: [],
    )


@pytest.fixture(autouse=True)
def _isolate_runtime_services(monkeypatch, tmp_path):
    from deepglottt.services.path_service import PathService
    from deepglottt.services.task_board import TaskBoardStore

    paths = PathService(workspace_root=tmp_path / "data")
    monkeypatch.setattr("deepglottt.services.workspace.service.get_path_service", lambda: paths)

    board = TaskBoardStore(tmp_path / "tasks.sqlite")
    monkeypatch.setattr(
        "deepglottt.services.task_board.get_task_board_store", lambda **_kwargs: board
    )
    # Runtime now resolves multiple skill libraries; these turn tests use an
    # empty catalog and must not inspect the developer's real skill folders.
    monkeypatch.setattr(
        "deepglottt.services.skill.runtime.skill_sources",
        lambda **kwargs: [(_fake_skill_service(), None, "account")],
    )
    # Title generation has its own tests. Fake turn providers must not start
    # an unrelated online LLM call after emitting their final stream event.
    monkeypatch.setattr(TurnRuntimeManager, "_maybe_generate_session_title", _noop_async)


def _fake_persona_service() -> SimpleNamespace:
    # Non-empty render so the resolved persona is recorded in the snapshot.
    return SimpleNamespace(
        load_for_context=lambda name: (
            f"## Active Persona\n### Persona: {name}\n\nbody" if name else ""
        )
    )


def _model_catalog() -> dict:
    return {
        "version": 1,
        "services": {
            "llm": {
                "active_profile_id": "p-default",
                "active_model_id": "m-default",
                "profiles": [
                    {
                        "id": "p-default",
                        "name": "Default",
                        "binding": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "api_key": "sk-test",
                        "models": [
                            {
                                "id": "m-default",
                                "name": "Default",
                                "model": "gpt-4o-mini",
                            }
                        ],
                    },
                    {
                        "id": "p-alt",
                        "name": "Alt",
                        "binding": "openrouter",
                        "base_url": "https://openrouter.ai/api/v1",
                        "api_key": "sk-alt",
                        "models": [
                            {
                                "id": "m-alt",
                                "name": "Alt Model",
                                "model": "anthropic/claude-sonnet-4",
                            }
                        ],
                    },
                ],
            }
        },
    }


@pytest.mark.asyncio
async def test_turn_runtime_persists_private_provider_response_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}
    state = {"reasoning_content": "private reasoning"}

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["metadata"] = context.metadata
            context.runtime.provider_response_state = state
            context.runtime.model_turn = {
                "version": 1,
                "messages": [
                    {"role": "user", "content": "prepared input"},
                    {"role": "assistant", "content": "raw model answer"},
                ],
            }
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="A direct answer",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    async def title_after_done(*_args, **_kwargs):
        return None

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(runtime, "_maybe_generate_session_title", title_after_done)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "", emit=_noop_async),
    )
    monkeypatch.setattr(
        "deepglottt.services.skill.get_skill_service",
        _fake_skill_service,
    )
    monkeypatch.setattr(
        "deepglottt.services.persona.get_persona_service",
        _fake_persona_service,
    )

    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "hello",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {},
        }
    )
    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    context_messages = await store.get_messages_for_context(session["id"])
    assistant = context_messages[-1]
    assert assistant["metadata"]["provider_response_state"] == state
    assert assistant["metadata"]["model_turn"]["messages"][0]["content"] == "prepared input"
    detail = await store.get_session_with_messages(session["id"])
    assert detail is not None
    assert "provider_response_state" not in detail["messages"][-1]["metadata"]
    assert "model_turn" not in detail["messages"][-1]["metadata"]
    metadata = captured["metadata"]
    assert isinstance(metadata, dict)
    assert "_provider_response_state" not in metadata


@pytest.mark.asyncio
async def test_turn_runtime_persists_llm_selection_in_turn_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **kwargs):
            captured["builder_llm_config"] = kwargs["llm_config"]
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["metadata"] = context.metadata
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Alt reply",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    def fake_activate(selection):
        captured["activated_selection"] = selection
        return SimpleNamespace(
            model="anthropic/claude-sonnet-4", provider_name="openrouter"
        ), object()

    monkeypatch.setattr(
        "deepglottt.services.config.get_model_catalog_service",
        lambda: SimpleNamespace(load=_model_catalog),
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.activate_llm_selection",
        fake_activate,
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.reset_llm_selection",
        lambda _token: captured.setdefault("reset_called", True),
    )
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "",
            emit=_noop_async,
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    selection = {"profile_id": "p-alt", "model_id": "m-alt"}
    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "use the alt model",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {},
            "llm_selection": selection,
        }
    )

    execution = runtime._executions[turn["id"]]
    assert execution.task is not None
    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass
    # A replay subscriber can observe DONE before the runner's finally block.
    # Model-scope reset is an execution cleanup assertion, not a stream one.
    await asyncio.wait_for(execution.task, timeout=5)

    detail = await store.get_session_with_messages(session["id"])
    assert detail is not None
    assert detail["preferences"]["llm_selection"] == selection
    assert detail["messages"][0]["metadata"]["request_snapshot"]["llmSelection"] == selection
    assert captured["activated_selection"] == selection
    assert captured["builder_llm_config"].model == "anthropic/claude-sonnet-4"
    assert captured["metadata"]["llm_selection"] == selection
    assert captured["metadata"]["llm_model"] == "anthropic/claude-sonnet-4"
    assert captured["metadata"]["llm_provider"] == "openrouter"
    assert captured["reset_called"] is True


@pytest.mark.asyncio
async def test_turn_runtime_persists_reasoning_effort_override(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """A per-conversation reasoning-effort override (#641) survives the turn.

    The wire contract accepts the override inside ``llm_selection``, keeps it
    through the normalized execution payload, and persists it as part of the
    conversation's stored selection so later turns reuse it.
    """
    from pydantic import ValidationError

    from deepglottt.api.contracts.turn_protocol import StartTurnCommand

    selection = {
        "profile_id": "p-alt",
        "model_id": "m-alt",
        "reasoning_effort": "high",
    }
    command = {
        "type": "start_turn",
        "protocol_version": "2.0",
        "content": "think harder",
        "llm_selection": selection,
    }
    # The WS gate validates through StartTurnCommand; the override must pass
    # it (and the old two-ID shape must keep passing alongside).
    assert StartTurnCommand.model_validate(command).llm_selection is not None
    StartTurnCommand.model_validate(
        {
            "type": "start_turn",
            "protocol_version": "2.0",
            "content": "think harder",
            "llm_selection": {"profile_id": "p-alt", "model_id": "m-alt"},
        }
    )
    with pytest.raises(ValidationError):
        StartTurnCommand.model_validate(
            {
                "type": "start_turn",
                "protocol_version": "2.0",
                "content": "think harder",
                "llm_selection": {
                    "profile_id": "p-alt",
                    "model_id": "m-alt",
                    "reasoning_effort": "warp-9",
                },
            }
        )

    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Alt reply",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    def fake_activate(sel):
        captured["activated_selection"] = sel
        return SimpleNamespace(
            model="anthropic/claude-sonnet-4", provider_name="openrouter"
        ), object()

    monkeypatch.setattr(
        "deepglottt.services.config.get_model_catalog_service",
        lambda: SimpleNamespace(load=_model_catalog),
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.activate_llm_selection",
        fake_activate,
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.reset_llm_selection",
        lambda _token: captured.setdefault("reset_called", True),
    )
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "",
            emit=_noop_async,
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    session, turn = await runtime.start_turn(
        {
            "content": "think harder",
            "llm_selection": selection,
        }
    )

    execution = runtime._executions[turn["id"]]
    assert execution.task is not None
    await asyncio.wait_for(execution.task, timeout=5)

    detail = await store.get_session_with_messages(session["id"])
    assert detail is not None
    assert detail["preferences"]["llm_selection"] == selection
    assert detail["messages"][0]["metadata"]["request_snapshot"]["llmSelection"] == selection
    assert captured["activated_selection"] == selection
    assert captured["reset_called"] is True


@pytest.mark.asyncio
async def test_turn_runtime_session_persona_persists_falls_back_and_clears(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """Persona is a session preference: explicit key persists (incl. ""),
    absent key falls back to the stored preference."""
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="ok",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "", emit=_noop_async),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    async def run_turn(session_id, extra):
        session, turn = await runtime.start_turn(
            {
                "type": "start_turn",
                "content": "hi",
                "session_id": session_id,
                "capability": None,
                "tools": [],
                "knowledge_bases": [],
                "attachments": [],
                "language": "en",
                "config": {},
                **extra,
            }
        )
        async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
            pass
        return session

    # Turn 1 — explicit persona: applied to the turn AND persisted.
    session = await run_turn(None, {"persona": "socratic"})
    detail = await store.get_session_with_messages(session["id"])
    assert detail["preferences"]["persona"] == "socratic"
    assert detail["messages"][0]["metadata"]["request_snapshot"]["persona"] == "socratic"

    # Turn 2 — persona key ABSENT: falls back to the stored preference, so
    # the persona keeps applying to follow-up questions in the session.
    await run_turn(session["id"], {})
    detail = await store.get_session_with_messages(session["id"])
    assert detail["preferences"]["persona"] == "socratic"
    assert detail["messages"][2]["metadata"]["request_snapshot"]["persona"] == "socratic"

    # Turn 3 — explicit "" (Default): clears the stored preference and the
    # turn runs without a persona.
    await run_turn(session["id"], {"persona": ""})
    detail = await store.get_session_with_messages(session["id"])
    assert detail["preferences"]["persona"] == ""
    cleared_snapshot = detail["messages"][4]["metadata"]["request_snapshot"]
    assert cleared_snapshot["persona"] == ""
    assert cleared_snapshot["config"] == {}
    assert cleared_snapshot["enabledTools"] == []
    assert cleared_snapshot["knowledgeBases"] == []
    assert cleared_snapshot["memoryReferences"] == []


@pytest.mark.asyncio
async def test_turn_runtime_keeps_who_answers_on_the_session(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """The answerer is restated every turn and the latest is stored, so a
    reloaded conversation stays with whoever it was handed to."""
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    seen: list[str | None] = []

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            seen.append(context.runtime.answer_by)
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="ok",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "", emit=_noop_async),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    async def run_turn(session_id, extra):
        session, turn = await runtime.start_turn(
            {
                "type": "start_turn",
                "content": "hi",
                "session_id": session_id,
                "capability": None,
                "tools": [],
                "knowledge_bases": [],
                "attachments": [],
                "language": "en",
                "config": {},
                **extra,
            }
        )
        async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
            pass
        return session

    session = await run_turn(None, {"answer_by": "partner:paul"})
    detail = await store.get_session_with_messages(session["id"])
    assert detail["preferences"]["answer_by"] == "partner:paul"
    assert detail["messages"][0]["metadata"]["request_snapshot"]["answerBy"] == "partner:paul"

    # Handed back: a turn without an answerer is DeepGlottt's, and says so.
    await run_turn(session["id"], {})
    detail = await store.get_session_with_messages(session["id"])
    assert detail["preferences"]["answer_by"] == ""
    assert seen == ["partner:paul", None]


@pytest.mark.asyncio
async def test_turn_runtime_rejects_invalid_llm_selection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    monkeypatch.setattr(
        "deepglottt.services.config.get_model_catalog_service",
        lambda: SimpleNamespace(load=_model_catalog),
    )

    with pytest.raises(RuntimeError, match="Invalid LLM selection"):
        await runtime.start_turn(
            {
                "type": "start_turn",
                "content": "bad model",
                "session_id": None,
                "capability": None,
                "tools": [],
                "knowledge_bases": [],
                "attachments": [],
                "language": "en",
                "config": {},
                "llm_selection": {"profile_id": "p-alt", "model_id": "m-default"},
            }
        )


@pytest.mark.asyncio
async def test_turn_runtime_allows_model_switching_within_same_session(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    activated: list[dict] = []
    metadata_seen: list[dict] = []

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            metadata_seen.append(context.metadata)
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content=f"Reply from {context.metadata['llm_model']}",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    def fake_activate(selection):
        activated.append(dict(selection or {}))
        is_alt = (selection or {}).get("profile_id") == "p-alt"
        return (
            SimpleNamespace(
                model="anthropic/claude-sonnet-4" if is_alt else "gpt-4o-mini",
                provider_name="openrouter" if is_alt else "openai",
            ),
            object(),
        )

    monkeypatch.setattr(
        "deepglottt.services.config.get_model_catalog_service",
        lambda: SimpleNamespace(load=_model_catalog),
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.activate_llm_selection",
        fake_activate,
    )
    monkeypatch.setattr(
        "deepglottt.services.model_selection.runtime.reset_llm_selection",
        lambda _token: None,
    )
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "",
            emit=_noop_async,
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    first_selection = {"profile_id": "p-default", "model_id": "m-default"}
    second_selection = {"profile_id": "p-alt", "model_id": "m-alt"}

    session, first_turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "first model",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {},
            "llm_selection": first_selection,
        }
    )
    async for _event in runtime.subscribe_turn(first_turn["id"], after_seq=0):
        pass

    same_session, second_turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "second model",
            "session_id": session["id"],
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {},
            "llm_selection": second_selection,
        }
    )
    async for _event in runtime.subscribe_turn(second_turn["id"], after_seq=0):
        pass

    detail = await store.get_session_with_messages(session["id"])
    assert same_session["id"] == session["id"]
    assert detail is not None
    assert detail["preferences"]["llm_selection"] == second_selection
    assert activated == [first_selection, second_selection]
    assert metadata_seen[0]["llm_model"] == "gpt-4o-mini"
    assert metadata_seen[1]["llm_model"] == "anthropic/claude-sonnet-4"
    user_messages = [message for message in detail["messages"] if message["role"] == "user"]
    assert user_messages[0]["metadata"]["request_snapshot"]["llmSelection"] == first_selection
    assert user_messages[1]["metadata"]["request_snapshot"]["llmSelection"] == second_selection


@pytest.mark.asyncio
async def test_regenerate_reuses_snapshot_or_override_llm_selection(tmp_path) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    captured_payloads: list[dict] = []

    class CapturingRuntime(TurnRuntimeManager):
        async def start_turn(
            self,
            payload: dict,
            *,
            replace_assistant_message_id: int | str | None = None,
            persist_llm_selection_only: bool = False,
        ):
            captured_payloads.append(payload)
            return {"id": payload["session_id"]}, {"id": "turn-test"}

    runtime = CapturingRuntime(store)
    session = await store.create_session(session_id="session-with-snapshot")
    await store.update_session_preferences(
        session["id"],
        {"llm_selection": {"profile_id": "p-default", "model_id": "m-default"}},
    )
    await store.add_message(
        session_id=session["id"],
        role="user",
        content="again",
        capability="chat",
        metadata={
            "request_snapshot": {
                "content": "again",
                "llmSelection": {"profile_id": "p-alt", "model_id": "m-alt"},
                "masteryAnswer": {"question_id": "question-1", "text": "B"},
            }
        },
    )

    await runtime.regenerate_last_turn(session["id"])
    assert captured_payloads[-1]["llm_selection"] == {
        "profile_id": "p-alt",
        "model_id": "m-alt",
    }

    await runtime.regenerate_last_turn(session["id"], overrides={"replay_snapshot": True})
    assert captured_payloads[-1]["mastery_answer"] == {"question_id": "question-1", "text": "B"}

    await runtime.regenerate_last_turn(
        session["id"],
        overrides={"llm_selection": {"profile_id": "p-default", "model_id": "m-default"}},
    )
    assert captured_payloads[-1]["llm_selection"] == {
        "profile_id": "p-default",
        "model_id": "m-default",
    }


@pytest.mark.asyncio
async def test_turn_runtime_bootstraps_question_followup_context_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}

    class FakeContextBuilder:
        def __init__(self, session_store, *_args, **_kwargs) -> None:
            self.store = session_store

        async def build(self, **kwargs):
            messages = await self.store.get_messages_for_context(kwargs["session_id"])
            captured["history_messages"] = messages
            return SimpleNamespace(
                conversation_history=[
                    {"role": item["role"], "content": item["content"]} for item in messages
                ],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["conversation_history"] = context.conversation_history
            captured["config_overrides"] = context.config_overrides
            captured["metadata"] = context.metadata
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Let's discuss this question.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "",
            emit=_noop_async,
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "Why is my answer wrong?",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {
                "followup_question_context": {
                    "parent_quiz_session_id": "quiz_session_1",
                    "question_id": "q_2",
                    "question_type": "choice",
                    "difficulty": "hard",
                    "concentration": "win-rate comparison",
                    "question": "Which criterion best describes density?",
                    "options": {
                        "A": "Coverage",
                        "B": "Informative value",
                        "C": "Relevant content without redundancy",
                        "D": "Credibility",
                    },
                    "user_answer": "B",
                    "correct_answer": "C",
                    "explanation": "Density focuses on including relevant content without redundancy.",
                    "knowledge_context": "Density measures whether content is relevant and non-redundant.",
                }
            },
        }
    )

    events = []
    async for event in runtime.subscribe_turn(turn["id"], after_seq=0):
        events.append(event)

    # session_meta may arrive after `done` from the title generator —
    # filter it out so the timing race doesn't flake the assertion.
    assert [e["type"] for e in events if e["type"] != "session_meta"] == [
        "session",
        "content",
        "done",
    ]
    detail = await store.get_session_with_messages(session["id"])
    assert detail is not None
    assert [message["role"] for message in detail["messages"]] == ["system", "user", "assistant"]
    assert "Question Follow-up Context" in detail["messages"][0]["content"]
    assert "Which criterion best describes density?" in detail["messages"][0]["content"]
    assert "User answer: B" in detail["messages"][0]["content"]
    assert captured["conversation_history"][0]["role"] == "system"
    assert "followup_question_context" not in captured["config_overrides"]
    assert captured["metadata"]["question_followup_context"]["question_id"] == "q_2"


@pytest.mark.asyncio
async def test_turn_runtime_persists_deep_research_session_preference(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, _context):
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="deep_research",
                stage="reporting",
                content="Research report ready.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="deep_research")

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "",
            emit=_noop_async,
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "research transformers",
            "session_id": None,
            "capability": "deep_research",
            "tools": ["rag", "web_search"],
            "knowledge_bases": ["research-kb"],
            "attachments": [],
            "language": "en",
            "config": {
                "mode": "report",
                "depth": "standard",
            },
        }
    )

    events = []
    async for event in runtime.subscribe_turn(turn["id"], after_seq=0):
        events.append(event)

    # session_meta may arrive after `done` from the title generator —
    # filter it out so the timing race doesn't flake the assertion.
    assert [e["type"] for e in events if e["type"] != "session_meta"] == [
        "session",
        "content",
        "done",
    ]
    detail = await store.get_session_with_messages(session["id"])
    assert detail is not None
    assert detail["preferences"]["capability"] == "deep_research"
    assert detail["preferences"]["tools"] == ["rag", "web_search"]


@pytest.mark.asyncio
async def test_turn_runtime_injects_memory_and_refreshes_after_completion(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="Recent chat summary",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["conversation_history"] = context.conversation_history
            captured["memory_context"] = context.memory_context
            captured["learning_journal_context"] = context.learning_journal_context
            captured["conversation_context_text"] = context.metadata.get(
                "conversation_context_text"
            )
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Stored reply",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    emit_calls: list[object] = []

    async def fake_emit(event):
        emit_calls.append(event)
        return None

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(
            read_l3_concat=lambda: "## Memory\n## Preferences\n- Prefer concise answers.",
            emit=fake_emit,
        ),
    )
    monkeypatch.setattr(
        "deepglottt.services.learning_journal.get_learning_journal_store",
        lambda: SimpleNamespace(
            injection_markdown=lambda: "# Learning journal\n## Mission\n- Topic: FFT",
        ),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    _session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "hello, i'm frank",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "memory_references": ["preferences"],
            "language": "en",
            "config": {},
        }
    )

    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    assert captured["memory_context"] == "## Memory\n## Preferences\n- Prefer concise answers."
    assert captured["learning_journal_context"] == ("# Learning journal\n## Mission\n- Topic: FFT")
    assert captured["conversation_history"] == []
    assert captured["conversation_context_text"] == "Recent chat summary"


@pytest.mark.asyncio
async def test_selection_tutoring_never_mounts_the_learning_journal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """A selected-text question must not inherit a carried-over study mission (#740).

    The journal snapshot is a standing part of the system prompt, so a sidebar
    question about one passage would otherwise answer *as if* it knew what the
    learner is studying. Memory avoids this by only reading what the client
    asks for; the journal has no such client input, so it needs its own guard.
    Asserting the store is never consulted pins that guard, rather than a
    snapshot that merely happens to be empty.
    """
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}
    journal_reads: list[str] = []

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["learning_journal_context"] = context.learning_journal_context
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="It forks the process.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    class FakeJournalStore:
        def injection_markdown(self) -> str:
            journal_reads.append("consulted")
            return "# Learning journal\n## Mission\n- Topic: FFT"

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "## Preferences\n- Concise.", emit=None),
    )
    monkeypatch.setattr(
        "deepglottt.services.learning_journal.get_learning_journal_store",
        lambda: FakeJournalStore(),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    _session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "what does this line mean?",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            # Deliberately still requested: the client opting into memory must
            # not be what keeps the journal out of a selection turn.
            "memory_references": ["preferences"],
            "language": "en",
            "config": {},
            "selection_tutor_context": {
                "selected_text": "fork() returns in two processes.",
                "source_message_text": "In Unix, fork() returns in two processes.",
                "source_message_role": "assistant",
            },
        }
    )

    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    assert captured["learning_journal_context"] == ""
    assert journal_reads == []


@pytest.mark.asyncio
async def test_side_chats_never_mount_the_learning_journal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """A side-chat question must not inherit a carried-over study mission (#740).

    The journal snapshot is a standing part of the system prompt, so a sidebar
    question about the conversation would otherwise answer *as if* it knew what the
    learner is studying. Memory avoids this by only reading what the client
    asks for; the journal has no such client input, so it needs its own guard.
    Asserting the store is never consulted pins that guard, rather than a
    snapshot that merely happens to be empty.
    """
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}
    journal_reads: list[str] = []

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            captured["learning_journal_context"] = context.learning_journal_context
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="It forks the process.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    class FakeJournalStore:
        def injection_markdown(self) -> str:
            journal_reads.append("consulted")
            return "# Learning journal\n## Mission\n- Topic: FFT"

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "## Preferences\n- Concise.", emit=None),
    )
    monkeypatch.setattr(
        "deepglottt.services.learning_journal.get_learning_journal_store",
        lambda: FakeJournalStore(),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    parent = await store.ensure_session(None)
    await store.add_message(parent["id"], "assistant", "In Unix, fork() returns in two processes.")
    _session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "what does this line mean?",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            # Deliberately still requested: the client opting into memory must
            # not be what keeps the journal out of a side chat.
            "memory_references": ["preferences"],
            "language": "en",
            "config": {},
            "selection_tutor_context": {"parent_session_id": parent["id"]},
        }
    )

    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    assert captured["learning_journal_context"] == ""
    assert journal_reads == []


def _patch_turn_services(monkeypatch, orchestrator) -> None:
    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", orchestrator)
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)


@pytest.mark.asyncio
async def test_a_quote_is_read_back_in_front_of_the_question(monkeypatch, tmp_path) -> None:
    """A selection added to the composer reaches the model as quoted text —
    not as a document to extract — and the stored attachment keeps its words."""
    import base64

    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    captured: dict[str, object] = {}

    class FakeOrchestrator:
        async def handle(self, context):
            captured["message"] = context.user_message
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Because the child gets 0.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    _patch_turn_services(monkeypatch, FakeOrchestrator)
    quote = "fork() returns twice:\nonce in each process."
    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "Why twice?",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [
                {
                    "type": "quote",
                    "filename": "quote.md",
                    "mime_type": "text/markdown",
                    "base64": base64.b64encode(quote.encode()).decode(),
                }
            ],
            "language": "en",
            "config": {},
        }
    )
    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    message = str(captured["message"])
    assert "> fork() returns twice:\n> once in each process." in message
    assert message.rstrip().endswith("Why twice?")
    assert "[Attached Documents]" not in message
    detail = await store.get_session_with_messages(session["id"])
    user = next(m for m in detail["messages"] if m["role"] == "user")
    assert user["content"] == "Why twice?"
    assert user["attachments"][0]["type"] == "quote"
    assert user["attachments"][0]["extracted_text"] == quote


@pytest.mark.asyncio
async def test_a_message_sent_mid_turn_waits_in_the_turn_inbox(monkeypatch, tmp_path) -> None:
    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    read: list[list[dict]] = []
    started = asyncio.Event()
    release = asyncio.Event()

    class FakeOrchestrator:
        async def handle(self, context):
            started.set()
            await release.wait()
            read.append(context.runtime.drain_user_inputs())
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    _patch_turn_services(monkeypatch, FakeOrchestrator)
    _session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "Explain FFT",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {},
        }
    )
    consumer = asyncio.create_task(_drain(runtime.subscribe_turn(turn["id"], after_seq=0)))
    await asyncio.wait_for(started.wait(), 5)
    assert runtime.deliver_user_input(turn["id"], "in-1", "Use an example")
    assert runtime.deliver_user_input(turn["id"], "in-2", "Never mind this one")
    assert runtime.deliver_user_input(turn["id"], "w-1", "", withdraw="in-2")
    release.set()
    await asyncio.wait_for(consumer, 5)

    assert read == [[{"command_id": "in-1", "content": "Use an example"}]]
    # The inbox goes with the turn; a late message is the client's to resend.
    assert not runtime.deliver_user_input(turn["id"], "in-3", "too late")


async def _drain(stream) -> None:
    async for _event in stream:
        pass


@pytest.mark.asyncio
async def test_side_chat_persists_its_structured_source_on_the_assistant_row(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from deepglottt.services.session.model_history import SOURCE_MESSAGE_METADATA_KEY

    store = SQLiteSessionStore(tmp_path / "chat_history.db")
    runtime = TurnRuntimeManager(store)
    parent = await store.create_session("Parent")
    source = await store.add_message(parent["id"], "assistant", "It returns twice.")

    class FakeContextBuilder:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def build(self, **_kwargs):
            return SimpleNamespace(
                conversation_history=[],
                conversation_summary="",
                context_text="",
                token_count=0,
                budget=0,
            )

    class FakeOrchestrator:
        async def handle(self, context):
            yield StreamEvent(
                type=StreamEventType.CONTENT,
                source="chat",
                stage="responding",
                content="Because both processes continue.",
                metadata={"call_kind": "llm_final_response"},
            )
            yield StreamEvent(type=StreamEventType.DONE, source="chat")

    async def title_after_done(*_args, **_kwargs):
        return None

    monkeypatch.setattr("deepglottt.services.llm.config.get_llm_config", lambda: SimpleNamespace())
    monkeypatch.setattr(
        "deepglottt.services.session.context_builder.ContextBuilder", FakeContextBuilder
    )
    monkeypatch.setattr("deepglottt.runtime.orchestrator.ChatOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(runtime, "_maybe_generate_session_title", title_after_done)
    monkeypatch.setattr(
        "deepglottt.services.memory.get_memory_store",
        lambda: SimpleNamespace(read_l3_concat=lambda: "", emit=_noop_async),
    )
    monkeypatch.setattr("deepglottt.services.skill.get_skill_service", _fake_skill_service)
    monkeypatch.setattr("deepglottt.services.persona.get_persona_service", _fake_persona_service)

    session, turn = await runtime.start_turn(
        {
            "type": "start_turn",
            "content": "Why twice?",
            "session_id": None,
            "capability": None,
            "tools": [],
            "knowledge_bases": [],
            "attachments": [],
            "language": "en",
            "config": {
                "selection_tutor_context": {
                    "scope": "conversation",
                    "parent_session_id": parent["id"],
                    "quoted_message_id": source,
                }
            },
        }
    )
    async for _event in runtime.subscribe_turn(turn["id"], after_seq=0):
        pass

    messages = await store.get_messages(session["id"])
    assistant = messages[-1]
    assert assistant["metadata"][SOURCE_MESSAGE_METADATA_KEY] == {
        "message_id": source,
        "role": "assistant",
    }
