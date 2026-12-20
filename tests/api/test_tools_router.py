from __future__ import annotations

from types import SimpleNamespace

import pytest

from deepglottt.api.routers import settings as settings_router
from deepglottt.api.routers import tools as tools_router
from deepglottt.services.settings import interface_settings
from deepglottt.tools.builtin import (
    BUILTIN_TOOL_NAMES,
    COMING_SOON_TOOL_NAMES,
    USER_TOGGLEABLE_TOOL_NAMES,
)


def test_nullable_request_schema_does_not_corrupt_public_tool_metadata():
    from deepglottt.core.tool_protocol import ToolDefinition, ToolParameter

    definition = ToolDefinition(
        name="source_view",
        description="Synthetic source presentation",
        parameters=[
            ToolParameter(
                name="presentation",
                type="string",
                required=False,
                enum=["inspect", "teaching", "reveal"],
            )
        ],
    )
    request = definition.to_openai_schema()["function"]["parameters"]
    request["properties"]["presentation"]["enum"].append(None)
    _, _, metadata = tools_router._serialise_definition(definition)
    assert metadata[0].enum == ["inspect", "teaching", "reveal"]
    assert (
        definition.to_openai_schema()["function"]["parameters"]["properties"]["presentation"][
            "enum"
        ]
        == metadata[0].enum
    )


def test_rag_definition_can_be_serialised_for_tools_ui():
    from deepglottt.tools.builtin import RAGTool

    definition = RAGTool().get_definition()
    name, _, parameters = tools_router._serialise_definition(definition)
    assert name == "rag"
    presentation = next(parameter for parameter in parameters if parameter.name == "presentation")
    assert presentation.enum == ["inspect", "teaching", "reveal"]


@pytest.mark.asyncio
async def test_web_search_reports_enabled_but_not_configured(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    settings_file = tmp_path / "interface.json"
    monkeypatch.setattr(settings_router, "_settings_file", lambda: settings_file)
    monkeypatch.setattr(
        tools_router,
        "resolve_search_runtime_config",
        lambda: SimpleNamespace(
            provider="none",
            requested_provider="none",
            unsupported_provider=False,
            deprecated_provider=False,
            missing_credentials=False,
        ),
    )

    response = await tools_router.list_builtin_tools()
    web_search = next(tool for tool in response.tools if tool.name == "web_search")

    assert web_search.enabled is True  # saved composer preference
    assert web_search.available is False  # runtime can actually execute it
    assert web_search.unavailable_reason == "search_provider_not_configured"
