"""Crude words and crude side meanings stay hidden until the learner turns them on."""

from __future__ import annotations

from datetime import timedelta
import gzip
import json
from pathlib import Path
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import desk, ears, graded_reading, own_material, service
from deepglottt.language_learning.store import LanguageStore, now_utc


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    store = LanguageStore(tmp_path / "languages.db")
    store.ensure_seeded("de")
    return store


def _listed(store: LanguageStore, query: str) -> list[str]:
    return [w["word"] for w in service.words(store, "de", query, "", 0, 50)["words"]]


def _make_due(store: LanguageStore, lexeme_id: str) -> None:
    service.review(store, "de", lexeme_id, 3)
    with store.connect() as conn:
        past = (now_utc() - timedelta(days=1)).isoformat()
        conn.execute("UPDATE cards SET due=? WHERE lexeme_id=?", (past, lexeme_id))


def test_hidden_until_turned_on(store) -> None:
    assert "ficken" not in _listed(store, "ficken")
    assert "ficken" not in {w["word"] for w in store.new_words("de", 5000)}
    assert "ficken" not in graded_reading.vocabulary(store, "de", new_limit=5000)[1]
    assert "ficken" not in {w["word"] for w in store.words_in_rank_range("de", 1, 5000)}
    hidden_total = store.counts("de", now_utc(), now_utc())["total_words"]
    store.update_learner({"show_nsfw": True})
    assert "ficken" in _listed(store, "ficken")
    assert store.counts("de", now_utc(), now_utc())["total_words"] > hidden_total


def test_progress_is_kept_while_hidden(store) -> None:
    store.update_learner({"show_nsfw": True})
    _make_due(store, "de:ficken")
    assert store.due_count("de", now_utc()) == 1
    store.update_learner({"show_nsfw": False})
    assert store.due_count("de", now_utc()) == 0
    assert not store.due_cards("de", now_utc(), 10)
    assert desk.quick_card(store)["card"] is None
    assert service.review(store, "de", "de:ficken", 3)["word"]["word"] == "ficken"  # offline rating
    store.update_learner({"show_nsfw": True})
    assert store.lexeme("de:ficken")["card"]["reps"] == 2


def test_ordinary_words_lose_only_their_crude_meanings(store) -> None:
    def meanings() -> list[str]:
        return [g["text"] for g in store.lexeme("de:Schwanz")["glosses"]]

    assert meanings() == ["tail"]
    store.update_learner({"show_nsfw": True})
    assert any("dick" in m for m in meanings())


def test_words_the_learner_added_stay(store) -> None:
    store.queue(["de:geil"])
    assert "geil" in _listed(store, "geil")
    store.import_cards("de", [("de:Arsch", "known", None)])
    assert "Arsch" in _listed(store, "Arsch")
    # A word in the learner's own text still gets its meaning.
    found = own_material.Resolver(store, "de").resolve("ficken")
    assert found["id"] == "de:ficken" and found["meaning"]


def test_links_and_sound_pairs_leave_hidden_words_out(store) -> None:
    store.ensure_seeded("nl")

    def targets() -> set[str]:
        words = service.annotate_links(store, [store.lexeme("de:Konto")])
        return {k.get("target") for k in words[0]["links"]}

    assert "nl:kont" not in targets()
    for _ in range(20):
        assert "geil" not in json.dumps(ears.pair_set(store, "nl", "ij-ee", size=200))
    store.update_learner({"show_nsfw": True})
    assert "nl:kont" in targets()


def test_database_from_before_the_setting(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE lexemes (id TEXT PRIMARY KEY, lang TEXT NOT NULL, word TEXT NOT NULL, "
        "rank INTEGER NOT NULL, pos TEXT NOT NULL, data TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO lexemes VALUES ('de:ficken','de','ficken',1,'verb','{\"word\":\"ficken\"}')"
    )
    conn.commit()
    conn.close()
    store = LanguageStore(path)
    store.ensure_seeded("de")
    assert "ficken" not in _listed(store, "ficken")


def test_every_audited_word_is_flagged_in_the_decks() -> None:
    from deepglottt.language_learning import store as module

    audit = json.loads((module.SEED_DIR.parent / "content_audit.json").read_text("utf-8"))
    for code, words in audit["nsfw"].items():
        with gzip.open(module.seed_path(code), "rt", encoding="utf-8") as handle:
            flagged = {r["word"] for r in map(json.loads, handle) if r.get("nsfw")}
        assert flagged == set(words), code


def test_route(store, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    assert client.get("/api/languages/overview").json()["learner"]["show_nsfw"] is False
    assert client.put("/api/languages/nsfw", json={"show": True}).json() == {"show_nsfw": True}
    assert client.get("/api/languages/overview").json()["learner"]["show_nsfw"] is True
