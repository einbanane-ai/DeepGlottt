from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import analytics, instructor, lesson_tests
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed

LESSON_DATA = [
    {
        "title": "Greetings",
        "summary": "Saying hello and introducing yourself.",
        "grammar": [
            {
                "point": "Present tense of sein",
                "explanation": "ich bin, du bist",
                "example": "Ich bin Anna = I am Anna",
            }
        ],
        "vocabulary": [
            {"word": "Hallo", "meaning": "hello"},
            {"word": "der Name", "meaning": "name"},
            {"word": "gut", "meaning": "good"},
            {"word": "danke", "meaning": "thanks"},
        ],
        "exercises": [
            {
                "type": "choice",
                "prompt": "Ich ___ Anna.",
                "choices": ["bin", "bist"],
                "answer": "bin",
            },
            {"type": "fill", "prompt": "Du ___ Tom.", "answer": "bist"},
            {"type": "translate", "prompt": "I am good.", "answer": "Ich bin gut."},
        ],
    },
    {
        "title": "Food",
        "summary": "Ordering food.",
        "grammar": [
            {
                "point": "Accusative",
                "explanation": "den for masculine",
                "example": "Ich esse den Apfel",
            }
        ],
        "vocabulary": [
            {"word": "der Apfel", "meaning": "apple"},
            {"word": "essen", "meaning": "to eat"},
            {"word": "das Brot", "meaning": "bread"},
        ],
        "exercises": [
            {
                "type": "choice",
                "prompt": "Ich esse ___ Apfel.",
                "choices": ["der", "den"],
                "answer": "den",
            },
            {"type": "fill", "prompt": "Wir ___ Brot.", "answer": "essen"},
        ],
    },
    {
        "title": "Travel",
        "summary": "Trains.",
        "grammar": [{"point": "Dative"}],
        "vocabulary": [],
        "exercises": [],
    },
]

CLAUDE_TEST = {
    "exercises": [
        {"type": "choice", "prompt": "Ich ___ den Apfel.", "choices": ["esse", "isst"], "answer": "esse", "lesson": "c-2", "point": "accusative"},
        {"type": "fill", "prompt": "Er hat ___ Hund.", "answer": "einen", "lesson": "c-2", "point": "Accusative"},
        {"type": "translate", "prompt": "I eat the bread.", "answer": "Ich esse das Brot.", "lesson": "c-2", "point": "Accusative"},
        {"type": "choice", "prompt": "Du ___ müde.", "choices": ["bist", "bin"], "answer": "bist", "lesson": "c-1", "point": "Present tense of sein"},
        {"type": "translate", "prompt": "Thanks, good.", "answer": "Danke, gut.", "lesson": "c-1", "point": "vocab"},
        {"type": "choice", "prompt": "Broken", "choices": ["a", "b"], "answer": "c", "lesson": "c-1", "point": "x"},
        {"type": "fill", "prompt": "Wir ___ Brot.", "answer": "essen", "lesson": "made-up", "point": ""},
    ]
}  # fmt: skip


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def add_book(store: LanguageStore, passed: int = 1, ready: int = 2) -> None:
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO courses(id, lang, title, path, status, created_at) VALUES "
            "('c','de','Book','x.pdf','ready','2026-01-01')"
        )
    store.add_lessons(
        "c",
        [
            {"title": f"{i + 1}. {d['title']}", "page_start": i, "page_end": i, "text": "t"}
            for i, d in enumerate(LESSON_DATA)
        ],
    )
    for i, data in enumerate(LESSON_DATA[:ready]):
        fields = {"status": "ready", "data": data}
        if i < passed:
            fields["progress"] = {"score": 0.9, "passed": True, "attempts": 1}
        store.update_lesson(f"c-{i + 1}", **fields)


def models(monkeypatch, claude=None, marks=None):
    """Claude answers the test prompt with `claude` and the marking prompt with `marks`."""

    async def fake_claude(system, prompt, model="haiku"):
        if "mark the translation" in system:
            return json.dumps(marks) if marks is not None else None
        return json.dumps(claude) if claude is not None else None

    async def broken(**_kwargs):
        raise RuntimeError("no model")

    monkeypatch.setattr(lesson_tests, "claude_complete", fake_claude)
    monkeypatch.setattr("deepglottt.services.llm.complete", broken)


