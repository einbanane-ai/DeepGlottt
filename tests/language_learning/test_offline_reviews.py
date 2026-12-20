from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from deepglottt.language_learning import service
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def test_pack_holds_cards_due_soon_and_todays_new_words(store: LanguageStore) -> None:
    service.review(store, "de", "de:de0", 3)  # due again in minutes: inside the next 24 h
    pack = service.offline_pack(store, "de")

    ids = [card["id"] for card in pack["cards"]]
    assert ids[0] == "de:de0"
    assert pack["cards"][0]["is_new"] is False
    assert all(card["is_new"] for card in pack["cards"][1:])
    assert len(ids) == len(set(ids)) and len(ids) > 1
    assert pack["lang"] == "de" and pack["saved_at"]


def test_an_offline_rating_is_applied_at_the_time_it_was_given(store: LanguageStore) -> None:
    given = datetime.now(UTC) - timedelta(hours=5)
    result = service.review(store, "de", "de:de1", 3, 4000, reviewed_at=given)

    assert "skipped" not in result
    word = store.lexeme("de:de1")
    assert datetime.fromisoformat(word["card"]["last_review"]) == given
    with store.connect() as conn:
        logged = conn.execute("SELECT reviewed_at FROM reviews WHERE lexeme_id='de:de1'").fetchone()
    assert datetime.fromisoformat(logged["reviewed_at"]) == given


def test_a_stale_offline_rating_is_skipped(store: LanguageStore) -> None:
    service.review(store, "de", "de:de2", 3)  # reviewed online just now
    before = store.lexeme("de:de2")["card"]

    result = service.review(
        store, "de", "de:de2", 1, reviewed_at=datetime.now(UTC) - timedelta(hours=1)
    )

    assert result["skipped"] is True
    assert store.lexeme("de:de2")["card"] == before


def test_too_old_or_future_offline_ratings(store: LanguageStore) -> None:
    with pytest.raises(ValueError, match="too old"):
        service.review(store, "de", "de:de3", 3, reviewed_at=datetime.now(UTC) - timedelta(days=30))
    # A clock running ahead never schedules from the future.
    service.review(store, "de", "de:de4", 3, reviewed_at=datetime.now(UTC) + timedelta(days=2))
    last = datetime.fromisoformat(store.lexeme("de:de4")["card"]["last_review"])
    assert last <= datetime.now(UTC)
