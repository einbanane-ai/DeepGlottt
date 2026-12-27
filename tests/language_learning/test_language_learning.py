from __future__ import annotations

from datetime import UTC, datetime, timedelta
import gzip
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import service, srs
from deepglottt.language_learning.store import SEED_DIR, LanguageStore


def write_seed(directory: Path, code: str, words: list[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with gzip.open(directory / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
        for rank, word in enumerate(words, 1):
            row = {
                "rank": rank,
                "word": word,
                "pos": "noun",
                "glosses": [{"text": f"gloss {word}", "pos": "noun"}],
            }
            if code == "pl" and rank == 1:
                row["links"] = [
                    {"kind": "shared", "lang": "de", "term": "de0", "target": "de:de0"},
                    {"kind": "false_friend", "lang": "en", "term": "pl0", "means": "gloss"},
                ]
            if code == "pl" and rank == 2:
                row["links"] = [{"kind": "cognate", "lang": "en", "term": "x", "same": True}]
            handle.write(json.dumps(row) + "\n")


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def test_profiles_seeded_with_defaults(store: LanguageStore) -> None:
    profiles = {p["lang"]: p for p in store.profiles()}
    assert list(profiles) == ["de", "fr", "pl", "ja", "nl"]
    assert profiles["de"]["mode"] == "reactivation"
    assert profiles["ja"]["mode"] == "foundation"
    assert profiles["pl"]["level"] == "A0"


def test_queue_mixes_due_reviews_with_daily_new_words(store: LanguageStore) -> None:
    store.update_profile("de", {"daily_new": 5})
    data = service.queue(store, "de")
    assert [card["word"] for card in data["cards"]] == ["de0", "de1", "de2", "de3", "de4"]
    assert all(card["is_new"] for card in data["cards"])
    assert set(data["cards"][0]["previews"]) == {"1", "2", "3", "4"}


def test_review_introduces_card_and_consumes_daily_new_budget(store: LanguageStore) -> None:
    store.update_profile("de", {"daily_new": 3})
    result = service.review(store, "de", "de:de0", 3)
    assert result["word"]["card"]["status"] == "learning"
    assert result["repeat_in_session"] is True  # first "good" is a short learning step
    summary = service.overview(store)["languages"][0]
    assert summary["counts"]["new_today"] == 1
    assert summary["counts"]["new_available"] == 2
    assert summary["counts"]["reviews_today"] == 1


def test_easy_new_card_graduates_out_of_the_session(store: LanguageStore) -> None:
    result = service.review(store, "fr", "fr:fr0", 4)
    assert result["repeat_in_session"] is False
    assert result["due_in_seconds"] > 86400 / 2


def test_known_and_skipped_words_leave_the_queue(store: LanguageStore) -> None:
    store.update_profile("pl", {"daily_new": 2})
    service.set_status(store, "pl", "pl:pl0", "known")
    service.set_status(store, "pl", "pl:pl1", "skipped")
    words = [card["word"] for card in service.queue(store, "pl")["cards"]]
    # "known" spends today's new-word budget (it was introduced); "skipped" does not.
    assert words == ["pl2"]
    service.set_status(store, "pl", "pl:pl0", "reset")
    assert store.lexeme("pl:pl0")["card"] is None


def test_due_cards_come_back(store: LanguageStore, monkeypatch: pytest.MonkeyPatch) -> None:
    service.review(store, "ja", "ja:ja0", 4)
    later = datetime.now(UTC) + timedelta(days=60)
    monkeypatch.setattr(service, "now_utc", lambda: later)
    store.update_profile("ja", {"daily_new": 0})
    cards = service.queue(store, "ja")["cards"]
    assert [c["word"] for c in cards] == ["ja0"]
    assert cards[0]["is_new"] is False


def test_streak_counts_consecutive_days(store: LanguageStore) -> None:
    now = datetime.now(UTC)
    for days_ago in (0, 1, 2, 4):
        store.log_review("de:de0", "de", 3, now - timedelta(days=days_ago), None, False)
    assert service.overview(store)["activity"]["streak"] == 3


def test_seed_refresh_keeps_existing_cards(store: LanguageStore, tmp_path: Path) -> None:
    service.review(store, "de", "de:de5", 3)
    write_seed(tmp_path / "seed", "de", ["de5", "neu"])
    store.ensure_seeded("de")
    assert store.lexeme("de:de5")["card"]["status"] == "learning"
    assert store.lexeme("de:de5")["rank"] == 1


def test_srs_rejects_bad_ratings() -> None:
    with pytest.raises(ValueError):
        srs.review(None, 5)


def test_bundled_seeds_cover_four_languages() -> None:
    for code in ("de", "fr", "pl", "ja"):
        path = SEED_DIR / f"{code}.jsonl.gz"
        assert path.exists(), path
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            first = json.loads(handle.readline())
        assert first["rank"] == 1 and first["glosses"]


def test_router_round_trip(store: LanguageStore, monkeypatch: pytest.MonkeyPatch) -> None:
    from deepglottt.api.routers import languages as router_module

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)

    overview = client.get("/api/languages/overview", params={"tz": "America/New_York"}).json()
    assert [row["code"] for row in overview["languages"]] == ["de", "fr", "pl", "ja", "nl"]

    assert (
        client.put("/api/languages/fr/profile", json={"level": "B2", "daily_new": 20}).json()[
            "level"
        ]
        == "B2"
    )
    assert client.put("/api/languages/fr/profile", json={"level": "Z9"}).status_code == 422

    card = client.get("/api/languages/fr/queue").json()["cards"][0]
    reviewed = client.post(
        "/api/languages/fr/review", json={"lexeme_id": card["id"], "rating": 3}
    ).json()
    assert reviewed["word"]["id"] == card["id"]

    assert client.get("/api/languages/xx/queue").status_code == 404
    assert (
        client.post(
            "/api/languages/fr/review", json={"lexeme_id": "fr:nope", "rating": 3}
        ).status_code
        == 404
    )
    listing = client.get("/api/languages/fr/words", params={"status": "learning"}).json()
    assert listing["total"] == 1


def test_search_prefers_the_word_over_meanings(store: LanguageStore) -> None:
    store.ensure_seeded("de")
    rows, total = store.words("de", query="de12")
    assert rows[0]["word"] == "de12"
    rows, _ = store.words("de", query="gloss de3")
    assert rows[0]["word"] == "de3"


def test_links_filter_count_and_show_status_of_related_words(store: LanguageStore) -> None:
    store.ensure_seeded("de")
    service.review(store, "de", "de:de0", 4)
    listing = service.words(store, "pl", "", "", 0, 50, link="false_friend")
    assert [w["word"] for w in listing["words"]] == ["pl0"]
    shared = next(link for link in listing["words"][0]["links"] if link["kind"] == "shared")
    assert shared["status"] == "learning"
    assert service.words(store, "pl", "", "", 0, 50, link="cognate_same")["total"] == 1
    counts = service.overview(store)["languages"][2]["links"]
    assert counts["false_friend"] == 1 and counts["shared"] == 1 and counts["cognate_same"] == 1


def test_seed_refresh_drops_unstudied_words_that_left_the_deck(
    store: LanguageStore, tmp_path: Path
) -> None:
    store.ensure_seeded("fr")
    service.review(store, "fr", "fr:fr1", 3)
    write_seed(tmp_path / "seed", "fr", ["fr0", "nouveau"])
    store.ensure_seeded("fr")
    ids = {w["id"] for w in store.words("fr", limit=100)[0]}
    assert ids == {"fr:fr0", "fr:nouveau", "fr:fr1"}  # fr1 kept: it has a card


def test_ai_status_reports_which_local_model_is_active(monkeypatch: pytest.MonkeyPatch) -> None:
    from deepglottt.language_learning import ai_status as module

    monkeypatch.delenv("DEEPGLOTTT_MAC_LLM", raising=False)
    monkeypatch.delenv("DEEPGLOTTT_PI_LLM", raising=False)
    assert module.ai_status(force=True)["active"] == "unconfigured"

    monkeypatch.setenv("DEEPGLOTTT_MAC_LLM", "http://mac:11434")
    monkeypatch.setenv("DEEPGLOTTT_PI_LLM", "http://pi:11434")
    online = {"http://mac:11434": False, "http://pi:11434": True}
    monkeypatch.setattr(module, "_online", lambda url: online[url])
    status = module.ai_status(force=True)
    assert status["active"] == "pi" and status["mac"]["online"] is False
    online["http://mac:11434"] = True
    assert module.ai_status()["active"] == "pi"  # cached
    assert module.ai_status(force=True)["active"] == "mac"


def test_dutch_is_a_deck_language() -> None:
    from deepglottt.language_learning import grammar_check, instructor, tutor
    from deepglottt.language_learning.languages import LANGUAGES

    dutch = LANGUAGES["nl"]
    assert dutch.articles == {"m": "de", "f": "de", "c": "de", "n": "het"}
    items = grammar_check.GRAMMAR["nl"]
    assert len(items) >= 8 and all(answer in options for _, _, options, answer in items)
    assert [level for level, *_ in items] == sorted(level for level, *_ in items)
    assert tutor.PERSONAS["nl"] and "nl" in tutor.LANGUAGE_GUIDANCE
    assert instructor.STARTER_GRAMMAR["nl"] and "nl" in instructor.CALENDAR_COLOR


def test_profiles_come_back_after_a_reset(store) -> None:
    from deepglottt.language_learning import service

    with store.connect() as conn:
        conn.execute("DELETE FROM profiles")
    assert store.profile("nl")["level"] == "A0"
    assert [row["code"] for row in service.overview(store)["languages"]] == [
        "de",
        "fr",
        "pl",
        "ja",
        "nl",
    ]


def test_search_ignores_case_beyond_ascii_and_takes_signs_literally(tmp_path) -> None:
    store = LanguageStore(tmp_path / "words.db")
    store.ensure_seeded("de")
    assert store.find_word("de", "übung") == "de:Übung"
    assert not store.words("de", query="%")[0]
