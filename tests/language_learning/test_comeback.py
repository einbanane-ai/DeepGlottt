from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import comeback, service, srs
from deepglottt.language_learning.store import LanguageStore, card_state, iso, now_utc


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    store = LanguageStore(tmp_path / "languages.db")
    for code in ("fr", "pl", "ja", "nl"):
        store.update_profile(code, {"active": False})
    store.ensure_seeded("de")
    return store


def _away(store: LanguageStore, cards: int, days: int) -> list[str]:
    """`cards` words learnt, then `days` away: every card due, with different memory strengths."""
    words = service.new_words(store, "de", cards)
    for word in words:
        service.review(store, "de", word["id"], 3, duration_ms=6000)
    then = now_utc() - timedelta(days=days)
    with store.connect() as conn:
        for i, word in enumerate(words):  # learnt over ten days, `days` ago
            at = then - timedelta(days=i % 10)
            conn.execute(
                "UPDATE reviews SET reviewed_at=? WHERE lexeme_id=?", (iso(at), word["id"])
            )
            conn.execute(
                "UPDATE cards SET state='review', last_review=?, introduced_at=?, due=?, stability=? "
                "WHERE lexeme_id=?",
                (iso(then), iso(then), iso(then + timedelta(days=1)), 1.0 + i, word["id"]),
            )
    return [w["id"] for w in words]


def test_a_short_pile_is_welcomed_but_not_caught_up(store: LanguageStore) -> None:
    _away(store, 10, 20)
    back = service.language_summary(store, "de", now_utc(), service.zone("UTC"))["comeback"]
    assert back["away_days"] == 20
    assert back["due"] == 10 and back["minutes"] == 1  # 10 × 6 s
    assert not back["catching_up"] and not back["new_paused"]


def test_a_big_pile_pauses_new_words_and_saves_the_most_first(store: LanguageStore) -> None:
    _away(store, 60, 30)
    summary = service.language_summary(store, "de", now_utc(), service.zone("UTC"))
    back = summary["comeback"]
    assert back["catching_up"] and back["new_paused"]
    assert back["backlog_limit"] == comeback.MIN_BACKLOG
    assert back["days_to_clear"] >= 1
    assert summary["counts"]["new_available"] == 0

    cards = service.queue(store, "de", "UTC")["cards"]
    assert len(cards) == 60 and not any(c["is_new"] for c in cards)
    recall = [srs.retrievability(card_state(c), now_utc()) for c in cards]
    assert recall == sorted(recall, reverse=True)

    comeback.set_new_words(store, "de", keep=True)
    summary = service.language_summary(store, "de", now_utc(), service.zone("UTC"))
    assert summary["comeback"]["keep_new_words"] and not summary["comeback"]["new_paused"]
    assert summary["counts"]["new_available"] > 0
    # A pile bigger than one queue still leaves room for the day's new words.
    cards = service.queue(store, "de", "UTC", limit=40)["cards"]
    assert sum(c["is_new"] for c in cards) == summary["counts"]["new_available"]
    comeback.set_new_words(store, "de", keep=False)
    assert service.language_summary(store, "de", now_utc(), service.zone("UTC"))["comeback"][
        "new_paused"
    ]


def test_a_fresh_learner_is_not_coming_back(store: LanguageStore) -> None:
    back = service.language_summary(store, "de", now_utc(), service.zone("UTC"))["comeback"]
    assert back["away_days"] is None and back["due"] == 0 and not back["catching_up"]


def test_the_keep_switch_route(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router)
    client = TestClient(app)
    assert client.post("/de/comeback", json={"keep_new_words": True}).json() == {"ok": True}
    assert comeback.keeps_new_words(store, "de")
    assert client.post("/xx/comeback", json={"keep_new_words": True}).status_code in (400, 404)
