from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import desk, service
from deepglottt.language_learning.store import LanguageStore, lexeme_id


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    store = LanguageStore(tmp_path / "languages.db")
    for code in ("fr", "pl", "ja", "nl"):
        store.update_profile(code, {"active": False})
    store.ensure_seeded("de")
    return store


def _due_now(store: LanguageStore, word: str) -> str:
    ident = lexeme_id("de", word)
    service.review(store, "de", ident, 3)
    with store.connect() as conn:
        conn.execute("UPDATE cards SET due='2000-01-01T00:00:00+00:00' WHERE lexeme_id=?", (ident,))
    return ident


def test_meaning_drops_usage_notes() -> None:
    word = {
        "glosses": [
            {"text": "(copulative, past participle geworden) to become; to get"},
            {"text": "(auxiliary) will"},
        ]
    }
    assert desk.meaning(word) == "to become; will"
    assert desk.meaning({"glosses": [], "romanization": "a"}) == "a"
    assert (
        desk.meaning({"glosses": [{"text": "in"}, {"text": "in, inside"}, {"text": "into"}]})
        == "in; into"
    )
    long = {"glosses": [{"text": "to be"}, {"text": "Used to indicate dates, times of day"}]}
    assert desk.meaning(long) == "to be"
    mixed = {
        "pos": "verb",
        "glosses": [{"text": "to be", "pos": "verb"}, {"text": "his", "pos": "det"}],
    }
    assert desk.meaning(mixed) == "to be"
    mens = {"glosses": [{"text": "human, any member of the species Homo sapiens"}]}
    assert desk.meaning(mens) == "human"


def test_quick_card_only_due_cards(store) -> None:
    assert desk.quick_card(store) == {"card": None, "due": 0}
    ident = _due_now(store, "Haus")
    answer = desk.quick_card(store, "Europe/Berlin")
    card = answer["card"]
    assert answer["due"] == 1
    assert card["id"] == ident and card["word"] == "Haus" and card["article"] == "das"
    assert card["meaning"] and not card["is_new"]
    assert set(card["previews"]) == {"1", "2", "3", "4"}


def test_word_of_the_day_is_stable_and_skips_function_words(store) -> None:
    upcoming = desk.word_of_the_day(store, day=date(2026, 11, 20))
    assert upcoming["word"]["is_new"]  # nothing started yet: a word coming up
    now = datetime.now(UTC)
    for word in ("Haus", "der", "zu", "gehen", "gut", "Zeit"):
        store.set_status(lexeme_id("de", word), "de", "known", now)
    days = [desk.word_of_the_day(store, day=date(2026, 12, d))["word"] for d in range(1, 29)]
    assert all(w["word"] in {"Haus", "gehen", "gut", "Zeit"} for w in days)
    assert len({w["word"] for w in days}) > 1
    again = desk.word_of_the_day(store, day=date(2026, 12, 5))["word"]
    assert again["word"] == days[4]["word"]


def test_word_of_the_day_stays_when_a_word_is_started(store) -> None:
    picked = desk.word_of_the_day(store, day=date(2026, 12, 20))["word"]
    for word in ("Haus", "gehen", "gut", "Zeit"):
        store.set_status(lexeme_id("de", word), "de", "known", datetime.now(UTC))
    assert desk.word_of_the_day(store, day=date(2026, 12, 20))["word"]["id"] == picked["id"]


def test_languages_take_turns(store) -> None:
    store.update_profile("fr", {"active": True})
    store.ensure_seeded("fr")
    seen = {desk.word_of_the_day(store, day=date(2026, 12, d))["word"]["lang"] for d in (1, 2)}
    assert seen == {"de", "fr"}


def test_routes(store, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    _due_now(store, "Haus")
    card = client.get("/api/languages/quick-card?tz=Europe/Berlin").json()["card"]
    assert card["word"] == "Haus"
    reviewed = client.post("/api/languages/de/review", json={"lexeme_id": card["id"], "rating": 3})
    assert reviewed.status_code == 200
    assert client.get("/api/languages/quick-card").json()["card"] is None
    today = client.get("/api/languages/word-of-the-day?tz=Europe/Berlin").json()
    assert today["word"]["lang"] == "de" and today["date"]


def test_french_articles_before_a_vowel_or_h() -> None:
    from deepglottt.language_learning.languages import article_for

    nouns = {"eau": "l'", "homme": "l'", "héros": "le", "yaourt": "le", "maison": "la"}
    for word, article in nouns.items():
        gender = "f" if word in ("eau", "maison") else "m"
        assert article_for("fr", word, gender) == article, word
    assert article_for("de", "Haus", "n") == "das"


def test_crude_words_are_not_the_word_of_the_day() -> None:
    assert desk._crude({"glosses": [{"text": "(vulgar) shit", "tags": []}]})
    assert desk._crude({"glosses": [{"text": "idiot", "tags": ["derogatory"]}]})
    assert not desk._crude({"glosses": [{"text": "woman (adult)", "tags": []}]})
