from __future__ import annotations

from datetime import date, timedelta
import json

import pytest

from deepglottt.language_learning import exams, instructor, study_plan, tutor
from tests.language_learning.test_study_plan import EVERY_DAY, add_course, no_ai, only, store  # noqa: F401

TODAY = date(2026, 12, 17)


def test_catalog_and_sections() -> None:
    assert [e["id"] for e in exams.exams_for("de")][:3] == ["goethe-a1", "goethe-a2", "goethe-b1"]
    assert {e["lang"] for e in exams.EXAMS.values()} == {"de", "fr", "ja", "pl", "nl"}
    exam, part = exams.section("goethe-b1:hoeren")
    assert (exam["level"], part["name"], part["skill"]) == ("B1", "Hören", exams.LISTENING)
    assert exams.section("goethe-b1:nope") is None and exams.section(None) is None
    # Grammar is its own Polish section from B1; JLPT N2 merges language knowledge and reading.
    assert "gramatyka" not in {s["key"] for s in exams.EXAMS["pl-cert-a2"]["sections"]}
    assert "gramatyka" in {s["key"] for s in exams.EXAMS["pl-cert-b1"]["sections"]}
    assert len(exams.EXAMS["jlpt-n2"]["sections"]) == 2


def test_goal_validation() -> None:
    good = {"id": "goethe-b1", "date": "2027-06-20"}
    assert exams.clean_goal(good, "de", TODAY) == good
    assert exams.clean_goal(good, "fr", TODAY) is None  # another language's exam
    assert exams.clean_goal({"id": "goethe-b1", "date": "2026-12-01"}, "de", TODAY) is None
    assert exams.clean_goal({"id": "nope", "date": "2027-06-20"}, "de", TODAY) is None
    assert exams.clean_goal("goethe-b1", "de", TODAY) is None


def test_textbook_target_works_back_from_the_exam() -> None:
    courses = [
        {
            "id": "a11",
            "title": "[Netzwerk neu] Netzwerk neu A1.1_ course",
            "total": 12,
            "passed": 12,
        },
        {"id": "a12", "title": "Netzwerk neu A1.2 Kursbuch", "total": 12, "passed": 0},
        {"id": "a21", "title": "Netzwerk neu A2.1 Kursbuch", "total": 12, "passed": 0},
        {"id": "b11", "title": "Netzwerk neu B1.1 Kursbuch", "total": 12, "passed": 0},
    ]
    goal = {"id": "goethe-a2", "date": "2027-06-20"}
    assert exams.textbook_target(courses, goal, TODAY) == {
        "course_id": "a21", "date": "2027-05-23", "from_exam": True}  # fmt: skip
    close = {"id": "goethe-a2", "date": "2027-01-10"}  # mock weeks already started
    assert exams.textbook_target(courses, close, TODAY)["date"] == "2027-01-10"
    assert (
        exams.textbook_target([{"id": "x", "title": "Hurra", "total": 3, "passed": 0}], goal, TODAY)
        is None
    )


def test_add_mocks_only_in_the_last_weeks_and_keeps_lessons() -> None:
    days = [TODAY + timedelta(days=i) for i in range(40)]
    goal = {"id": "goethe-b1", "date": (TODAY + timedelta(days=35)).isoformat()}
    items = [(i, {"kind": k, "title": k, "detail": "", "target": None})
             for i, k in [(0, "talk"), (5, "drill"), (20, "lesson"), (21, "talk"), (30, "reading"), (36, "talk")]]  # fmt: skip
    out = dict(exams.add_mocks(items, days, goal))
    assert out[0]["kind"] == "talk" and out[5]["kind"] == "drill"  # before the mock weeks
    assert out[20]["kind"] == "lesson"
    assert (out[21]["target"], out[30]["target"]) == ("goethe-b1:lesen", "goethe-b1:hoeren")
    assert out[36]["kind"] == "talk"  # after the exam


def test_examiner_persona_for_writing_and_speaking() -> None:
    role = tutor.persona("de", "exam:goethe-b1:sprechen")
    assert role and role["name"] == "Examiner" and "Sprechen" in role["role"]
    assert tutor.persona("de", "exam:goethe-b1:lesen") is None  # reading is a drill, not a talk
    assert tutor.persona("fr", "exam:goethe-b1:sprechen") is None
    assert tutor.persona("de", "de-baker")["name"] == "Jonas"


