from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import analytics, service
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def log(
    store: LanguageStore, lexeme: str, rating: int, at: datetime, new: bool = False, ms: int = 5000
):
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO reviews(lexeme_id, lang, rating, reviewed_at, duration_ms, was_new) "
            "VALUES (?,?,?,?,?,?)",
            (lexeme, "de", rating, at.isoformat(), ms, int(new)),
        )


def mistake(store: LanguageStore, type_: str, wrong: str, right: str, at: datetime):
    with store.connect() as conn:
        practice = conn.execute(
            "INSERT INTO practice(lang, kind, input, result, correct, created_at) VALUES "
            "('de','sentence','x','{}',0,?)",
            (at.isoformat(),),
        ).lastrowid
        conn.execute(
            "INSERT INTO mistakes(practice_id, lang, type, wrong, right, why, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (practice, "de", type_, wrong, right, "because", at.isoformat()),
        )


def test_empty_language_has_zeroed_progress(store: LanguageStore) -> None:
    data = analytics.progress(store, "de")
    assert len(data["activity"]["days"]) == analytics.ACTIVITY_DAYS
    assert data["activity"]["streak"] == 0
    assert data["retention"]["recent"] == {"passed": 0, "total": 0, "rate": None}
    assert len(data["retention"]["weeks"]) == analytics.RETENTION_WEEKS
    assert data["growth"]["words"] == 0 and data["growth"]["weeks"] == []
    assert len(data["forecast"]["days"]) == analytics.FORECAST_DAYS
    assert data["grammar"]["points"] == [] and data["mistakes"]["repeated"] == []


def test_retention_counts_only_real_memory_tests() -> None:
    t0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
    reviews = [
        {"lexeme_id": "a", "rating": 3, "at": t0, "was_new": 1},  # first showing
        {
            "lexeme_id": "a",
            "rating": 1,
            "at": t0 + timedelta(minutes=10),
            "was_new": 0,
        },  # learning step
        {
            "lexeme_id": "a",
            "rating": 3,
            "at": t0 + timedelta(days=2),
            "was_new": 0,
        },  # young, passed
        {
            "lexeme_id": "a",
            "rating": 1,
            "at": t0 + timedelta(days=30),
            "was_new": 0,
        },  # mature, failed
    ]
    tests = analytics.memory_tests(reviews)
    assert [(t["passed"], t["mature"]) for t in tests] == [(True, False), (False, True)]


def test_activity_streak_minutes_and_retention(store: LanguageStore) -> None:
    now = datetime.now(UTC)
    # A minute back, but never across midnight (the test may run at 00:00 UTC).
    back = min(timedelta(minutes=1), now - now.replace(hour=0, minute=0, second=0, microsecond=0))
    for days_ago in (2, 1, 0):
        log(
            store,
            "de:de0",
            3,
            now - timedelta(days=days_ago) - back,
            new=days_ago == 2,
            ms=600_000,
        )
    data = analytics.progress(store, "de")
    activity = data["activity"]
    assert activity["streak"] == 3 and activity["best_streak"] == 3 and activity["studied_today"]
    assert activity["reviews_total"] == 3
    # Idle time is capped at a minute per card.
    assert activity["minutes_total"] == 3
    assert activity["days"][-1]["reviews"] == 1
    assert data["retention"]["recent"] == {"passed": 2, "total": 2, "rate": 1.0}


def test_growth_and_forecast_from_cards(store: LanguageStore) -> None:
    service.review(store, "de", "de:de0", 3)
    service.review(store, "de", "de:de1", 1)
    service.set_status(store, "de", "de:de2", "known")
    data = analytics.progress(store, "de")
    assert data["growth"]["words"] == 3
    assert data["growth"]["known"] == 1 and data["growth"]["learning"] == 2
    assert data["growth"]["weeks"][-1]["words"] == 3
    # Both learning cards come back within the fortnight (today, counting anything overdue).
    assert sum(day["due"] for day in data["forecast"]["days"]) == 2


def test_grammar_points_from_lessons_and_drills(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO courses(id, lang, title, path, status, created_at) VALUES "
            "('c','de','Book','x.pdf','ready','2026-01-01')"
        )
    store.add_lessons(
        "c",
        [
            {"title": "1. Hallo", "page_start": 1, "page_end": 2, "text": "t"},
            {"title": "2. Essen", "page_start": 3, "page_end": 4, "text": "t"},
        ],
    )
    lessons = store.lessons("c")
    store.update_lesson(
        lessons[0]["id"],
        status="ready",
        data={"grammar": [{"point": "Present tense"}, {"point": "Word order"}]},
        progress={"score": 0.95, "attempts": 2},
    )
    store.update_lesson(
        lessons[1]["id"], status="ready", data={"grammar": [{"point": "Accusative"}]}
    )
    now = datetime.now(UTC)
    mistake(store, "case", "der Apfel", "den Apfel", now - timedelta(days=1))
    mistake(store, "case", "ein Hund", "einen Hund", now - timedelta(days=40))
    mistake(store, "spelling", "Fahrad", "Fahrrad", now)
    data = analytics.progress(store, "de")
    points = {p["point"]: p for p in data["grammar"]["points"]}
    assert points["Present tense"]["status"] == "mastered"
    assert points["Present tense"]["seen_in"] == ["1. Hallo"]
    assert points["Accusative"]["status"] == "new"
    assert data["grammar"]["counts"] == {"mastered": 2, "new": 1}
    # Not practised first (weakest first), then mastered points in textbook order.
    assert [p["point"] for p in data["grammar"]["points"]] == [
        "Accusative",
        "Present tense",
        "Word order",
    ]
    # Spelling is not a grammar area.
    assert data["grammar"]["areas"] == [{"type": "case", "recent": 1, "earlier": 1, "total": 2}]


def test_repeated_mistakes_are_grouped(store: LanguageStore) -> None:
    now = datetime.now(UTC)
    mistake(store, "case", "der Apfel", "den Apfel", now - timedelta(days=3))
    mistake(store, "case", "die Apfel", "den Apfel", now)
    mistake(store, "gender", "das Tisch", "der Tisch", now)
    data = analytics.progress(store, "de")["mistakes"]
    assert data["total"] == 3
    assert data["repeated"][0]["right"] == "den Apfel"
    assert data["repeated"][0]["wrong"] == ["der Apfel", "die Apfel"]
    assert len(data["repeated"]) == 1
    assert data["weeks"][-1]["checked"] >= 1


def test_progress_route(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    response = client.get("/api/languages/de/progress", params={"tz": "Europe/Berlin"})
    assert response.status_code == 200
    assert set(response.json()) == {
        "activity",
        "retention",
        "growth",
        "forecast",
        "grammar",
        "mistakes",
        "listening",
        "schedule",
    }
    assert response.json()["schedule"]["personal"] is False
    assert client.get("/api/languages/xx/progress").status_code in {400, 404}
    json.dumps(response.json())
