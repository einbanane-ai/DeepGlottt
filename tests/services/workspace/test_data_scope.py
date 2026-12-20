"""Real-store tests for workspace boundaries and asynchronous scope capture."""

from __future__ import annotations

import asyncio

import pytest

from deepglottt.multi_user.models import CurrentUser, UserScope
from deepglottt.multi_user.paths import get_account_path_service, user_context
from deepglottt.services.path_service import get_path_service
from deepglottt.services.workspace import ContentWorkspaceService, WorkspaceError
from deepglottt.services.workspace.context import workspace_context


@pytest.fixture
def account(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPGLOTTT_WORKSPACE_ROOT", raising=False)
    user = CurrentUser("scope-test", "test", "admin", UserScope("admin", "scope-test", tmp_path))
    with user_context(user):
        get_account_path_service().ensure_all_directories()
        yield ContentWorkspaceService()


@pytest.mark.asyncio
async def test_sessions_and_turns_are_not_accessible_from_other_workspaces(account):
    from deepglottt.services.session import get_sqlite_session_store

    a = account.create_workspace("A")["workspace_id"]
    with workspace_context(a):
        store = get_sqlite_session_store()
        session = await store.create_session()
        turn = await store.create_turn(session["id"])
        await store.add_message(session["id"], "user", "private")
        assert session["preferences"]["workspace_id"] == a
    with workspace_context():
        other = get_sqlite_session_store()
        assert await other.get_session(session["id"]) is None
        assert await other.get_turn(turn["id"]) is None
        assert await other.get_messages(session["id"]) == []


@pytest.mark.asyncio
async def test_chat_attachments_are_searchable_in_selected_workspace(account):
    from deepglottt.services.storage.attachment_store import (
        _legacy_attachment_root,
        get_attachment_store,
    )

    selected = account.create_workspace("Selected")["workspace_id"]
    for workspace_id in ("", selected):
        binding = (
            account.general_binding() if not workspace_id else account.binding_by_id(workspace_id)
        )
        with workspace_context(workspace_id):
            store = get_attachment_store()
            assert store.root == binding.root / "chat" / "attachments"
            await store.put(
                session_id="chat-one",
                attachment_id="new",
                filename="current-notes.txt",
                data=b"current attachment",
            )
            assert account.search(binding, "current-notes.txt") == [
                {
                    "path": "chat/attachments/chat-one/new_current-notes.txt",
                    "line": None,
                    "preview": "new_current-notes.txt",
                }
            ]

            legacy = _legacy_attachment_root() / "chat-one" / "old_previous-notes.txt"
            legacy.parent.mkdir(parents=True, exist_ok=True)
            legacy.write_bytes(b"previous attachment")
            assert (
                store.resolve_path(
                    session_id="chat-one", attachment_id="old", filename="previous-notes.txt"
                )
                == legacy
            )
            await store.materialize_session("chat-one")
            assert not legacy.exists()
            assert (
                store.resolve_path(
                    session_id="chat-one", attachment_id="old", filename="previous-notes.txt"
                )
                == binding.root / "chat" / "attachments" / "chat-one" / "old_previous-notes.txt"
            )
            assert account.search(binding, "previous-notes.txt")[0]["path"].startswith(
                "chat/attachments/chat-one/"
            )


@pytest.mark.asyncio
async def test_background_task_and_thread_keep_original_workspace(account):
    a, b = account.create_workspace("A"), account.create_workspace("B")
    ready = asyncio.Event()

    async def work():
        await ready.wait()
        path = await asyncio.to_thread(lambda: get_path_service().get_book_dir())
        path.mkdir(parents=True, exist_ok=True)
        (path / "finished.txt").write_text("A")
        return path

    with workspace_context(a["workspace_id"]):
        task = asyncio.create_task(work())
    with workspace_context(b["workspace_id"]):
        ready.set()
        original = await task
        assert original != get_path_service().get_book_dir()
        assert not (get_path_service().get_book_dir() / "finished.txt").exists()


def test_invalid_scope_never_falls_back_to_default(account, tmp_path):
    with pytest.raises(WorkspaceError):
        with workspace_context("ws_missing"):
            pass
    with pytest.raises(WorkspaceError):
        with workspace_context(account.system_binding().workspace_id):
            pass
    row = account.create_workspace("A")
    with workspace_context(row["workspace_id"]):
        other = CurrentUser(
            "other", "other", "admin", UserScope("admin", "other", tmp_path / "other")
        )
        with user_context(other):
            assert get_path_service().workspace_root == other.scope.root
        assert get_path_service().scope.workspace_id == row["workspace_id"]
