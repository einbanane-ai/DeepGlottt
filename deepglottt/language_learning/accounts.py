"""Language data for every account on the server.

With accounts turned on (auth), each person has their own workspace and so their own
language database: ``data/user/…`` for the admin (the first account), and
``data/users/<id>/user/…`` for everyone else. Requests reach the right one on their own
(the request's user picks the workspace). Work that starts without a request, such as
resuming textbooks after a restart, goes through here so it runs once per account and
as that account (its AI calls, calendar and files are its own).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import logging

from deepglottt.multi_user.context import reset_current_user, set_current_user
from deepglottt.multi_user.models import CurrentUser

logger = logging.getLogger(__name__)


def _auth_enabled() -> bool:
    try:
        from deepglottt.services.auth import AUTH_ENABLED
    except Exception:  # noqa: BLE001
        return False
    return bool(AUTH_ENABLED)


def accounts() -> list[CurrentUser]:
    """The admin workspace, then every ordinary account (admins share the admin's)."""
    from deepglottt.multi_user.paths import local_admin_user, scope_for_user

    users = [local_admin_user()]
    if not _auth_enabled():
        return users
    try:
        from deepglottt.multi_user.identity import load_users

        records = load_users()
    except Exception:  # noqa: BLE001
        logger.warning("Could not read the accounts", exc_info=True)
        return users
    for username, record in records.items():
        if record.get("role") == "admin" or not record.get("id"):
            continue
        users.append(
            CurrentUser(
                id=str(record["id"]),
                username=str(username),
                role="user",
                scope=scope_for_user(str(record["id"]), is_admin=False),
            )
        )
    return users


@contextmanager
def acting_as(user: CurrentUser) -> Iterator[None]:
    token = set_current_user(user)
    try:
        yield
    finally:
        reset_current_user(token)


def language_db_path(user: CurrentUser):
    from deepglottt.multi_user.paths import get_path_service_for_scope

    return get_path_service_for_scope(user.scope).get_workspace_dir() / "languages" / "languages.db"


def each_store() -> Iterator[tuple[CurrentUser, object]]:
    """Every account that has language data, with its store, while acting as that account.

    Accounts that never opened the languages part are skipped (no empty database is
    made for them)."""
    from deepglottt.language_learning.store import get_language_store

    for user in accounts():
        if not language_db_path(user).exists():
            continue
        with acting_as(user):
            yield user, get_language_store()
