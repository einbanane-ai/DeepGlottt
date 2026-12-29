from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import instructor, service, study_plan
from deepglottt.language_learning.store import LanguageStore
from deepglottt.services.calendar.models import CreateCalendar, EventInput
from deepglottt.services.calendar.store import CalendarStore

WORD = {
    "rank": 1,
    "pos": "noun",
    "parts_of_speech": ["noun"],
    "glosses": [{"text": "house", "tags": [], "pos": "noun"}],
}
EVERY_DAY = list(range(7))


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja", "nl"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            for rank in range(1, 41):
                handle.write(json.dumps({**WORD, "rank": rank, "word": f"{code}{rank}"}) + "\n")
    store = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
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


def only(store: LanguageStore, *codes: str) -> None:
    """Make exactly these languages active."""
    for profile in store.profiles():
        store.update_profile(profile["lang"], {"active": profile["lang"] in codes})


def add_course(
    store: LanguageStore, code: str, course_id: str, count: int, passed: int = 0
) -> None:
    store.create_course(course_id, code, f"Book {course_id}", "/tmp/x.pdf")
    store.update_course(course_id, status="ready")
    store.add_lessons(
        course_id,
        [
            {"title": f"Lesson {i}", "page_start": i, "page_end": i, "text": "x"}
            for i in range(1, count + 1)
        ],
    )
    for i in range(1, count + 1):
        store.update_lesson(
            f"{course_id}-{i}",
            status="ready",
            data={"title": f"Lesson {i}", "grammar": [{"point": f"point {i}"}], "vocabulary": []},
            progress={"passed": i <= passed},
        )


def minutes_of(clock: str) -> int:
    hour, minute = (int(x) for x in clock.split(":"))
    return hour * 60 + minute


# ---------- pure parts ----------


def test_settings_give_every_active_language_an_entry(store) -> None:
    only(store, "de", "pl")
    settings = study_plan.clean_settings(
        store,
        {"weeks": 99, "weekdays": [9, 1, 1], "minutes": 2, "time": "25:70",
         "languages": [{"code": "pl", "priority": "focus", "pace": 12},
                       {"code": "ja", "priority": "focus"},
                       {"code": "de", "priority": "nonsense", "target": {"course_id": "nope", "date": "2099-01-01"}}]},
    )  # fmt: skip
    assert settings["weeks"] == study_plan.MAX_WEEKS
    assert settings["weekdays"] == [1]
    assert settings["minutes"] == study_plan.MIN_DAY_MINUTES
    assert settings["time"] == "23:59"
    by_code = {x["code"]: x for x in settings["languages"]}
    assert set(by_code) == {"de", "pl"}  # Japanese isn't active
    assert by_code["pl"] == {
        "code": "pl",
        "focus": "",
        "priority": "focus",
        "pace": 7.0,
        "target": None,
        "exam": None,
        "fast_track": False,
        "input": "balanced",
    }
    assert by_code["de"]["priority"] == "steady" and by_code["de"]["target"] is None
    with pytest.raises(ValueError, match="at least one language"):
        study_plan.clean_settings(
            store,
            {
                "languages": [
                    {"code": "de", "priority": "paused"},
                    {"code": "pl", "priority": "paused"},
                ]
            },
        )


def test_new_word_limits_fit_the_reviews_into_half_the_day() -> None:
    info = {
        "de": {"weight": 3, "daily_new": 15, "due": 40, "seconds": 10},
        "pl": {"weight": 2, "daily_new": 10, "due": 10, "seconds": 10},
        "fr": {"weight": 1, "daily_new": 15, "due": 20, "seconds": 10},
    }
    limits = study_plan.new_word_limits(info, 60)
    assert limits["fr"] == 0  # maintain: no new words
    total = sum(
        max(study_plan.MIN_REVIEW, study_plan.review_load(x["due"], limits[c], x["seconds"]))
        for c, x in info.items()
    )
    assert total <= 30
    # The focus language keeps more new words for its weight than the steady one.
    assert limits["de"] / 3 >= limits["pl"] / 2 - 1
    # Plenty of time: the learner's own settings stand.
    assert study_plan.new_word_limits(info, 180) == {"de": 15, "pl": 10, "fr": 0}


def test_activity_slots() -> None:
    assert study_plan.activity_slots(10) == (0, 0)
    assert study_plan.activity_slots(15) == (1, 15)
    assert study_plan.activity_slots(40) == (2, 20)
    assert study_plan.activity_slots(100) == (4, 25)


