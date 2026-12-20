from __future__ import annotations

import pytest

from deepglottt.multi_user.models import CurrentUser, UserScope
from deepglottt.multi_user.paths import get_account_path_service, user_context
from deepglottt.services.workspace import ContentWorkspaceService, WorkspaceError
from deepglottt.services.workspace.models import MAX_WORKSPACE_INSTRUCTIONS_CHARS


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPGLOTTT_WORKSPACE_ROOT", raising=False)
    owner = CurrentUser("instructions-test", "test", "admin", UserScope("admin", "test", tmp_path))
    with user_context(owner):
        get_account_path_service().ensure_all_directories()
        yield ContentWorkspaceService()


def test_instructions_follow_owner_scope_and_cannot_modify_system_workspace(service, tmp_path):
    row = service.create_workspace("A", instructions="Private preferences")
    other = CurrentUser("other", "other", "admin", UserScope("admin", "other", tmp_path / "other"))
    with user_context(other):
        assert service.workspace_instructions(row["workspace_id"]) == ""
        with pytest.raises(WorkspaceError, match="not found"):
            service.update_workspace(row["workspace_id"], instructions="Changed")
    with pytest.raises(WorkspaceError, match="not found"):
        service.update_workspace(service.system_binding().workspace_id, instructions="Changed")


def test_runtime_instructions_are_frozen_and_survive_folder_migration(service, tmp_path):
    row = service.create_workspace("A", instructions="Old preferences")
    before = service.create_runtime_context(
        capability="chat", session_id="s", turn_id="one", workspace_id=row["workspace_id"]
    )
    service.update_workspace(row["workspace_id"], instructions="New preferences")
    after = service.create_runtime_context(
        capability="deep_solve", session_id="s", turn_id="two", workspace_id=row["workspace_id"]
    )
    admitted = service.create_runtime_context(
        capability="chat",
        session_id="s",
        turn_id="three",
        workspace_id=row["workspace_id"],
        instructions=before.instructions,
    )
    assert before.instructions == admitted.instructions == "Old preferences"
    assert after.instructions == "New preferences"
    service.migrate_workspace(row["workspace_id"], str(tmp_path / "moved"))
    assert service.workspace_instructions(row["workspace_id"]) == "New preferences"


def test_instruction_limit_is_enforced_without_overwriting_saved_preferences(service):
    row = service.create_workspace("A", instructions="Saved")
    oversized = "x" * (MAX_WORKSPACE_INSTRUCTIONS_CHARS + 1)
    with pytest.raises(WorkspaceError, match="at most"):
        service.update_workspace(row["workspace_id"], instructions=oversized)
    with pytest.raises(WorkspaceError, match="at most"):
        service.create_workspace("Invalid", instructions=oversized)
    assert service.workspace_instructions(row["workspace_id"]) == "Saved"
