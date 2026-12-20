from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import gzip
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from deepglottt.language_learning import instructor
from deepglottt.language_learning import weekly_review as wr
from deepglottt.language_learning.store import LanguageStore, iso

TZ = ZoneInfo("America/New_York")
WEEK = date(2026, 12, 7)  # a Monday


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    with gzip.open(seeds / "de.jsonl.gz", "wt", encoding="utf-8") as handle:
        for rank, word in enumerate(["Haus", "Hund", "Katze", "Baum"], 1):
            row = {"rank": rank, "word": word, "pos": "noun", "glosses": [{"text": word}]}
            handle.write(json.dumps(row) + "\n")
    s = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
    s.ensure_seeded("de")
    return s


def at(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=TZ)


def review(store: LanguageStore, word: str, rating: int, when: datetime, new: bool = False) -> None:
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO reviews(lexeme_id, lang, rating, reviewed_at, duration_ms, was_new) "
            "VALUES (?,?,?,?,?,?)",
            (f"de:{word}", "de", rating, iso(when), 600_000 if new else 30_000, int(new)),
        )


def fill_week(store: LanguageStore) -> None:
    for word in ("Haus", "Hund", "Katze"):
        review(store, word, 3, at(1), new=True)  # last week: first showing
    review(store, "Haus", 3, at(8))  # memory test, passed
    review(store, "Hund", 1, at(8))  # memory test, slipped
    review(store, "Hund", 3, at(8, 10))  # same-day repeat: not a test
    review(store, "Baum", 3, at(9), new=True)
    review(store, "Katze", 1, at(15))  # next week: not counted
    with store.connect() as conn:
        for wrong, right, when in (
            ("der Haus", "das Haus", at(8)),
            ("die Hund", "der Hund", at(10)),
        ):
            pid = conn.execute(
                "INSERT INTO practice(lang, kind, input, result, correct, created_at) "
                "VALUES ('de','sentence','x','{}',0,?)",
                (iso(when),),
            ).lastrowid
            conn.execute(
                "INSERT INTO mistakes(practice_id, lang, type, wrong, right, why, interference, "
                "created_at) VALUES (?,'de','gender',?,?,'','Dutch',?)",
                (pid, wrong, right, iso(when)),
            )
    instructor.ensure_schema(store)
    with store.connect() as conn:
        for i, (day, done) in enumerate((("2026-12-08", True), ("2026-12-10", False))):
            conn.execute(
                "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, "
                "minutes, done_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"s{i}", "de", day, 1, 1, "lesson", "L", "", 20, iso(at(8)) if done else None),
            )


def test_facts_for_one_week(store: LanguageStore) -> None:
    fill_week(store)
    data = wr.facts(store, WEEK, TZ)
    [de] = data["languages"]
    assert (de["reviews"], de["new_words"], de["days"]) == (4, 1, 2)
    assert de["minutes"] == 3  # 60 s cap per card: 3 × 30 s + 60 s
    assert (de["retention"], de["memory_tests"]) == (0.5, 2)
    assert de["slipped"] == [{"word": "Hund", "times": 1}]
    assert de["mistakes"] == [{"type": "gender", "count": 2, "from": "Dutch",
                               "example": {"wrong": "die Hund", "right": "der Hund"}}]  # fmt: skip
    assert de["sessions"]["planned"] == 2 and de["sessions"]["done"] == 1
    note = wr.facts_note(data)
    assert note.startswith(
        "German: 3 min over 2 day(s), 4 reviews, 1 new words, memory 50% of 2 tests"
    )
    assert "Slipped: Hund." in note and "Most mistakes: gender (2)." in note


def test_plan_changes_from_the_following_week(store: LanguageStore) -> None:
    from deepglottt.language_learning import study_plan

    study_plan.ensure_schema(store)
    changes = [
        {
            "type": "new_words",
            "lang": "de",
            "from": 10,
            "to": 7,
            "retention": 0.71,
            "at": "2026-12-14",
        },
        {"type": "on_track", "at": "2026-12-07"},  # the rebalance before this week
    ]
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO study_plan(id, settings, languages, warnings, changes, rebalanced_at, "
            "created_at, source) VALUES (1, '{}', '[]', '[]', ?, '2026-12-14', '2026-12-01', 'rules')",
            (json.dumps(changes),),
        )
    got = wr.facts(store, WEEK, TZ)["plan_changes"]
    assert [c["type"] for c in got] == ["new_words"]
    assert wr.change_text(got[0]) == "German: new words a day 10 → 7 (memory at 71%)."