def test_share_counts_follow_priorities_and_textbook_pace() -> None:
    counts, short = study_plan.share_counts(14, {"de": 3, "pl": 2, "fr": 1, "ja": 0}, {})
    assert counts == {"de": 7, "pl": 5, "fr": 2} and short == {}
    # Polish needs 8 sessions for its pace: it takes them from the others.
    counts, short = study_plan.share_counts(14, {"de": 3, "pl": 2, "fr": 1}, {"pl": 8})
    assert counts["pl"] == 8 and sum(counts.values()) == 14 and short == {}
    counts, short = study_plan.share_counts(4, {"de": 2, "pl": 2}, {"de": 3, "pl": 3})
    assert sum(counts.values()) == 4 and sum(short.values()) == 2


def test_assign_days_spreads_languages_and_keeps_close_pairs_apart() -> None:
    weights = {"de": 2, "nl": 2, "pl": 2}
    counts = {"de": 3, "nl": 3, "pl": 6}  # feasible: Polish can sit beside each of them
    pairs = {frozenset({"de", "nl"})}
    schedule = study_plan.assign_days(2, 6, counts, pairs, weights)
    assert all(len(day) == 2 for day in schedule)
    assert {c: sum(day.count(c) for day in schedule) for c in counts} == counts
    assert all(len(set(day)) == 2 for day in schedule)  # once a day each
    assert not any({"de", "nl"} <= set(day) for day in schedule)
    # When it can't be done, the counts still hold.
    schedule = study_plan.assign_days(2, 3, {"de": 3, "nl": 3}, pairs, weights)
    assert sum(day.count("de") for day in schedule) == 3


def test_separate_grammar_moves_the_lower_priority_language() -> None:
    lesson = {"kind": "lesson", "title": "L", "detail": "", "target": "c-1"}
    talk = {"kind": "talk", "title": "T", "detail": "", "target": "food"}
    plan = {"de": [(0, dict(lesson)), (1, dict(talk))], "nl": [(0, dict(lesson)), (2, dict(talk))]}
    swaps = study_plan.separate_grammar(plan, {frozenset({"de", "nl"})}, {"de": 3, "nl": 2})
    assert swaps == 1
    assert plan["de"][0][1]["kind"] == "lesson"  # the focus language keeps its lesson
    assert [a["kind"] for _d, a in plan["nl"]] == ["talk", "lesson"]
    assert [d for d, _a in plan["nl"]] == [0, 2]  # the days stay, the activities swap


def test_day_order_reviews_first_and_close_pairs_not_back_to_back() -> None:
    entries = [
        {"lang": "nl", "kind": "drill"},
        {"lang": "de", "kind": "talk"},
        {"lang": "pl", "kind": "reading"},
        {"lang": "de", "kind": "review"},
        {"lang": "nl", "kind": "review"},
    ]
    ordered = study_plan.day_order(entries, {"de": 3, "nl": 3, "pl": 2}, {frozenset({"de", "nl"})})
    assert [e["kind"] for e in ordered][:2] == ["review", "review"]
    activities = [e["lang"] for e in ordered[2:]]
    assert activities == ["de", "pl", "nl"]


# ---------- the whole plan ----------


@pytest.mark.asyncio
async def test_one_plan_for_all_languages(store, no_ai) -> None:
    only(store, "de", "nl", "fr", "pl")
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 60, "time": "18:00", "tz": "UTC",
         "languages": [{"code": "de", "priority": "focus"}, {"code": "nl", "priority": "steady"},
                       {"code": "fr", "priority": "maintain"}, {"code": "pl", "priority": "paused"}]},
    )  # fmt: skip
    plan, sessions = view["plan"], view["sessions"]
    assert plan["source"] == "rules"
    langs = {x["code"]: x for x in plan["languages"]}
    assert langs["de"]["share"] > langs["nl"]["share"] > langs["fr"]["share"] > 0
    assert langs["pl"]["sessions"] == 0 and not any(s["lang"] == "pl" for s in sessions)
    assert {s["kind"] for s in sessions if s["lang"] == "fr"} <= {"review", "talk", "reading"}

    by_day: dict[str, list[dict]] = {}
    for s in sessions:
        by_day.setdefault(s["day"], []).append(s)
    assert len(by_day) == 14
    for day_sessions in by_day.values():
        # One review per studied language, first; then back to back, inside the hour.
        assert [s["kind"] for s in day_sessions[:3]] == ["review"] * 3
        clock = minutes_of("18:00")
        for s in day_sessions:
            assert minutes_of(s["start"]) == clock
            clock += s["minutes"]
        assert clock - minutes_of("18:00") <= 60
        grammar = {s["lang"] for s in day_sessions if s["kind"] in ("lesson", "drill")}
        assert not {"de", "nl"} <= grammar

    calendars = store.calendar.calendars()["calendars"]
    assert [c.name for c in calendars if c.name.endswith("study plan")] == [
        study_plan.CALENDAR_NAME
    ]
    _all, events = store.calendar.export()
    assert len(events) == len(sessions)
    assert {e.color for e in events if e.title.startswith("German")} == {
        instructor.CALENDAR_COLOR["de"]
    }

    # The plan's new-word limits reach the review queue.
    assert study_plan.new_word_limit(store, "fr") == 0
    assert study_plan.new_word_limit(store, "pl") == 0
    assert study_plan.new_word_limit(store, "ja") is None
    now = datetime.now(UTC)
    summary = service.language_summary(store, "fr", now, service.zone("UTC"))
    assert summary["counts"]["new_available"] == 0 and summary["plan_new_limit"] == 0

    # One language's view holds only its sessions.
    nl_view = study_plan.plan_view(store, "UTC", "nl")
    assert nl_view["plan"] and {s["lang"] for s in nl_view["sessions"]} == {"nl"}
    today = study_plan.today_sessions(store, "UTC")
    assert [s["start"] for s in today] == sorted(s["start"] for s in today) and len(today) >= 3