def test_lessons_picked_for_each_scope(store: LanguageStore) -> None:
    add_book(store, passed=1, ready=2)
    current = lesson_tests.pick_lessons(store, "de", "lesson")
    assert [x["id"] for x in current] == ["c-2"]  # the first lesson not passed
    so_far = lesson_tests.pick_lessons(store, "de", "so_far")
    assert [x["id"] for x in so_far] == ["c-1", "c-2"]
    assert [x["id"] for x in lesson_tests.pick_lessons(store, "de", "so_far", "c-1")] == ["c-1"]
    assert lesson_tests.overview(store, "de")["current"]["id"] == "c-2"
    with pytest.raises(ValueError, match="isn't ready"):
        lesson_tests.pick_lessons(store, "de", "lesson", "c-3")


def test_no_textbook_no_test(store: LanguageStore) -> None:
    with pytest.raises(ValueError, match="Add a textbook"):
        lesson_tests.pick_lessons(store, "de", "so_far")
    assert lesson_tests.overview(store, "de") == {"current": None, "so_far": 0}


def test_prompt_carries_the_lessons_content(store: LanguageStore) -> None:
    add_book(store)
    lessons = lesson_tests.pick_lessons(store, "de", "so_far")
    _system, prompt = lesson_tests.test_prompt(store, "de", lessons)
    assert "[c-2] Food" in prompt and "grammar: Accusative" in prompt
    assert "der Apfel = apple" in prompt and "current lesson [c-2]" in prompt


def test_clean_test_keeps_lessons_and_points_valid(store: LanguageStore) -> None:
    add_book(store)
    lessons = lesson_tests.pick_lessons(store, "de", "so_far")
    items = lesson_tests.clean_test(CLAUDE_TEST, lessons)
    assert len(items) == 6  # the choice whose answer isn't a choice is dropped
    assert items[0]["point"] == "Accusative"  # matched to the lesson's spelling
    assert items[4]["point"] == "vocabulary"
    assert items[5]["lesson"] == "c-2" and items[5]["point"] == "vocabulary"


def test_points_are_tidied() -> None:
    points = {"gender of nouns": "Gender of nouns"}
    assert lesson_tests.clean_point("Vocabulary (rzeka)", points) == "vocabulary"
    assert lesson_tests.clean_point("Words", points) == "vocabulary"
    assert lesson_tests.clean_point("gender of nouns (student)", points) == "Gender of nouns"
    assert (
        lesson_tests.clean_point("Grammatical terminology (rzeczownik)", points)
        == "Grammatical terminology"
    )
    assert lesson_tests.clean_point("", points) == "vocabulary"


@pytest.mark.asyncio
async def test_written_by_claude_marked_and_logged(store: LanguageStore, monkeypatch) -> None:
    add_book(store)
    models(
        monkeypatch,
        CLAUDE_TEST,
        {"marks": [{"n": 1, "correct": False, "note": "Bread is neuter.", "type": "gender"}]},
    )
    test = await lesson_tests.make_test(store, "de", "so_far")
    assert test["source"] == "claude" and len(test["exercises"]) == 6
    assert [x["id"] for x in test["lessons"]] == ["c-1", "c-2"]
    answers = [
        {"index": 0, "answer": "esse"},
        {"index": 1, "answer": "einen"},
        {"index": 2, "answer": "Ich esse der Brot"},  # marked wrong by the instructor
        {"index": 3, "answer": "bin"},
        {"index": 4, "answer": "danke, gut"},  # same words: right without asking anyone
    ]
    result = await lesson_tests.check_test(store, test["id"], answers)
    assert [r["correct"] for r in result["results"]] == [True, True, False, False, True, False]
    assert result["results"][2]["note"] == "Bread is neuter."
    assert result["score"] == 0.5 and not result["passed"]
    accusative = next(p for p in result["points"] if p["point"] == "Accusative")
    assert (accusative["right"], accusative["total"]) == (2, 3)
    # First attempt: the wrong answers go to the mistake log (not the unanswered one).
    logged = store.mistakes("de", 10)
    assert {m["type"] for m in logged} == {"gender", "other"}
    assert any(m["wrong"] == "Ich esse der Brot" for m in logged)
    # A retry is scored but not logged again; the best score stays.
    again = await lesson_tests.check_test(store, test["id"], [])
    assert again["best"] == 0.5 and len(store.mistakes("de", 10)) == len(logged)
    # Progress shows the tested grammar point.
    points = {p["point"]: p for p in analytics.progress(store, "de")["grammar"]["points"]}
    assert "test" in points["Accusative"]["seen_in"]


