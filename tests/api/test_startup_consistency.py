"""The server refuses to start when a capability lists a tool nobody registers."""

from deepglottt.api.main import validate_tool_consistency


def test_capability_manifests_only_reference_registered_tools() -> None:
    validate_tool_consistency()