@pytest.mark.asyncio
async def test_textbook_pace_and_target_date(store, no_ai) -> None:
    only(store, "de", "pl")
    add_course(store, "de", "a11", 6)
    add_course(store, "de", "a12", 6)
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 60, "tz": "UTC",
         "languages": [{"code": "de", "priority": "steady", "pace": 2}, {"code": "pl", "priority": "steady"}]},
    )  # fmt: skip
    lessons = [s for s in view["sessions"] if s["kind"] == "lesson"]
    assert [s["target"] for s in lessons] == ["a11-1", "a11-2", "a11-3", "a11-4"]
    tests = [s for s in view["sessions"] if s["kind"] == "test"]
    for test in tests:  # each test comes after the lesson it covers
        covered = next(s for s in lessons if s["target"] == test["target"])
        assert (covered["day"], covered["start"]) < (test["day"], test["start"])
    track = view["courses"]["de"]
    assert (
        track[0]["finish"] and track[0]["finish"] > lessons[-1]["day"]
    )  # 2 more lessons after the plan
    assert track[1]["finish"] > track[0]["finish"]

    # Finish the first book by a date: the pace follows from what's left.
    target = (datetime.now(UTC).date() + timedelta(weeks=3)).isoformat()
    view = await study_plan.create_plan(
        store,
        {"weeks": 1, "weekdays": EVERY_DAY, "minutes": 90, "tz": "UTC",
         "languages": [{"code": "de", "priority": "focus", "target": {"course_id": "a11", "date": target}}]},
    )  # fmt: skip
    de = next(x for x in view["plan"]["languages"] if x["code"] == "de")
    assert de["pace"] == 2.0 and de["lessons"] == 2


@pytest.mark.asyncio
async def test_too_little_time_is_reported(store, no_ai) -> None:
    only(store, "de", "nl", "fr", "pl", "ja")
    view = await study_plan.create_plan(
        store, {"weeks": 1, "weekdays": [0], "minutes": 20, "tz": "UTC"}
    )
    assert view["plan"]["warnings"] == [{"type": "reviews_fill_day", "minutes": 25}]


@pytest.mark.asyncio
async def test_replanning_after_studying_today_starts_tomorrow(store, no_ai) -> None:
    only(store, "de")
    today = datetime.now(UTC).date()
    view = await study_plan.create_plan(
        store, {"weeks": 1, "weekdays": EVERY_DAY, "minutes": 30, "tz": "UTC"}
    )
    review = next(
        s for s in view["sessions"] if s["day"] == today.isoformat() and s["kind"] == "review"
    )
    view_before = view["sessions"]
    instructor.set_done(store, review["id"], True)
    view = await study_plan.create_plan(
        store, {"weeks": 1, "weekdays": EVERY_DAY, "minutes": 30, "tz": "UTC"}
    )
    first_ids = {s["id"] for s in view_before}
    todays = [s for s in view["sessions"] if s["day"] == today.isoformat()]
    # Today keeps the old plan (the review done, the rest still to do); nothing is added twice.
    assert review["id"] in {s["id"] for s in todays} and {s["id"] for s in todays} <= first_ids
    new_days = [s["day"] for s in view["sessions"] if s["id"] not in first_ids]
    assert min(new_days) == (today + timedelta(days=1)).isoformat()

    study_plan.clear_plan(store, "UTC")
    view = study_plan.plan_view(store, "UTC")
    assert view["plan"] is None and [s["id"] for s in view["sessions"]] == [review["id"]]
    _calendars, events = store.calendar.export()
    assert [e.title for e in events] == ["✓ German · Review"]  # done sessions stay as history