@pytest.mark.asyncio
async def test_only_claude_writes_tests(store: LanguageStore, monkeypatch) -> None:
    add_book(store)
    used = []

    async def pi_model(**_kwargs):
        used.append("pi")
        return json.dumps(CLAUDE_TEST)

    models(monkeypatch)  # the bridge is down
    monkeypatch.setattr("deepglottt.services.llm.complete", pi_model)
    queued = await lesson_tests.make_test(store, "de", "so_far")
    assert queued["queued"]["status"] == "waiting"  # written later, when the Mac is back
    with pytest.raises(ValueError, match="Open DeepGlottt on your Mac"):
        await lesson_tests.make_test(store, "de", "so_far", queue_if_offline=False)
    assert used == []  # the Pi's model is never asked
    assert lesson_tests.recent_tests(store, "de") == []
    # Claude's reply too thin to use: no test either.
    models(monkeypatch, {"exercises": CLAUDE_TEST["exercises"][:2]})
    with pytest.raises(ValueError, match="incomplete"):
        await lesson_tests.make_test(store, "de", "so_far")
    # Marking without the bridge: nobody marks; the learner is asked (never the Pi's model).
    models(monkeypatch)
    monkeypatch.setattr("deepglottt.services.llm.complete", pi_model)
    marks = await lesson_tests.mark_translations(
        "de",
        [{"index": 0, "prompt": "I am good.", "answer": "Ich bin gut.", "given": "Mir geht's gut"}],
    )
    assert marks == {} and used == []


@pytest.mark.asyncio
async def test_learner_marks_translations_when_the_mac_is_off(
    store: LanguageStore, monkeypatch
) -> None:
    add_book(store)
    models(monkeypatch, CLAUDE_TEST)
    test = await lesson_tests.make_test(store, "de", "so_far")
    models(monkeypatch)  # the Mac goes away before handing in
    answers = [
        {"index": 2, "answer": "Ich esse das Brot"},
        {"index": 4, "answer": "Danke, sehr gut"},
    ]
    first = await lesson_tests.check_test(store, test["id"], answers)
    # Index 2 matches the model answer exactly; index 4 needs the learner's verdict.
    assert first == {"needs_self": [{"index": 4, "answer": "Danke, gut."}]}
    assert lesson_tests.get_test(store, test["id"])["attempts"] == 0  # nothing saved yet
    done = await lesson_tests.check_test(
        store, test["id"], [*answers[:1], {**answers[1], "self": True}]
    )
    assert done["results"][2]["correct"] and done["results"][4]["correct"]
    assert done["results"][4]["self"] is True
    assert lesson_tests.get_test(store, test["id"])["attempts"] == 1


@pytest.mark.asyncio
async def test_plan_test_session_writes_once_and_ticks_off(
    store: LanguageStore, monkeypatch
) -> None:
    add_book(store, passed=2, ready=2)
    models(monkeypatch, CLAUDE_TEST)
    instructor.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target) "
            "VALUES ('t1', 'de', ?, 1, 1, 'test', 'Test', '', 20, 'c-1')",
            (datetime.now(UTC).date().isoformat(),),
        )
    first = await lesson_tests.make_test(store, "de", session_id="t1")
    assert [x["id"] for x in first["lessons"]] == ["c-1"]  # up to the session's lesson
    assert (await lesson_tests.make_test(store, "de", session_id="t1"))["id"] == first["id"]
    assert instructor.session_link("de", "test", "c-1", "t1") == "/languages/de?tab=course&test=t1"
    exercises = first["exercises"]
    await lesson_tests.check_test(
        store, first["id"], [{"index": i, "answer": x["answer"]} for i, x in enumerate(exercises)]
    )
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='t1'").fetchone()[0]


def test_plan_knows_the_lessons_and_schedules_tests(store: LanguageStore) -> None:
    add_book(store, passed=1, ready=3)
    lessons = instructor.open_lessons(store, "de")
    done = instructor.passed_lessons(store, "de")
    assert lessons[0]["grammar"] == ["Accusative"] and done[0]["id"] == "c-1"
    settings = {"weeks": 2, "minutes": 30, "focus": ""}
    _system, prompt = instructor.plan_prompt(store, "de", settings, 8, lessons, done)
    assert "c-2 = Food (grammar: Accusative; words: der Apfel, essen, das Brot)" in prompt
    assert "already passed" in prompt and "- test:" in prompt
    plan = instructor.rules_plan(store, "de", settings, 12, lessons, done)
    kinds = [d["kind"] for d in plan["days"]]
    assert "test" in kinds
    test_day = plan["days"][kinds.index("test")]
    # The test comes after two lessons and covers up to the latest one.
    assert kinds[: kinds.index("test")].count("lesson") == 2 and test_day["target"] == "c-3"
    # The drill right after a lesson works on that lesson's grammar.
    assert plan["days"][2] == {**plan["days"][2], "kind": "drill", "target": "Accusative"}


