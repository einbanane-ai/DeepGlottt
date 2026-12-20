from __future__ import annotations

import json
from pathlib import Path

import pytest

from deepglottt.language_learning import lesson_tests
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.textbook_progress import short_title, textbook_progress


def test_short_title_drops_edition_and_shop_noise() -> None:
    assert (
        short_title(
            "[Netzwerk neu] Netzwerk neu A1.1_ course and workbook - Hybrid edition allango"
            "{Stefanie Dengler, Paul Rusch, Helen Schmi"
        )
        == "Netzwerk neu A1.1"
    )
    assert short_title("856403712-Hurra-Po-Polsku-1-Podrcznik-Studenta") == "Hurra Po Polsku 1"
    assert short_title("Menschen A1.1 Kursbuch.pdf") == "Menschen A1.1"
    assert short_title("Kursbuch") == "Kursbuch"


def add_book(store: LanguageStore, course_id: str, lessons: int, created: str) -> None:
    store.create_course(course_id, "de", f"{course_id} Kursbuch.pdf", f"/tmp/{course_id}.pdf")
    store.add_lessons(
        course_id,
        [
            {"title": f"{i + 1}. Lektion", "page_start": i, "page_end": i, "text": ""}
            for i in range(lessons)
        ],
    )
    for i in range(lessons):
        data = {"summary": "You learn to order food. And more.", "grammar": []}
        if i == 1:
            data["grammar"] = [
                {"point": "Accusative case"},
                {"point": "Verb position"},
                {"point": "x"},
            ]
        store.update_lesson(f"{course_id}-{i + 1}", status="ready", data=data)
    with store.connect() as conn:
        conn.execute(
            "UPDATE courses SET status='ready', created_at=? WHERE id=?", (created, course_id)
        )


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    s = LanguageStore(tmp_path / "languages.db", seed_dir=tmp_path / "seed")
    for code in ("de", "fr", "pl", "ja", "nl"):
        s.update_profile(code, {"active": code in {"de", "fr"}})
    add_book(s, "a11", 3, "2026-01-01T00:00:00+00:00")
    add_book(s, "a12", 2, "2026-01-02T00:00:00+00:00")
    return s


def passed(store: LanguageStore, lesson_id: str) -> None:
    store.update_lesson(lesson_id, progress={"score": 0.9, "passed": True, "attempts": 1})


def test_first_book_with_lessons_left(store: LanguageStore) -> None:
    rows = textbook_progress(store)["textbooks"]
    assert [r["lang"] for r in rows] == ["de"]  # French has no textbook
    row = rows[0]
    assert (row["title"], row["book"], row["books"], row["total"], row["done"]) == (
        "a11",
        1,
        2,
        3,
        0,
    )
    assert row["current"] == {
        "id": "a11-1",
        "title": "1. Lektion",
        "topic": "You learn to order food",
    }
    assert row["next"]["topic"] == "Accusative case; Verb position"
    assert row["last_test"] is None and not row["finished"]


def test_progress_moves_on_and_counts_passed_lesson_tests(store: LanguageStore) -> None:
    passed(store, "a11-1")
    passed(store, "a11-3")
    lesson_tests.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO lesson_tests(id, lang, scope, lessons, exercises, source, best, attempts,"
            " last, passed_at, created_at) VALUES ('t1','de','lesson',?,'[]','claude',0.85,1,?,?,?)",
            (
                json.dumps([{"id": "a11-1"}, {"id": "a11-2"}]),
                json.dumps({"score": 0.85}),
                "2026-02-01T00:00:00+00:00",
                "2026-02-01T00:00:00+00:00",
            ),
        )
    row = textbook_progress(store)["textbooks"][0]
    assert (row["course_id"], row["book"], row["done"], row["total"]) == ("a12", 2, 0, 2)
    assert row["current"]["id"] == "a12-1"
    # The last test was on book 1's lessons, so book 2 has none yet.
    assert row["last_test"] is None
    for lesson in ("a12-1", "a12-2"):
        passed(store, lesson)
    row = textbook_progress(store)["textbooks"][0]
    assert row["finished"] and row["book"] == 2 and row["current"] is None


def test_last_test_score_for_the_book(store: LanguageStore) -> None:
    lesson_tests.ensure_schema(store)
    with store.connect() as conn:
        for test_id, score, at in (("old", 0.4, "2026-02-01"), ("new", 0.7, "2026-02-03")):
            conn.execute(
                "INSERT INTO lesson_tests(id, lang, scope, lessons, exercises, source, attempts,"
                " last, created_at) VALUES (?,'de','so_far',?,'[]','claude',1,?,?)",
                (test_id, json.dumps([{"id": "a11-1"}]), json.dumps({"score": score}), at),
            )
    row = textbook_progress(store)["textbooks"][0]
    assert row["last_test"] == {"score": 0.7, "at": "2026-02-03"}
    assert row["done"] == 0  # a failed or so-far test doesn't finish a lesson


def test_route_is_not_taken_for_a_language(store: LanguageStore, monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from deepglottt.api.routers import languages as router_module

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    response = TestClient(app).get("/api/languages/textbook-progress")
    assert response.status_code == 200
    assert [r["course_id"] for r in response.json()["textbooks"]] == ["a11"]