def test_old_per_language_plans_are_merged(store) -> None:
    instructor.ensure_schema(store)
    cal = store.calendar
    today = datetime.now(UTC).date().isoformat()
    with store.connect() as conn:
        for code, clock in (("de", "19:00"), ("pl", "19:00")):
            settings = {
                "weeks": 2,
                "weekdays": [0, 2],
                "minutes": 30,
                "time": clock,
                "focus": f"{code} focus",
                "tz": "UTC",
            }
            conn.execute(
                "INSERT INTO plans(lang, created_at, settings, overview, weeks, source) VALUES (?,?,?,?,?,?)",
                (code, today, json.dumps(settings), f"{code} plan", "[]", "claude"),
            )
    for code, name in (("de", "German"), ("pl", "Polish")):
        calendar_id = cal.create_calendar(
            CreateCalendar(name=f"{name} study plan", color="#d4a72c")
        )["calendar"].id
        for position, (kind, minutes) in enumerate((("review", 10), ("talk", 20))):
            event = cal.create(EventInput(calendar_id=calendar_id, title=f"{name} · {kind}",
                                          start=f"{today}T19:00:00Z", end=f"{today}T19:10:00Z"))["event"]  # fmt: skip
            with store.connect() as conn:
                conn.execute(
                    "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, "
                    "target, event_id) VALUES (?,?,?,?,1,?,?,'',?,NULL,?)",
                    (f"{code}{position}", code, today, position, kind, kind, minutes, event.id),
                )
    view = study_plan.plan_view(store, "UTC")
    plan = view["plan"]
    assert [x["focus"] for x in plan["settings"]["languages"]] == ["de focus", "pl focus"]
    assert plan["source"] == "merged" and plan["changes"][0]["type"] == "merged"
    assert plan["settings"]["minutes"] == 60 and plan["settings"]["weekdays"] == [0, 2]
    assert [(s["lang"], s["kind"], s["start"]) for s in view["sessions"]] == [
        ("de", "review", "19:00"), ("pl", "review", "19:10"), ("de", "talk", "19:20"), ("pl", "talk", "19:40"),
    ]  # fmt: skip
    calendars = {c.id: c.name for c in cal.calendars()["calendars"]}
    assert (
        "German study plan" not in calendars.values()
        and "Polish study plan" not in calendars.values()
    )
    _all, events = cal.export()
    assert {calendars[e.calendar_id] for e in events} == {study_plan.CALENDAR_NAME}
    talk = next(e for e in events if e.title.startswith("Polish") and "talk" in e.title)
    assert talk.start == f"{today}T19:40:00Z"
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0] == 0
    # Reading it again doesn't merge twice.
    assert study_plan.plan_view(store, "UTC")["plan"]["changes"] == plan["changes"]


@pytest.mark.asyncio
async def test_weekly_rebalance_moves_missed_lessons_and_eases_new_words(store, no_ai) -> None:
    only(store, "de")
    add_course(store, "de", "a11", 4)
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 45, "tz": "UTC",
         "languages": [{"code": "de", "priority": "steady", "pace": 1}]},
    )  # fmt: skip
    today = datetime.now(UTC).date()
    week_ago = (today - timedelta(days=7)).isoformat()
    # The plan started a week ago; the first lesson was missed back then.
    with store.connect() as conn:
        conn.execute("UPDATE study_plan SET rebalanced_at=?", (week_ago,))
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target, start_time) "
            "VALUES ('missed', 'de', ?, 1, 1, 'lesson', 'Lesson 1', '', 20, 'a11-1', '19:00')",
            ((today - timedelta(days=3)).isoformat(),),
        )
        # 30 memory tests in the past week, 60% remembered.
        start = datetime.now(UTC) - timedelta(days=6)
        rows = []
        for i in range(30):
            word = f"de:de{i + 1}"
            rows.append((word, 3, (start - timedelta(days=10)).isoformat(), 1))
            rows.append((word, 3 if i % 5 < 3 else 1, (start + timedelta(hours=i)).isoformat(), 0))
        conn.executemany(
            "INSERT INTO reviews(lexeme_id, lang, rating, reviewed_at, duration_ms, was_new) VALUES (?, 'de', ?, ?, 8000, ?)",
            rows,
        )
    limit = study_plan.new_word_limit(store, "de")
    assert limit and limit > 0
    changes = study_plan.rebalance(store, "UTC")
    kinds = {c["type"]: c for c in changes}
    assert kinds["moved"]["count"] == 1
    assert kinds["new_words"]["from"] == limit and kinds["new_words"]["to"] == int(limit * 0.7)
    assert study_plan.new_word_limit(store, "de") == int(limit * 0.7)
    view = study_plan.plan_view(store, "UTC")
    assert not any(s["id"] == "missed" for s in view["sessions"])
    lessons = [s for s in view["sessions"] if s["kind"] == "lesson" and s["target"] == "a11-1"]
    assert len(lessons) >= 1 and all(s["day"] >= today.isoformat() for s in lessons)
    assert view["plan"]["changes"][0]["at"] == today.isoformat()
    # Not again until a week has passed.
    assert study_plan.rebalance(store, "UTC") == []


