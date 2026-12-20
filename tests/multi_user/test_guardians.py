from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _client(mu_isolated_root, monkeypatch) -> tuple[TestClient, dict]:
    from deepglottt.api.routers import auth as auth_router
    from deepglottt.api.routers import multi_user as multi_user_router
    from deepglottt.book import engine as engine_module
    from deepglottt.book import storage as storage_module
    from deepglottt.book.models import Book
    from deepglottt.book.storage import BookStorage
    from deepglottt.multi_user.identity import save_user
    from deepglottt.multi_user.paths import get_admin_path_service
    from deepglottt.services.auth import TokenPayload, hash_password

    root = save_user("root", hash_password("root-password"), role="admin")
    guardian = save_user("guardian", hash_password("guardian-password"))
    learner = save_user("learner", hash_password("learner-password"), preset="learner")
    stranger = save_user("stranger", hash_password("stranger-password"))
    tokens = {
        "root-token": TokenPayload(username="root", role="admin", user_id=root["id"]),
        "guardian-token": TokenPayload(username="guardian", role="user", user_id=guardian["id"]),
        "learner-token": TokenPayload(username="learner", role="user", user_id=learner["id"]),
        "stranger-token": TokenPayload(username="stranger", role="user", user_id=stranger["id"]),
    }
    monkeypatch.setattr(auth_router, "AUTH_ENABLED", True)
    monkeypatch.setattr(auth_router, "decode_token", lambda token: tokens.get(token))
    monkeypatch.setattr(multi_user_router, "POCKETBASE_ENABLED", False)

    storage_module._storages.clear()
    engine_module._engines.clear()
    BookStorage(path_service=get_admin_path_service()).save_book(
        Book(id="bk_approved", title="Approved")
    )
    BookStorage(path_service=get_admin_path_service()).save_book(
        Book(id="bk_private", title="Private")
    )

    app = FastAPI()
    app.include_router(multi_user_router.router, prefix="/api/multi-user")
    return TestClient(app), {
        "root": root,
        "guardian": guardian,
        "learner": learner,
    }