def test_review_written_by_claude_once_per_week(store: LanguageStore, monkeypatch) -> None:
    fill_week(store)
    calls: list[str] = []

    async def claude(system: str, prompt: str, model: str = "haiku") -> str:
        calls.append(prompt)
        return "## Your week\nYou reviewed four times. Hund slipped."

    monkeypatch.setattr("deepglottt.language_learning.tutor.claude_complete", claude)
    first = asyncio.run(wr.weekly_review(store, "America/New_York", WEEK))
    assert (first["source"], first["note"]) == ("claude", "You reviewed four times. Hund slipped.")
    assert '"slipped": [{"word": "Hund"' in calls[0]
    assert first["previous"] == "2026-11-30" and first["next"] is not None
    again = asyncio.run(wr.weekly_review(store, "America/New_York", WEEK + timedelta(days=3)))
    assert again["week"] == "2026-12-07" and again["note"] == first["note"] and len(calls) == 1


def test_without_claude_the_facts_speak(store: LanguageStore, monkeypatch) -> None:
    fill_week(store)

    async def offline(system: str, prompt: str, model: str = "haiku") -> None:
        return None

    monkeypatch.setattr("deepglottt.language_learning.tutor.claude_complete", offline)
    result = asyncio.run(wr.weekly_review(store, "America/New_York", WEEK))
    assert result["source"] == "facts" and result["note"].startswith("German:")
    empty = asyncio.run(wr.weekly_review(store, "America/New_York", date(2026, 10, 5)))
    assert (empty["languages"], empty["note"]) == ([], None)


def test_default_week_is_the_last_finished_one() -> None:
    assert wr.default_week(date(2026, 12, 16)) == date(2026, 12, 7)  # Wednesday
    assert wr.default_week(date(2026, 12, 13)) == date(2026, 12, 7)  # Sunday: this week
    assert wr.default_week(date(2026, 12, 14)) == date(2026, 12, 7)  # Monday


def test_route(store: LanguageStore, monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from deepglottt.api.routers import languages as router_module

    async def offline(system: str, prompt: str, model: str = "haiku") -> None:
        return None

    monkeypatch.setattr("deepglottt.language_learning.tutor.claude_complete", offline)
    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)
    fill_week(store)
    body = client.get("/api/languages/weekly-review", params={"week": "2026-12-09"}).json()
    assert body["week"] == "2026-12-07" and body["source"] == "facts"
    assert client.get("/api/languages/weekly-review", params={"week": "nope"}).status_code == 422


def test_input_read_heard_and_said(store: LanguageStore) -> None:
    from deepglottt.language_learning import graded_reading, listening

    graded_reading.ensure_schema(store)
    listening.ensure_schema(store)
    with store.connect() as conn:
        for rid, when in (("r1", at(8)), ("r2", at(9)), ("r3", at(15))):
            conn.execute(
                "INSERT INTO readings(id, lang, topic, level, data, source, created_at) VALUES (?,?,?,?,?,?,?)",
                (rid, "de", "daily", "B1", json.dumps({"text": "Das Haus ist groß. Der Hund spielt."}), "claude", iso(when)),
            )  # fmt: skip
        conn.execute(
            "INSERT INTO listening(id, lang, level, data, source, results, created_at) VALUES (?,?,?,?,?,?,?)",
            ("l1", "de", "B1", "{}", "claude", json.dumps({"0": 1.0, "1": 0.5, "2": 0.0}), iso(at(10))),
        )  # fmt: skip
        conn.execute(
            "INSERT INTO practice(lang, kind, input, result, correct, created_at) VALUES (?,?,?,?,?,?)",
            ("de", "conversation_free", "Hallo", "{}", 0, iso(at(11))),
        )
    facts = wr.facts(store, WEEK, TZ)
    [de] = facts["languages"]
    assert de["input"] == {"texts": 2, "words": 14, "listening": 3, "talk_turns": 1}
    assert (
        "Input: 2 text(s) read (~14 words), 3 listening sentence(s), 1 conversation turn(s)."
        in wr.facts_note(facts)
    )