def test_setup_info_lists_active_languages_with_books(store) -> None:
    only(store, "de", "ja")
    add_course(store, "de", "a11", 3, passed=1)
    info = study_plan.setup_info(store, "UTC")
    assert [x["code"] for x in info["languages"]] == ["de", "ja"]
    de = info["languages"][0]
    assert de["courses"][0]["total"] == 3 and de["courses"][0]["passed"] == 1
    assert de["review_minutes"] >= study_plan.MIN_REVIEW


def test_mixups_make_a_close_pair(store) -> None:
    only(store, "pl", "ja")
    with store.connect() as conn:
        for _ in range(3):
            cur = conn.execute(
                "INSERT INTO practice(lang, kind, input, result, correct, created_at) VALUES ('pl','sentence','x','{}',0,?)",
                (datetime.now(UTC).isoformat(),),
            )
            conn.execute(
                "INSERT INTO mistakes(practice_id, lang, type, wrong, right, why, interference, created_at) "
                "VALUES (?, 'pl', 'word_choice', 'a', 'b', 'c', 'Japanese', ?)",
                (cur.lastrowid, datetime.now(UTC).isoformat()),
            )
    assert study_plan.close_pairs(store, ["pl", "ja"]) == {frozenset({"pl", "ja"})}
    assert study_plan.close_pairs(store, ["de", "nl", "fr"]) == {frozenset({"de", "nl"})}


def test_projections_carry_the_plan_pace_past_its_end(store) -> None:
    add_course(store, "de", "a11", 4, passed=1)
    days = ["2026-12-01", "2026-12-08"]
    courses = study_plan.projections(store, "de", days, 2, date(2026, 11, 30))
    # 3 lessons left, 2 planned (1 a week): the third lands a week after the last planned one.
    assert courses[0]["finish"] == "2026-12-15"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a trip to japan to meet family", {"ja"}),
        ("moving to Poland, and a Dutch exam", {"pl", "nl"}),
        ("polish my speaking", {"de", "fr", "pl", "ja", "nl"}),
        ("more speaking", {"de", "fr", "pl", "ja", "nl"}),
        ("", set()),
    ],
)
def test_a_shared_focus_goes_to_the_languages_it_names(text, expected) -> None:
    old = {"focus": text, "languages": [{"code": c} for c in ("de", "fr", "pl", "ja", "nl")]}
    new = study_plan.split_focus(old)
    assert "focus" not in new
    assert {x["code"] for x in new["languages"] if x["focus"]} == expected


@pytest.mark.asyncio
async def test_each_language_is_planned_with_its_own_focus(store, no_ai, monkeypatch) -> None:
    only(store, "ja", "pl")
    prompts: dict[str, str] = {}

    async def claude(system, prompt):
        prompts["ja" if "Japanese instructor" in system else "pl"] = prompt

    monkeypatch.setattr(instructor, "claude_complete", claude)
    view = await study_plan.create_plan(
        store,
        {"weeks": 1, "minutes": 120, "weekdays": [0, 1, 2, 3, 4, 5, 6], "tz": "UTC",
         "languages": [{"code": "ja", "priority": "steady", "focus": "trip to Japan"},
                       {"code": "pl", "priority": "steady", "focus": "everyday talk"}]},
    )  # fmt: skip
    assert "trip to Japan" in prompts["ja"] and "everyday talk" not in prompts["ja"]
    assert "everyday talk" in prompts["pl"] and "trip to Japan" not in prompts["pl"]
    saved = {x["code"]: x["focus"] for x in view["plan"]["settings"]["languages"]}
    assert saved == {"ja": "trip to Japan", "pl": "everyday talk"}
