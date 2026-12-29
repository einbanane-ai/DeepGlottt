"""The textbook lessons are the core: talks and readings can be about one, plans hold enough."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from deepglottt.language_learning import graded_reading, instructor
from deepglottt.language_learning.lesson_tests import lesson_topic
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.tutor import conversation_prompt


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    store = LanguageStore(tmp_path / "languages.db")
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO courses(id, lang, title, path, status, created_at) "
            "VALUES ('b', 'de', 'Buch', '', 'ready', '2026-01-01')"
        )
        for i in range(1, 7):
            data = {
                "title": f"Lektion {i}",
                "summary": "",
                "grammar": [{"point": f"Punkt {i}", "explanation": ""}],
                "vocabulary": [{"word": f"Wort{i}", "meaning": "word"}],
            }
            conn.execute(
                "INSERT INTO lessons(id, course_id, position, title, page_start, page_end, text, "
                "status, data) VALUES (?, 'b', ?, ?, 1, 2, '', 'ready', ?)",
                (f"b-{i}", i, f"Lektion {i}", json.dumps(data)),
            )
    return store


def test_a_talk_and_a_reading_can_be_about_a_lesson(store) -> None:
    _system, talk = conversation_prompt(store, "de", "lesson:b-2", [])
    _system, text, _level = graded_reading.reading_prompt(store, "de", "lesson:b-2")
    for prompt in (talk, text):
        assert "Punkt 2" in prompt and "Wort2" in prompt and "Punkt 3" not in prompt


def test_a_lesson_that_is_gone_falls_back_to_an_ordinary_topic(store) -> None:
    assert lesson_topic(store, "de", "food") is None
    _system, talk = conversation_prompt(store, "de", "lesson:gone", [])
    _system, text, _level = graded_reading.reading_prompt(store, "de", "lesson:gone")
    assert "lesson:gone" not in talk + text


@pytest.mark.asyncio
async def test_a_plan_without_a_pace_still_holds_a_third_lessons(store, monkeypatch) -> None:
    async def claude(_system, _prompt):
        days = [{"day": i, "kind": "talk", "title": "Talk", "target": "food"} for i in range(1, 10)]
        return json.dumps({"overview": "", "weeks": [], "days": days})

    monkeypatch.setattr(instructor, "claude_complete", claude)
    settings = {"weeks": 1, "minutes": 30, "focus": "", "weekdays": [0, 1, 2]}
    plan, _source = await instructor.write_plan(store, "de", settings, 9)
    lessons = [d["target"] for d in plan["days"] if d["kind"] == "lesson"]
    assert lessons == ["b-1", "b-2", "b-3"]
    # A pace the learner set is kept as it is.
    plan, _source = await instructor.write_plan(store, "de", settings, 9, lessons_wanted=1)
    assert sum(d["kind"] == "lesson" for d in plan["days"]) == 1