def test_mock_links_by_skill() -> None:
    link = instructor.session_link
    assert link("de", "mock", "goethe-b1:lesen", "s1") == "/languages/de?tab=plan&drill=s1"
    assert link("de", "mock", "goethe-b1:hoeren", "s1") == "/languages/de?tab=listen"
    assert (
        link("de", "mock", "goethe-b1:schreiben", "s1")
        == "/languages/de?tab=talk&topic=exam:goethe-b1:schreiben"
    )


@pytest.mark.asyncio
async def test_plan_with_an_exam(store, no_ai) -> None:  # noqa: F811
    only(store, "de")
    add_course(store, "de", "a2", 20)
    store.update_course("a2", title="Netzwerk neu A2.1")
    exam_day = date.today() + timedelta(days=20)  # inside the mock weeks already
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 60, "tz": "UTC",
         "languages": [{"code": "de", "priority": "focus",
                        "exam": {"id": "goethe-b1", "date": exam_day.isoformat()}}]},
    )  # fmt: skip
    [de] = view["plan"]["languages"]
    assert (
        de["exam"]["name"] == "Goethe-Zertifikat B1" and de["exam"]["date"] == exam_day.isoformat()
    )
    assert de["target"] == {"course_id": "a2", "date": exam_day.isoformat(), "from_exam": True}
    mocks = [s for s in view["sessions"] if s["kind"] == "mock"]
    assert mocks and de["mocks"] == len(mocks)
    assert [s["target"] for s in mocks[:4]] == [
        "goethe-b1:lesen", "goethe-b1:hoeren", "goethe-b1:schreiben", "goethe-b1:sprechen"]  # fmt: skip
    assert any(s["kind"] == "lesson" for s in view["sessions"])  # the book still moves on
    assert study_plan.exam_goal(store, "de") == {"id": "goethe-b1", "date": exam_day.isoformat()}


@pytest.mark.asyncio
async def test_mock_drill_is_written_in_the_exam_format(store, monkeypatch) -> None:  # noqa: F811
    instructor.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target) "
            "VALUES ('m1','de',?,1,1,'mock','Mock','',30,'goethe-b1:lesen')",
            (date.today().isoformat(),),
        )
    prompts: list[str] = []
    exercises = [{"type": "choice", "prompt": f"Text {i}. Was stimmt?", "choices": ["a", "b", "c"], "answer": "a"}
                 for i in range(6)]  # fmt: skip

    async def claude(system: str, prompt: str, model: str = "haiku") -> str:
        prompts.append(system + prompt)
        return json.dumps({"exercises": exercises})

    monkeypatch.setattr(instructor, "claude_complete", claude)
    drill = await instructor.make_drill(store, "de", session_id="m1")
    assert drill["topic"] == "Mock Goethe-Zertifikat B1: Lesen"
    assert (
        "mock section of the Goethe-Zertifikat B1" in prompts[0] and "Section: Lesen" in prompts[0]
    )
    instructor.check_drill(store, drill["id"], [{"index": i, "answer": "a"} for i in range(6)])
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='m1'").fetchone()[0]


@pytest.mark.asyncio
async def test_personas_include_the_examiner_for_the_exam(store, no_ai, monkeypatch) -> None:  # noqa: F811
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from deepglottt.api.routers import languages as router_module

    only(store, "fr")
    await study_plan.create_plan(
        store,
        {"weeks": 1, "weekdays": EVERY_DAY, "minutes": 45, "tz": "UTC",
         "languages": [{"code": "fr", "priority": "focus",
                        "exam": {"id": "delf-b1", "date": (date.today() + timedelta(days=90)).isoformat()}}]},
    )  # fmt: skip
    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    ids = [p["id"] for p in TestClient(app).get("/api/languages/fr/personas").json()["personas"]]
    assert ids[-2:] == ["exam:delf-b1:pe", "exam:delf-b1:po"] and "fr-waiter" in ids
