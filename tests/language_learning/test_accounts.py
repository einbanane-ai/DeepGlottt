"""Language data per account: each person's words are their own, background work runs per account."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from deepglottt.language_learning import accounts, anki, lesson_tests, service
from deepglottt.language_learning.store import get_language_store, lexeme_id


@pytest.fixture
def household(tmp_path: Path, monkeypatch):
    from deepglottt.multi_user import identity, paths

    admin_root = (tmp_path / "data").resolve()
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(paths, "ADMIN_WORKSPACE_ROOT", admin_root)
    monkeypatch.setattr(paths, "USERS_ROOT", admin_root / "users")
    monkeypatch.setattr(paths, "SYSTEM_ROOT", admin_root / "system")
    monkeypatch.setattr(paths, "LEGACY_MULTI_USER_ROOT", tmp_path / "multi-user")
    monkeypatch.setattr(paths, "_path_services", {})
    users = {
        "anna": {"id": "u_anna", "role": "admin"},
        "ben": {"id": "u_ben", "role": "user"},
        "cleo": {"id": "u_cleo", "role": "user"},
    }
    monkeypatch.setattr(identity, "load_users", lambda *a, **k: users)
    monkeypatch.setattr(accounts, "_auth_enabled", lambda: True)
    return {u.username: u for u in accounts.accounts()}


def test_accounts_lists_admin_workspace_then_ordinary_users(household) -> None:
    assert list(household) == ["local", "ben", "cleo"]
    assert household["ben"].scope.kind == "user"


def test_accounts_without_auth_is_only_the_admin(monkeypatch) -> None:
    monkeypatch.setattr(accounts, "_auth_enabled", lambda: False)
    assert [u.username for u in accounts.accounts()] == ["local"]


def test_each_account_has_its_own_words(household) -> None:
    with accounts.acting_as(household["ben"]):
        ben = get_language_store()
        ben.ensure_seeded("de")
        service.review(ben, "de", lexeme_id("de", "Haus"), 3)
    with accounts.acting_as(household["local"]):
        admin = get_language_store()
        admin.ensure_seeded("de")
    assert ben.db_path != admin.db_path
    assert "users/u_ben" in str(ben.db_path)
    assert ben.lexeme(lexeme_id("de", "Haus"))["card"] is not None
    assert admin.lexeme(lexeme_id("de", "Haus"))["card"] is None
    # cleo never opened the languages part: skipped, and no database made for her
    seen = [user.username for user, _store in accounts.each_store()]
    assert seen == ["local", "ben"]
    assert not accounts.language_db_path(household["cleo"]).exists()


def test_each_store_acts_as_the_account(household) -> None:
    with accounts.acting_as(household["ben"]):
        get_language_store().ensure_seeded("de")
    from deepglottt.multi_user.context import get_current_user

    for user, store in accounts.each_store():
        assert get_current_user().username == user.username
        assert store.db_path == accounts.language_db_path(user).resolve()


def test_queued_test_workers_run_per_account(household, monkeypatch) -> None:
    started: list[str] = []

    async def fake_loop(store) -> None:
        started.append(str(store.db_path))
        await asyncio.sleep(3600)

    monkeypatch.setattr(lesson_tests, "_queue_loop", fake_loop)
    monkeypatch.setattr(lesson_tests, "_workers", {})
    stores = []
    for name in ("local", "ben"):
        with accounts.acting_as(household[name]):
            stores.append(get_language_store())

    async def run() -> None:
        for store in stores:
            lesson_tests.start_queue_worker(store)
            lesson_tests.start_queue_worker(store)  # idempotent
        await asyncio.sleep(0)
        for task in lesson_tests._workers.values():
            task.cancel()

    asyncio.run(run())
    assert sorted(started) == sorted(str(s.db_path) for s in stores)


def test_anki_preview_belongs_to_its_account(household) -> None:
    with accounts.acting_as(household["ben"]):
        ben = get_language_store()
        ben.ensure_seeded("de")
        ben.set_status(lexeme_id("de", "Haus"), "de", "learning", service.now_utc())
        blob, _count = anki.export(ben, "de", "DeepGlottt::German")
        token = anki.preview(ben, "de", blob)["token"]
    with accounts.acting_as(household["local"]):
        admin = get_language_store()
        with pytest.raises(ValueError):
            anki.apply(admin, "de", token)
