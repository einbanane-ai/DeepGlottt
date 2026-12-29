from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import instructor, tutor
from deepglottt.language_learning.store import LanguageStore
from deepglottt.services.calendar.store import CalendarStore

WORD = {
    "rank": 1,
    "word": "Haus",
    "pos": "noun",
    "parts_of_speech": ["noun"],
    "glosses": [{"text": "house", "tags": [], "pos": "noun"}],
}


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            handle.write(
                json.dumps({**WORD, "word": "Haus" if code == "de" else f"{code}word"}) + "\n"
            )
    store = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
    store.ensure_seeded("de")
    calendar = CalendarStore(tmp_path / "calendar.sqlite")
    monkeypatch.setattr("deepglottt.services.calendar.store.get_calendar_store", lambda: calendar)
    store.calendar = calendar  # type: ignore[attr-defined]
    return store


@pytest.fixture
def no_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing(*_args, **_kwargs):
        return None

    async def broken(*_args, **_kwargs):
        raise RuntimeError("no model")

    monkeypatch.setattr(instructor, "claude_complete", nothing)
    monkeypatch.setattr("deepglottt.services.llm.complete", broken)


def test_study_days_follow_the_chosen_weekdays() -> None:
    monday = date(2026, 11, 23)
    days = instructor.study_days(monday, 2, [0, 2, 4])
    assert [d.weekday() for _w, d in days] == [0, 2, 4, 0, 2, 4]
    assert [w for w, _d in days] == [1, 1, 1, 2, 2, 2]


def test_clean_days_drops_invented_or_repeated_lessons() -> None:
    lessons = [{"id": "c-1", "title": "Greetings"}]
    data = {
        "days": [
            {"kind": "lesson", "title": "Greetings", "target": "c-1"},
            {"kind": "lesson", "title": "Again", "target": "c-1"},
            {"kind": "lesson", "title": "Made up", "target": "nope"},
            {"kind": "talk", "title": "Chat", "target": "not-a-topic"},
            {"kind": "drill", "title": "Cases", "target": "the dative case"},
            {"kind": "dance", "title": "?", "target": "x"},
        ]
    }
    days = instructor.clean_days(data, 4, lessons, "de")
    assert [d["kind"] for d in days] == ["lesson", "talk", "drill"]
    assert days[1]["target"] == "free"


def test_fit_lessons_holds_the_pace_in_book_order() -> None:
    lessons = [{"id": f"c-{i}", "title": f"L{i}", "grammar": [f"g{i}"]} for i in (1, 2, 3)]
    talk = {"kind": "talk", "title": "Talk", "detail": "", "target": "food"}
    days = [dict(talk) for _ in range(6)]
    fitted = instructor.fit_lessons(days, lessons, [], 2, "de")
    assert [d["target"] for d in fitted if d["kind"] == "lesson"] == ["c-1", "c-2"]
    # Too many lessons: the extra ones become drills; a test before any lesson becomes a drill too.
    days = [{"kind": "test", "title": "", "detail": "", "target": "x"}] + [
        {"kind": "lesson", "title": "", "detail": "", "target": ""} for _ in range(3)
    ]
    fitted = instructor.fit_lessons(days, lessons, [], 1, "de")
    assert [d["kind"] for d in fitted] == ["drill", "lesson", "drill", "drill"]
    assert fitted[1]["target"] == "c-1" and fitted[2]["target"] == "g1"


def test_maintain_plan_only_talks_and_reads() -> None:
    days = instructor.maintain_plan("fr", 5)
    assert [d["kind"] for d in days] == ["talk", "reading", "talk", "reading", "talk"]


@pytest.mark.asyncio
async def test_drill_is_written_scored_and_ticks_its_session(store, monkeypatch) -> None:
    async def claude(_system, prompt):
        assert "Grammar point: the dative case" in prompt
        return json.dumps(
            {
                "exercises": [
                    {
                        "type": "choice",
                        "prompt": "Ich helfe ___ Mann.",
                        "choices": ["der", "dem"],
                        "answer": "dem",
                    },
                    {"type": "fill", "prompt": "mit ___ Frau", "answer": "der"},
                    {"type": "translate", "prompt": "with the child", "answer": "mit dem Kind"},
                ]
            }
        )

    monkeypatch.setattr(instructor, "claude_complete", claude)
    instructor.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target) "
            "VALUES ('s1', 'de', ?, 1, 1, 'drill', 'Dative', '', 20, 'the dative case')",
            (datetime.now(UTC).date().isoformat(),),
        )
    drill = await instructor.make_drill(store, "de", session_id="s1")
    assert drill["topic"] == "the dative case" and len(drill["exercises"]) == 3
    # Opening the same session again returns the same drill.
    assert (await instructor.make_drill(store, "de", session_id="s1"))["id"] == drill["id"]

    failed = instructor.check_drill(store, drill["id"], [{"index": 0, "answer": "der"}])
    assert failed["passed"] is False
    passed = instructor.check_drill(
        store,
        drill["id"],
        [{"index": 0, "answer": "dem"}, {"index": 1, "answer": "Der"}, {"index": 2, "self": True}],
    )
    assert passed["passed"] is True and passed["best"] == 1.0
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='s1'").fetchone()[0]


def test_a_small_review_pile_ticks_off_when_it_is_cleared(store) -> None:
    from deepglottt.language_learning import service

    instructor.ensure_schema(store)
    today = datetime.now(UTC).date()
    with store.connect() as conn:
        conn.executemany(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes) "
            "VALUES (?, 'de', ?, 0, 1, 'review', 'Review', '', 5)",
            [("old", (today - timedelta(days=1)).isoformat()), ("now", today.isoformat())],
        )

    def done() -> dict:
        instructor.refresh_done(store, "de", "UTC")
        with store.connect() as conn:
            return {
                r["id"]: bool(r["done_at"]) for r in conn.execute("SELECT * FROM plan_sessions")
            }

    # A word is still waiting, so nothing is done yet.
    assert done() == {"old": False, "now": False}
    word = service.queue(store, "de", "UTC")["cards"][0]
    service.review(store, "de", word["id"], 4)
    # One review was all there was today; yesterday's missed session stays open.
    assert done() == {"old": False, "now": True}


def test_persona_conversation_stays_in_character(store) -> None:
    system, prompt = tutor.conversation_prompt(store, "de", "de-baker", [])
    assert "You play Jonas, a baker in Hamburg" in system
    assert "Scene: You are buying bread" in prompt
    system, prompt = tutor.conversation_prompt(store, "de", "food", [])
    assert "Topic: food" in prompt and "You play" not in system


@pytest.mark.asyncio
async def test_drill_without_any_model_fails_with_a_clear_message(store, no_ai) -> None:
    with pytest.raises(ValueError, match="could not be written"):
        await instructor.make_drill(store, "de", topic="the dative case")