def test_clean_days_tests_only_cover_lessons_reached() -> None:
    lessons = [{"id": "c-2", "title": "Food"}]
    done = [{"id": "c-1", "title": "Greetings"}]
    data = {
        "days": [
            {"kind": "test", "title": "Too early", "target": "c-2"},
            {"kind": "lesson", "title": "Food", "target": "c-2"},
            {"kind": "test", "title": "Lessons 1-2", "target": "c-2"},
            {"kind": "test", "title": "Review", "target": "c-1"},
            {"kind": "test", "title": "Made up", "target": "c-9"},
        ]
    }
    days = instructor.clean_days(data, 4, lessons, "de", done)
    assert [(d["kind"], d["target"]) for d in days] == [
        ("lesson", "c-2"),
        ("test", "c-2"),
        ("test", "c-1"),
    ]


def test_routes(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    add_book(store)
    models(monkeypatch, CLAUDE_TEST, {"marks": []})
    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    listed = client.get("/api/languages/de/tests").json()
    assert listed["current"]["id"] == "c-2" and listed["so_far"] == 2 and listed["tests"] == []
    made = client.post("/api/languages/de/tests", json={"scope": "lesson"}).json()
    assert client.get(f"/api/languages/de/tests/{made['id']}").status_code == 200
    assert client.get(f"/api/languages/fr/tests/{made['id']}").status_code == 404
    checked = client.post(
        f"/api/languages/de/tests/{made['id']}/check",
        json={"answers": [{"index": 0, "answer": "esse"}]},
    ).json()
    assert checked["results"][0]["correct"]
    assert client.get("/api/languages/de/tests").json()["tests"][0]["attempts"] == 1
    assert client.post("/api/languages/de/tests", json={"scope": "nope"}).status_code == 422


@pytest.mark.asyncio
async def test_tests_asked_for_while_the_mac_is_away_are_written_when_it_is_back(
    store: LanguageStore, monkeypatch
) -> None:
    add_book(store)
    models(monkeypatch)  # the bridge is down
    first = (await lesson_tests.make_test(store, "de", "so_far"))["queued"]
    again = (await lesson_tests.make_test(store, "de", "so_far"))["queued"]
    plan = (await lesson_tests.make_test(store, "de", session_id="t9"))["queued"]
    assert again["id"] == first["id"]  # the same request is queued once
    assert [job["id"] for job in lesson_tests.waiting_tests(store, "de")] == [
        first["id"],
        plan["id"],
    ]

    # Still down: nothing is written and the jobs keep waiting.
    assert await lesson_tests.write_waiting_tests(store) == 0
    assert len(lesson_tests.waiting_tests(store)) == 2

    models(monkeypatch, CLAUDE_TEST)  # the Mac is back
    assert await lesson_tests.write_waiting_tests(store) == 2
    assert lesson_tests.waiting_tests(store) == []
    written = lesson_tests.recent_tests(store, "de")
    assert len(written) == 2
    assert {t["session_id"] for t in written} == {None, "t9"}
    # Opening the plan session now finds its test instead of writing another.
    reopened = await lesson_tests.make_test(store, "de", session_id="t9")
    assert reopened["id"] in {t["id"] for t in written}


@pytest.mark.asyncio
async def test_a_queued_test_that_cannot_be_written_is_marked_failed(
    store: LanguageStore, monkeypatch
) -> None:
    add_book(store)
    models(monkeypatch)
    job = (await lesson_tests.make_test(store, "de", "so_far"))["queued"]
    models(monkeypatch, {"exercises": CLAUDE_TEST["exercises"][:2]})  # too thin to use
    assert await lesson_tests.write_waiting_tests(store) == 0
    assert lesson_tests.waiting_tests(store) == []
    with store.connect() as conn:
        row = conn.execute(
            "SELECT status, error FROM queued_tests WHERE id=?", (job["id"],)
        ).fetchone()
    assert row["status"] == "failed" and "incomplete" in row["error"]
