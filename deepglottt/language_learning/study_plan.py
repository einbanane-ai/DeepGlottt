"""One study plan for all the learner's languages (v1.2).

The learner gives one time budget (study days, minutes per day, a start time, weeks) and a
priority per language: *focus*, *steady*, *maintain* (reviews plus a talk or reading now and
then, no new words or lessons) or *paused*. The plan then:

1. Estimates each language's daily review time from its due-card forecast and the learner's
   own seconds per card, and sets a daily new-word limit per language so all reviews together
   take at most half the day's minutes (lower priorities give up new words first).
2. Splits the rest of the day into activity sessions and shares them out by priority, giving a
   language at least the sessions its textbook pace needs (lessons per week, or a course to
   finish by a date).
3. Spreads each language's sessions evenly over the days, keeping close pairs (German/Dutch, and
   pairs the mix-up log shows being confused) apart where it can.
4. Lets the instructor write each language's activities (``instructor.write_plan``), then makes
   sure close pairs never get new grammar (a lesson or drill) on the same day.
5. Puts every session on one calendar, back to back from the start time.

Once a week (when the plan is opened) it rebalances from what happened, without touching
finished or past days: missed lessons and tests move to the language's next free session, and
a language whose memory tests slipped below 80% gets fewer new words (above 92%, more again).
Each change is recorded so the page can say what changed and why.

Plans made per language before v1.2 are merged into one plan the first time it is read.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, time, timedelta
import json
import logging
import math
import re
import sqlite3
from statistics import median
from uuid import uuid4

from deepglottt.language_learning import exams, instructor, refresh
from deepglottt.language_learning.languages import LANGUAGES, require_language
from deepglottt.language_learning.store import LanguageStore

logger = logging.getLogger(__name__)

PRIORITIES = {"focus": 3, "steady": 2, "maintain": 1, "paused": 0}
INPUT_MIXES = ("balanced", "input")  # input: most activities reading and listening
# Languages close enough that new grammar in both on one day blurs together.
CLOSE_PAIRS = {frozenset({"de", "nl"})}
MIXUP_PAIR_MISTAKES = 3  # mistakes traced to another studied language that make a pair close
MAX_WEEKS = 8
MIN_DAY_MINUTES, MAX_DAY_MINUTES = 15, 180
MIN_REVIEW, MAX_REVIEW = 5, 30  # minutes of flashcards per language and day
DEFAULT_CARD_SECONDS = 10
# Planning load: each daily new word adds about this many cards a day to review once the
# schedule settles (a common rule of thumb puts the long-run figure near 10; the first weeks
# are lighter, so the plan uses the middle).
NEW_WORD_LOAD = 6
REVIEW_SHARE = 0.5  # reviews may take at most this share of the day
MIN_ACTIVITY, TARGET_ACTIVITY, MAX_ACTIVITIES = 15, 25, 6
FORECAST_DAYS = 14
GRAMMAR_KINDS = {"lesson", "drill"}
REBALANCE_DAYS = 7
LOW_RETENTION, HIGH_RETENTION, RETENTION_MIN_TESTS = 0.8, 0.92, 20
CALENDAR_NAME = "DeepGlottt study plan"
CALENDAR_COLOR = "#2f6fde"
MAX_CHANGES = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS study_plan (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    created_at TEXT NOT NULL,
    settings TEXT NOT NULL,         -- JSON: weeks, weekdays, minutes, time, tz, languages (each with its focus)
    languages TEXT NOT NULL,        -- JSON: per language priority, share, new-word limit, review minutes…
    warnings TEXT NOT NULL,         -- JSON: what didn't fit
    changes TEXT NOT NULL,          -- JSON: weekly rebalancing, newest first
    rebalanced_at TEXT NOT NULL,    -- YYYY-MM-DD
    source TEXT NOT NULL            -- claude | local | rules | merged
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _zone(tz: str | None):
    from deepglottt.language_learning.service import zone

    return zone(tz)


def ensure_schema(store: LanguageStore) -> None:
    instructor.ensure_schema(store)
    with store.connect() as conn:
        conn.executescript(SCHEMA)
    merge_old_plans(store)


def _row(store: LanguageStore) -> sqlite3.Row | None:
    with store.connect() as conn:
        return conn.execute("SELECT * FROM study_plan WHERE id=1").fetchone()


# ---------- settings ----------


def _clock(value: object, default: str = "19:00") -> str:
    try:
        hour, minute = (int(x) for x in str(value or default).split(":"))
    except ValueError:
        return default
    return f"{min(max(hour, 0), 23):02d}:{min(max(minute, 0), 59):02d}"


def _int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


# How a focus text names a language or a country where it is spoken.
FOCUS_NAMES = {
    "de": r"german|austria|deutsch|österreich|berlin|vienna|munich",
    "fr": r"french|france|français|paris|quebec|québec",
    "pl": r"(?-i:Polish)|poland|polsk|warsaw|krak[oó]w",
    "ja": r"japan|日本|tokyo|kyoto|osaka",
    "nl": r"dutch|netherlands|holland|nederland|flemish|amsterdam",
}


def split_focus(settings: dict) -> dict:
    """Plans before v3.8 had one focus text for every language. It goes to the languages it
    names ("a trip to Japan" is Japanese only), or to all of them when it names none."""
    if "focus" not in settings:
        return settings
    shared = str(settings["focus"] or "").strip()
    entries = settings["languages"]
    named = {
        x["code"]
        for x in entries
        if re.search(rf"\b(?:{FOCUS_NAMES.get(x['code'], '(?!)')})", shared, re.IGNORECASE)
    }
    return {
        **{key: value for key, value in settings.items() if key != "focus"},
        "languages": [
            {**x, "focus": x.get("focus") or (shared if not named or x["code"] in named else "")}
            for x in entries
        ],
    }


def clean_settings(store: LanguageStore, raw: dict, today: date | None = None) -> dict:
    """Clamp the form's values; every active language gets an entry (steady unless chosen)."""
    weekdays = sorted({d for d in (_int(x, -1) for x in raw.get("weekdays") or []) if 0 <= d <= 6})
    tz = str(raw.get("tz") or "UTC")[:60]
    today = today or datetime.now(_zone(tz)).date()
    given = {str(x.get("code")): x for x in raw.get("languages") or [] if isinstance(x, dict)}
    languages = []
    for profile in store.profiles():
        code = profile["lang"]
        if not profile["active"]:
            continue
        entry = given.get(code) or {}
        priority = entry.get("priority") if entry.get("priority") in PRIORITIES else "steady"
        pace = entry.get("pace")
        try:
            pace = round(min(max(float(pace), 0.0), 7.0), 1) if pace not in (None, "") else None
        except (TypeError, ValueError):
            pace = None
        target = None
        raw_target = entry.get("target") if isinstance(entry.get("target"), dict) else None
        if raw_target:
            try:
                when = date.fromisoformat(str(raw_target.get("date")))
            except ValueError:
                when = None
            course = store.course(str(raw_target.get("course_id") or ""))
            if when and when > today and course and course["lang"] == code:
                target = {"course_id": course["id"], "date": when.isoformat()}
        exam = exams.clean_goal(entry.get("exam"), code, today)
        fast = refresh.track(store, code) is not None
        if exam and target is None and pace is None and not fast:
            # Work back from the exam: finish the book at its level before the mock weeks.
            target = exams.textbook_target(course_track(store, code), exam, today)
        mix = entry.get("input") if entry.get("input") in INPUT_MIXES else "balanced"
        languages.append(
            {"code": code, "priority": priority, "pace": pace, "target": target, "exam": exam,
             "fast_track": fast and target is None and pace is None, "input": mix,
             "focus": str(entry.get("focus") or "").strip()[:300]}
        )  # fmt: skip
    if not any(PRIORITIES[x["priority"]] for x in languages):
        raise ValueError("Pick at least one language to study (not all paused).")
    return {
        "weeks": min(max(_int(raw.get("weeks"), 4), 1), MAX_WEEKS),
        "weekdays": weekdays or [0, 1, 2, 3, 4],
        "minutes": min(max(_int(raw.get("minutes"), 45), MIN_DAY_MINUTES), MAX_DAY_MINUTES),
        "time": _clock(raw.get("time")),
        "tz": tz,
        "languages": languages,
    }


# ---------- what each language needs ----------


def card_seconds(store: LanguageStore, code: str) -> float:
    """The learner's typical seconds per flashcard in this language (median of recent reviews)."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT duration_ms FROM reviews WHERE lang=? AND duration_ms BETWEEN 1000 AND 120000 "
            "ORDER BY id DESC LIMIT 300",
            (code,),
        ).fetchall()
    if len(rows) < 30:
        return DEFAULT_CARD_SECONDS
    return round(min(max(median(r[0] for r in rows) / 1000, 4.0), 40.0), 1)


def due_per_day(store: LanguageStore, code: str) -> float:
    """Cards already scheduled over the next two weeks (overdue ones included), per day."""
    until = datetime.now(UTC) + timedelta(days=FORECAST_DAYS)
    with store.connect() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='learning' AND due IS NOT NULL "
            "AND due<=?",
            (code, until.isoformat()),
        ).fetchone()[0]
    return count / FORECAST_DAYS


def review_load(due: float, new: int, seconds: float) -> float:
    """Expected flashcard minutes a day."""
    return (due + NEW_WORD_LOAD * new) * seconds / 60


def review_minutes(due: float, new: int, seconds: float) -> int:
    minutes = math.ceil(review_load(due, new, seconds) / 5) * 5
    return min(max(minutes, MIN_REVIEW), MAX_REVIEW)


def new_word_limits(info: dict[str, dict], day_minutes: int) -> dict[str, int]:
    """Daily new words per language so all reviews fit in REVIEW_SHARE of the day.
    `info` maps code → weight, daily_new (the learner's setting), due, seconds.
    Maintain and paused languages get none; otherwise the language with the most new words
    for its weight gives one up, until the reviews fit."""
    limits = {c: (x["daily_new"] if x["weight"] >= 2 else 0) for c, x in info.items()}
    reviewing = [c for c, x in info.items() if x["weight"] > 0]
    allowed = max(MIN_REVIEW * len(reviewing), day_minutes * REVIEW_SHARE)

    def total() -> float:
        return sum(
            max(MIN_REVIEW, review_load(info[c]["due"], limits[c], info[c]["seconds"]))
            for c in reviewing
        )

    while total() > allowed:
        cuttable = [c for c in reviewing if limits[c] > 0]
        if not cuttable:
            break
        worst = max(cuttable, key=lambda c: (limits[c] / info[c]["weight"], c))
        limits[worst] -= 1
    return limits


def activity_slots(minutes_left: int) -> tuple[int, int]:
    """(sessions a day, minutes each) for the time after the reviews."""
    if minutes_left < MIN_ACTIVITY:
        return 0, 0
    count = min(MAX_ACTIVITIES, max(1, round(minutes_left / TARGET_ACTIVITY)))
    length = max(MIN_ACTIVITY, (minutes_left // count) // 5 * 5)
    return count, length


def course_track(store: LanguageStore, code: str) -> list[dict]:
    """The language's textbooks in study order, with lessons done and left."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT c.id, c.title, c.status, c.created_at, COUNT(l.id) AS total, "
            "SUM(CASE WHEN l.status='ready' THEN 1 ELSE 0 END) AS ready, "
            "SUM(CASE WHEN json_extract(l.progress, '$.passed') THEN 1 ELSE 0 END) AS passed "
            "FROM courses c LEFT JOIN lessons l ON l.course_id=c.id WHERE c.lang=? "
            "AND c.status != 'error' GROUP BY c.id ORDER BY c.created_at",
            (code,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "status": r["status"],
            "total": r["total"] or 0,
            "ready": r["ready"] or 0,
            "passed": r["passed"] or 0,
        }
        for r in rows
    ]


def lessons_wanted(
    store: LanguageStore, entry: dict, weeks: int, today: date
) -> tuple[int | None, float | None]:
    """(lesson sessions this plan should hold, lessons per week) from the pace or target date;
    (None, None) when the instructor may choose."""
    if PRIORITIES[entry["priority"]] < 2 or entry.get("fast_track"):
        return 0, 0.0
    open_count = len(instructor.open_lessons(store, entry["code"], 200))
    pace = entry.get("pace")
    target = entry.get("target")
    if target:
        left = 0
        for course in course_track(store, entry["code"]):
            left += course["total"] - course["passed"]
            if course["id"] == target["course_id"]:
                break
        weeks_left = max((date.fromisoformat(target["date"]) - today).days / 7, 1)
        pace = round(left / weeks_left, 2)
    if pace is None:
        return None, None
    return min(open_count, math.ceil(pace * weeks - 1e-9)), pace


def close_pairs(store: LanguageStore, codes: list[str]) -> set[frozenset]:
    """Fixed close pairs plus pairs the mix-up log shows being confused (3+ mistakes)."""
    from deepglottt.language_learning.mixups import mistake_groups

    names = {LANGUAGES[c].name.casefold(): c for c in LANGUAGES}
    pairs = {p for p in CLOSE_PAIRS if p <= set(codes)}
    for code in codes:
        for group in mistake_groups(store, code):
            other = names.get(group["source"].casefold())
            if other in codes and other != code and group["count"] >= MIXUP_PAIR_MISTAKES:
                pairs.add(frozenset({code, other}))
    return pairs


# ---------- sharing out the sessions ----------


def share_counts(
    total: int, weights: dict[str, int], demand: dict[str, int]
) -> tuple[dict[str, int], dict[str, int]]:
    """Split `total` sessions by weight (largest remainder), then move sessions to languages
    whose textbook pace needs more. Returns (counts, shortfall per language)."""
    active = {c: w for c, w in weights.items() if w > 0}
    counts = dict.fromkeys(active, 0)
    if not active or total <= 0:
        return counts, {c: n for c, n in demand.items() if n > 0}
    whole = sum(active.values())
    exact = {c: total * w / whole for c, w in active.items()}
    counts = {c: int(v) for c, v in exact.items()}
    for c in sorted(active, key=lambda c: (-(exact[c] - counts[c]), -active[c], c))[
        : total - sum(counts.values())
    ]:
        counts[c] += 1
    shortfall: dict[str, int] = {}
    for c in sorted(active, key=lambda c: (-active[c], c)):
        need = demand.get(c, 0) - counts[c]
        while need > 0:
            donors = [d for d in active if d != c and counts[d] > demand.get(d, 0)]
            if not donors:
                break
            donor = max(donors, key=lambda d: ((counts[d] - demand.get(d, 0)) / active[d], d))
            counts[donor] -= 1
            counts[c] += 1
            need -= 1
        if need > 0:
            shortfall[c] = need
    return counts, shortfall


def assign_days(
    per_day: int, days: int, counts: dict[str, int], pairs: set[frozenset], weights: dict[str, int]
) -> list[list[str]]:
    """Which language takes each activity session of each day: every language as evenly spread
    as its count allows, once a day where possible, close pairs on different days where possible."""
    total = per_day * days
    assigned = dict.fromkeys(counts, 0)
    schedule: list[list[str]] = []
    index = 0
    for _day in range(days):
        today: list[str] = []
        for _slot in range(per_day):
            index += 1
            open_ = [c for c in counts if assigned[c] < counts[c]]
            if not open_:
                break
            open_.sort(key=lambda c: (-(counts[c] * index / total - assigned[c]), -weights[c], c))
            fresh = [c for c in open_ if c not in today]
            apart = [c for c in fresh if not any(frozenset({c, o}) in pairs for o in today)]
            pick = (apart or fresh or open_)[0]
            today.append(pick)
            assigned[pick] += 1
        schedule.append(today)
    return schedule


def separate_grammar(
    plan: dict[str, list[tuple[int, dict]]], pairs: set[frozenset], weights: dict[str, int]
) -> int:
    """No close pair does new grammar on the same day: the lower-priority language swaps that
    activity with a later talk or reading of its own (on a day its partner has no grammar).
    `plan` maps code → [(day index, activity)] in order. Returns the swaps made."""
    swaps = 0

    def grammar_days(code: str) -> set[int]:
        return {d for d, a in plan.get(code, []) if a["kind"] in GRAMMAR_KINDS}

    for pair in pairs:
        a, b = sorted(pair)
        if a not in plan or b not in plan:
            continue
        mover = min((a, b), key=lambda c: (weights.get(c, 0), c == a))
        partner = b if mover == a else a
        items = plan[mover]
        for i, (day, activity) in enumerate(items):
            if activity["kind"] not in GRAMMAR_KINDS or day not in grammar_days(partner):
                continue
            busy = grammar_days(partner)
            for j in range(i + 1, len(items)):
                later_day, later = items[j]
                if later["kind"] == "test":
                    break  # keep a test after the lessons it covers
                if later["kind"] in ("talk", "reading") and later_day not in busy:
                    items[i], items[j] = (day, later), (later_day, activity)
                    swaps += 1
                    break
    return swaps


def day_order(entries: list[dict], weights: dict[str, int], pairs: set[frozenset]) -> list[dict]:
    """A day's sessions: every review first, then the activities; higher priority first, and a
    close pair's sessions not back to back where another order exists."""

    def arrange(items: list[dict]) -> list[dict]:
        left = sorted(
            items, key=lambda e: (-weights.get(e["lang"], 0), list(LANGUAGES).index(e["lang"]))
        )
        ordered: list[dict] = []
        while left:
            prev = ordered[-1]["lang"] if ordered else None
            pick = next(
                (e for e in left if prev is None or frozenset({prev, e["lang"]}) not in pairs),
                left[0],
            )
            ordered.append(pick)
            left.remove(pick)
        return ordered

    reviews = [e for e in entries if e["kind"] == "review"]
    return arrange(reviews) + arrange([e for e in entries if e["kind"] != "review"])


def _add_minutes(clock: str, minutes: int) -> str:
    hour, minute = (int(x) for x in clock.split(":"))
    total = min(hour * 60 + minute + minutes, 23 * 60 + 59)
    return f"{total // 60:02d}:{total % 60:02d}"


# ---------- making the plan ----------


def _start_day(store: LanguageStore, tz) -> date:
    """Today, unless a session of today is already done (then tomorrow, so nothing repeats)."""
    today = datetime.now(tz).date()
    with store.connect() as conn:
        done_today = conn.execute(
            "SELECT COUNT(*) FROM plan_sessions WHERE day=? AND done_at IS NOT NULL",
            (today.isoformat(),),
        ).fetchone()[0]
    return today + timedelta(days=1) if done_today else today


def _clear_from(store: LanguageStore, first_day: str) -> None:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT id, event_id FROM plan_sessions WHERE day>=? AND done_at IS NULL", (first_day,)
        ).fetchall()
        conn.executemany("DELETE FROM plan_sessions WHERE id=?", [(r["id"],) for r in rows])
        conn.execute("DELETE FROM study_plan")
        conn.execute("DELETE FROM plans")
    instructor._delete_events([r["event_id"] for r in rows if r["event_id"]])


def clear_plan(store: LanguageStore, tz: str | None = None) -> None:
    """Remove the plan and its unfinished sessions from today on (past days stay as history)."""
    ensure_schema(store)
    _clear_from(store, datetime.now(_zone(tz)).date().isoformat())


async def create_plan(store: LanguageStore, raw: dict) -> dict:
    ensure_schema(store)
    settings = clean_settings(store, raw)
    tz = _zone(settings["tz"])
    start = _start_day(store, tz)
    days = instructor.study_days(start, settings["weeks"], settings["weekdays"])
    if not days:
        raise ValueError("Pick at least one study day.")
    settings["start"] = start.isoformat()
    entries = {x["code"]: x for x in settings["languages"]}
    weights = {c: PRIORITIES[x["priority"]] for c, x in entries.items()}
    studying = [c for c, w in weights.items() if w > 0]

    info = {}
    for code in studying:
        store.ensure_seeded(code)
        info[code] = {
            "weight": weights[code],
            "daily_new": store.profile(code)["daily_new"],
            "due": due_per_day(store, code),
            "seconds": card_seconds(store, code),
        }
    limits = new_word_limits(info, settings["minutes"])
    reviews = {c: review_minutes(info[c]["due"], limits[c], info[c]["seconds"]) for c in studying}
    per_day, length = activity_slots(settings["minutes"] - sum(reviews.values()))

    wanted: dict[str, int | None] = {}
    paces: dict[str, float | None] = {}
    for code in studying:
        wanted[code], paces[code] = lessons_wanted(store, entries[code], settings["weeks"], start)
    # A lesson pace also needs its tests (one after every two lessons).
    demand = {c: n + n // 2 for c, n in wanted.items() if n}
    counts, shortfall = share_counts(per_day * len(days), weights, demand)
    for code, missing in shortfall.items():  # fewer lessons than the pace asks for
        if wanted.get(code):
            wanted[code] = max(0, min(wanted[code], counts.get(code, 0) - counts.get(code, 0) // 3))
    pairs = close_pairs(store, studying)
    schedule = assign_days(per_day, len(days), counts, pairs, weights)

    slots: dict[str, list[int]] = {c: [] for c in studying}
    for day_index, langs in enumerate(schedule):
        for code in langs:
            slots[code].append(day_index)

    gate = asyncio.Semaphore(2)  # the Mac bridge answers two Claude calls at a time

    async def write(code: str) -> tuple[str, dict, str]:
        others = [LANGUAGES[c].name for c in studying if c != code]
        async with gate:
            content, source = await instructor.write_plan(
                store, code, {**settings, "focus": entries[code]["focus"]}, len(slots[code]),
                activity_minutes=length, maintain=weights[code] == 1,
                fast_track=entries[code].get("fast_track", False),
                input_first=entries[code].get("input") == "input",
                lessons_wanted=wanted.get(code), others=others,
            )  # fmt: skip
        return code, content, source

    written = await asyncio.gather(*(write(c) for c in studying if slots[c]))
    content = {code: data for code, data, _source in written}
    sources = {code: source for code, _data, source in written}
    plan = {c: list(zip(slots[c], content[c]["days"], strict=False)) for c in content}
    separate_grammar(plan, pairs, weights)
    for code, items in plan.items():  # lessons back in book order after any swap
        fixed = instructor.fit_lessons(
            [a for _d, a in items],
            instructor.open_lessons(store, code, max(12, min(wanted.get(code) or 0, 24))),
            instructor.passed_lessons(store, code),
            None,
            code,
        )
        plan[code] = [(d, a) for (d, _old), a in zip(items, fixed, strict=True)]
    for code, items in plan.items():  # the last weeks before an exam: mock sections
        if entries[code].get("exam"):
            plan[code] = exams.add_mocks(items, [d for _w, d in days], entries[code]["exam"])

    rows = []
    for day_index, (week, day) in enumerate(days):
        entries_today = [
            {"lang": c, "kind": "review", "title": "Review", "minutes": reviews[c], "target": None,
             "detail": "Flashcards due today, plus new words."}
            for c in studying
        ]  # fmt: skip
        for code, items in plan.items():
            for d, activity in items:
                if d == day_index:
                    entries_today.append({**activity, "lang": code, "minutes": length})
        clock = settings["time"]
        for position, entry in enumerate(day_order(entries_today, weights, pairs)):
            rows.append(
                (uuid4().hex[:12], entry["lang"], day.isoformat(), position, week, entry["kind"],
                 entry["title"][:120], entry["detail"][:400], entry["minutes"], entry["target"], clock)
            )  # fmt: skip
            clock = _add_minutes(clock, entry["minutes"])

    languages = []
    activity_total = sum(len(v) for v in plan.values()) or 1
    for x in settings["languages"]:
        code = x["code"]
        data = content.get(code, {})
        languages.append(
            {
                "code": code,
                "priority": x["priority"],
                "share": round(100 * len(plan.get(code, [])) / activity_total),
                "sessions": len(plan.get(code, [])),
                "review_minutes": reviews.get(code, 0),
                "card_seconds": info.get(code, {}).get("seconds"),
                "daily_new": store.profile(code)["daily_new"],
                "new_limit": limits.get(code, 0),
                "lessons": sum(1 for _d, a in plan.get(code, []) if a["kind"] == "lesson"),
                "pace": paces.get(code),
                "target": x.get("target"),
                "exam": exam_view(x.get("exam")),
                "mocks": sum(1 for _d, a in plan.get(code, []) if a["kind"] == "mock"),
                "fast_track": x.get("fast_track", False),
                "input": x.get("input", "balanced"),
                "input_sessions": sum(
                    1 for _d, a in plan.get(code, []) if a["kind"] in instructor.INPUT_KINDS
                ),
                "overview": data.get("overview", ""),
                "weeks": data.get("weeks", []),
                "source": sources.get(code),
            }
        )
    warnings = []
    if per_day == 0:
        warnings.append({"type": "reviews_fill_day", "minutes": sum(reviews.values())})
    for code, missing in shortfall.items():
        warnings.append({"type": "pace_short", "lang": code, "sessions": missing})
    used = set(sources.values())
    source = next((s for s in ("claude", "local") if s in used), "rules")

    await asyncio.to_thread(_clear_from, store, start.isoformat())
    with store.connect() as conn:
        conn.executemany(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, "
            "target, start_time) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        conn.execute(
            "INSERT INTO study_plan(id, created_at, settings, languages, warnings, changes, "
            "rebalanced_at, source) VALUES (1,?,?,?,?,?,?,?)",
            (_now(), json.dumps(settings), json.dumps(languages), json.dumps(warnings), "[]",
             start.isoformat(), source),
        )  # fmt: skip
    await asyncio.to_thread(sync_calendar, store, settings["tz"])
    return await asyncio.to_thread(plan_view, store, settings["tz"])


def exam_goal(store: LanguageStore, code: str) -> dict | None:
    """The language's exam goal in the current plan, if any."""
    ensure_schema(store)
    row = _row(store)
    if row is None:
        return None
    entry = next((x for x in json.loads(row["settings"])["languages"] if x["code"] == code), None)
    return (entry or {}).get("exam")


def exam_view(goal: dict | None) -> dict | None:
    if not goal:
        return None
    exam = exams.EXAMS[goal["id"]]
    return {**goal, "name": exam["name"], "level": exam["level"],
            "sections": [x["name"] for x in exam["sections"]]}  # fmt: skip


# ---------- the new-word limit the plan sets ----------


def new_word_limit(store: LanguageStore, code: str) -> int | None:
    """The plan's daily new-word limit for a language, or None without a plan."""
    try:
        with store.connect() as conn:
            row = conn.execute("SELECT languages, settings FROM study_plan WHERE id=1").fetchone()
    except sqlite3.OperationalError:  # no plan was ever made
        return None
    if row is None:
        return None
    settings = json.loads(row["settings"])
    if settings.get("start"):  # a plan that has run its weeks no longer holds new words back
        end = date.fromisoformat(settings["start"]) + timedelta(weeks=settings.get("weeks") or 0)
        if datetime.now(_zone(settings.get("tz"))).date() >= end:
            return None
    for entry in json.loads(row["languages"]):
        if entry["code"] == code:
            limit = entry.get("new_limit")
            return None if limit is None else int(limit)
    return None


# ---------- calendar ----------


def _calendar():
    from deepglottt.services.calendar.models import CreateCalendar
    from deepglottt.services.calendar.store import get_calendar_store

    cal = get_calendar_store()
    for entry in cal.calendars()["calendars"]:
        if entry.name == CALENDAR_NAME:
            return cal, entry.id
    created = cal.create_calendar(CreateCalendar(name=CALENDAR_NAME, color=CALENDAR_COLOR))
    return cal, created["calendar"].id


def _times(day: str, clock: str, minutes: int, tz: str) -> tuple[str, str]:
    hour, minute = (int(x) for x in clock.split(":"))
    begin = datetime.combine(date.fromisoformat(day), time(hour, minute), _zone(tz))
    return begin.isoformat(), (begin + timedelta(minutes=minutes)).isoformat()


def _event_fields(row, tz: str) -> dict:
    start, end = _times(row["day"], row["start_time"] or "19:00", row["minutes"], tz)
    return {
        "title": f"{require_language(row['lang']).name} · {row['title']}",
        "notes": row["detail"],
        "location": instructor.session_link(row["lang"], row["kind"], row["target"], row["id"]),
        "start": start,
        "end": end,
        "tzid": tz,
        "color": instructor.CALENDAR_COLOR.get(row["lang"]),
    }


def sync_calendar(store: LanguageStore, tz: str) -> int:
    """Create events for sessions without one. Returns how many."""
    from deepglottt.services.calendar.models import EventInput

    try:
        cal, calendar_id = _calendar()
    except Exception:
        logger.warning("calendar unavailable; plan kept without events", exc_info=True)
        return 0
    today = datetime.now(_zone(tz)).date().isoformat()
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM plan_sessions WHERE event_id IS NULL AND done_at IS NULL "
            "AND start_time IS NOT NULL AND day>=? ORDER BY day, position",
            (today,),
        ).fetchall()
    created = 0
    for row in rows:
        try:
            event = cal.create(EventInput(calendar_id=calendar_id, **_event_fields(row, tz)))[
                "event"
            ]
        except Exception:
            logger.warning(
                "could not add plan session %s to the calendar", row["id"], exc_info=True
            )
            continue
        with store.connect() as conn:
            conn.execute("UPDATE plan_sessions SET event_id=? WHERE id=?", (event.id, row["id"]))
        created += 1
    return created


def _update_event(row, tz: str, **extra) -> None:
    if not row["event_id"]:
        return
    try:
        from deepglottt.services.calendar.models import EventPatch, EventPatchRequest
        from deepglottt.services.calendar.store import get_calendar_store

        get_calendar_store().update(
            row["event_id"],
            EventPatchRequest(changes=EventPatch(**_event_fields(row, tz), **extra)),
        )
    except Exception:
        logger.debug("could not update plan event %s", row["event_id"], exc_info=True)


# ---------- merging the old per-language plans ----------


def merge_old_plans(store: LanguageStore) -> None:
    """Turn per-language plans (before v1.2) into the shared plan, once: their sessions keep
    their content, the days' sessions run back to back, and every event moves to one calendar."""
    with store.connect() as conn:
        if conn.execute("SELECT 1 FROM study_plan WHERE id=1").fetchone():
            return
        old = conn.execute("SELECT * FROM plans ORDER BY lang").fetchall()
    if not old:
        return
    olds = [{**dict(r), "settings": json.loads(r["settings"])} for r in old]
    tz = olds[0]["settings"].get("tz") or "UTC"
    today = datetime.now(_zone(tz)).date().isoformat()
    codes = [o["lang"] for o in olds if o["lang"] in LANGUAGES]
    weights = dict.fromkeys(codes, PRIORITIES["steady"])
    settings = {
        "weeks": max(o["settings"].get("weeks", 4) for o in olds),
        "weekdays": sorted({d for o in olds for d in o["settings"].get("weekdays", [])}),
        "minutes": min(MAX_DAY_MINUTES, sum(o["settings"].get("minutes", 30) for o in olds)),
        "time": min(o["settings"].get("time", "19:00") for o in olds),
        "tz": tz,
        "languages": [
            {"code": o["lang"], "priority": "steady", "pace": None, "target": None,
             "focus": o["settings"].get("focus") or ""}
            for o in olds if o["lang"] in codes
        ],
    }  # fmt: skip
    pairs = {p for p in CLOSE_PAIRS if p <= set(codes)}
    with store.connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM plan_sessions ORDER BY day, position")]
        firsts = {
            r["lang"]: r["first"]
            for r in conn.execute("SELECT lang, MIN(day) AS first FROM plan_sessions GROUP BY lang")
        }
    # The merged plan starts where the newest of the old plans started.
    settings["start"] = max((firsts[c] for c in codes if c in firsts), default=today)
    by_day: dict[str, list[dict]] = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    updates = []
    for day, items in by_day.items():
        clock = settings["time"]
        for position, r in enumerate(day_order(items, weights, pairs)):
            r["position"], r["start_time"] = position, clock
            updates.append((position, clock, r["id"]))
            clock = _add_minutes(clock, r["minutes"])
    languages = [
        {"code": o["lang"], "priority": "steady", "share": None, "sessions": None,
         "review_minutes": None, "card_seconds": None, "daily_new": None, "new_limit": None,
         "lessons": None, "pace": None, "overview": o["overview"], "weeks": json.loads(o["weeks"]),
         "source": o["source"]}
        for o in olds
    ]  # fmt: skip
    with store.connect() as conn:
        if conn.execute("SELECT 1 FROM study_plan WHERE id=1").fetchone():
            return  # another request merged them meanwhile
        conn.executemany("UPDATE plan_sessions SET position=?, start_time=? WHERE id=?", updates)
        conn.execute(
            "INSERT INTO study_plan(id, created_at, settings, languages, warnings, changes, "
            "rebalanced_at, source) VALUES (1,?,?,?,?,?,?,?)",
            (_now(), json.dumps(settings), json.dumps(languages), "[]",
             json.dumps([{"type": "merged", "at": today, "count": len(olds)}]), today, "merged"),
        )  # fmt: skip
        conn.execute("DELETE FROM plans")
    _move_events(store, rows, tz, today)


def _move_events(store: LanguageStore, rows: list[dict], tz: str, today: str) -> None:
    """Move merged sessions' events to the shared calendar (future ones get their new times)
    and drop the per-language calendars once they are empty."""
    try:
        cal, calendar_id = _calendar()
        from deepglottt.services.calendar.models import EventPatch, EventPatchRequest

        for r in rows:
            if not r.get("event_id"):
                continue
            try:
                if r["day"] >= today and not r["done_at"]:
                    _update_event(r, tz, calendar_id=calendar_id)
                else:
                    cal.update(
                        r["event_id"],
                        EventPatchRequest(changes=EventPatch(calendar_id=calendar_id)),
                    )
            except Exception:
                logger.debug("could not move plan event %s", r["event_id"], exc_info=True)
        for entry in cal.calendars()["calendars"]:
            if entry.name.endswith(" study plan") and entry.name != CALENDAR_NAME:
                _calendars, events = cal.export(entry.id)
                if not events:
                    cal.delete_calendar(entry.id)
    except Exception:
        logger.warning("calendar unavailable; merged plan events not moved", exc_info=True)


# ---------- weekly rebalancing ----------


def _retention(store: LanguageStore, code: str, since: datetime) -> tuple[float | None, int]:
    """Share of memory tests passed since a moment, and how many there were."""
    from deepglottt.language_learning.analytics import _parse, memory_tests

    with store.connect() as conn:
        reviews = [
            {**dict(r), "at": _parse(r["reviewed_at"])}
            for r in conn.execute(
                "SELECT lexeme_id, rating, reviewed_at, was_new FROM reviews WHERE lang=? "
                "ORDER BY reviewed_at",
                (code,),
            )
        ]
    tests = [t for t in memory_tests(reviews) if t["at"] >= since]
    if not tests:
        return None, 0
    return sum(t["passed"] for t in tests) / len(tests), len(tests)


def rebalance(store: LanguageStore, tz_name: str | None, today: date | None = None) -> list[dict]:
    """The weekly look back. Returns the changes made (also saved on the plan)."""
    row = _row(store)
    if row is None:
        return []
    tz = _zone(tz_name)
    today = today or datetime.now(tz).date()
    last = date.fromisoformat(row["rebalanced_at"])
    if (today - last).days < REBALANCE_DAYS:
        return []
    settings = json.loads(row["settings"])
    plan_tz = settings.get("tz") or "UTC"
    languages = json.loads(row["languages"])
    for code in {x["code"] for x in languages}:
        instructor.refresh_done(store, code, tz_name)
    changes: list[dict] = []
    with store.connect() as conn:
        missed = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM plan_sessions WHERE day>=? AND day<? AND done_at IS NULL "
                "AND kind != 'review' ORDER BY day, position",
                (last.isoformat(), today.isoformat()),
            )
        ]
        future = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM plan_sessions WHERE day>=? AND done_at IS NULL AND kind != 'review' "
                "ORDER BY day, position",
                (today.isoformat(),),
            )
        ]
    moved: dict[str, int] = {}
    left: dict[str, int] = {}
    passed = {
        code: {x["id"] for x in instructor.passed_lessons(store, code, 500)}
        for code in {m["lang"] for m in missed}
    }
    for item in missed:
        if item["kind"] == "lesson" and item["target"] in passed[item["lang"]]:
            continue  # done another way (e.g. on a different day)
        if item["kind"] not in ("lesson", "test"):
            left[item["lang"]] = left.get(item["lang"], 0) + 1
            continue
        spot = next(
            (
                f
                for f in future
                if f["lang"] == item["lang"] and f["kind"] in ("talk", "reading", "drill")
            ),
            None,
        )
        if spot is None:
            left[item["lang"]] = left.get(item["lang"], 0) + 1
            continue
        future.remove(spot)
        with store.connect() as conn:
            conn.execute(
                "UPDATE plan_sessions SET kind=?, title=?, detail=?, target=? WHERE id=?",
                (item["kind"], item["title"], item["detail"], item["target"], spot["id"]),
            )
            conn.execute("DELETE FROM plan_sessions WHERE id=?", (item["id"],))
            fresh = conn.execute("SELECT * FROM plan_sessions WHERE id=?", (spot["id"],)).fetchone()
        instructor._delete_events([item["event_id"]] if item["event_id"] else [])
        _update_event(fresh, plan_tz)
        moved[item["lang"]] = moved.get(item["lang"], 0) + 1
    for code, count in moved.items():
        changes.append({"type": "moved", "lang": code, "count": count})
    for code, count in left.items():
        changes.append({"type": "missed", "lang": code, "count": count})
    since = datetime.combine(last, time.min, tz)
    for entry in languages:
        limit = entry.get("new_limit")
        if limit is None or PRIORITIES.get(entry["priority"], 0) < 2:
            continue
        rate, tests = _retention(store, entry["code"], since)
        if rate is None or tests < RETENTION_MIN_TESTS:
            continue
        setting = store.profile(entry["code"])["daily_new"]
        if rate < LOW_RETENTION and limit > 0:
            new = math.floor(limit * 0.7)
        elif rate >= HIGH_RETENTION and limit < setting:
            new = min(setting, limit + 2)
        else:
            continue
        changes.append({"type": "new_words", "lang": entry["code"], "from": limit, "to": new,
                        "retention": round(rate, 3)})  # fmt: skip
        entry["new_limit"] = new
    stamped = [{**c, "at": today.isoformat()} for c in changes] or [
        {"type": "on_track", "at": today.isoformat()}
    ]
    history = (stamped + json.loads(row["changes"]))[:MAX_CHANGES]
    with store.connect() as conn:
        conn.execute(
            "UPDATE study_plan SET languages=?, changes=?, rebalanced_at=? WHERE id=1",
            (json.dumps(languages), json.dumps(history), today.isoformat()),
        )
    return stamped


# ---------- reading the plan ----------


def projections(
    store: LanguageStore, code: str, lesson_days: list[str], weeks: int, today: date
) -> list[dict]:
    """Each textbook with a projected finish: the k-th lesson left gets the k-th planned lesson
    day; past the plan, the plan's own pace carries on."""
    track = course_track(store, code)
    pace = len(lesson_days) / max(weeks, 1)
    last = date.fromisoformat(lesson_days[-1]) if lesson_days else today
    position = 0
    courses = []
    for course in track:
        left = course["total"] - course["passed"]
        finish = None
        if left == 0 and course["total"]:
            finish = "done"
        elif left:
            position += left
            if position <= len(lesson_days):
                finish = lesson_days[position - 1]
            elif pace > 0:
                extra_weeks = (position - len(lesson_days)) / pace
                finish = (last + timedelta(days=math.ceil(extra_weeks * 7))).isoformat()
        courses.append({**course, "finish": finish})
    return courses


def plan_view(store: LanguageStore, tz: str | None, lang: str | None = None) -> dict:
    ensure_schema(store)
    rebalance(store, tz)
    row = _row(store)
    today = datetime.now(_zone(tz)).date()
    with store.connect() as conn:
        codes = [r[0] for r in conn.execute("SELECT DISTINCT lang FROM plan_sessions")]
    for code in codes:
        instructor.refresh_done(store, code, tz)
    with store.connect() as conn:
        query = "SELECT * FROM plan_sessions" + (" WHERE lang=?" if lang else "")
        rows = conn.execute(query + " ORDER BY day, position", (lang,) if lang else ()).fetchall()
    sessions = [instructor.session_dict(r) for r in rows]
    if row is None:
        return {"plan": None, "sessions": [s for s in sessions if s["done"]][-20:], "today": []}
    settings = split_focus(json.loads(row["settings"]))
    languages = json.loads(row["languages"])
    first_day = settings.get("start") or row["created_at"][:10]
    # Today stays whole even when a replan made today starts tomorrow.
    current = [s for s in sessions if s["day"] >= min(first_day, today.isoformat())]
    courses = {}
    for entry in languages:
        code = entry["code"]
        if lang and code != lang:
            continue
        lesson_days = [
            s["day"] for s in sessions
            if s["lang"] == code and s["kind"] == "lesson" and not s["done"] and s["day"] >= today.isoformat()
        ]  # fmt: skip
        courses[code] = projections(store, code, lesson_days, settings["weeks"], today)
    return {
        "plan": {
            "created_at": row["created_at"],
            "settings": settings,
            "languages": languages,
            "warnings": json.loads(row["warnings"]),
            "changes": json.loads(row["changes"]),
            "source": row["source"],
            "done": sum(s["done"] for s in current),
            "total": len(current),
        },
        "sessions": current,
        "today": [s for s in current if s["day"] == today.isoformat()],
        "courses": courses,
    }


def today_sessions(store: LanguageStore, tz: str | None) -> list[dict]:
    """Today's sessions across every language, in the order they run, for the dashboard."""
    return plan_view(store, tz)["today"]


def setup_info(store: LanguageStore, tz: str | None) -> dict:
    """What the plan form needs: active languages with their review estimate and textbooks."""
    ensure_schema(store)
    languages = []
    for profile in store.profiles():
        if not profile["active"]:
            continue
        code = profile["lang"]
        store.ensure_seeded(code)
        due, seconds = due_per_day(store, code), card_seconds(store, code)
        languages.append(
            {
                "code": code,
                "level": profile["level"],
                "daily_new": profile["daily_new"],
                "due_per_day": round(due, 1),
                "card_seconds": seconds,
                "review_minutes": review_minutes(due, profile["daily_new"], seconds),
                "courses": course_track(store, code),
                "exams": [
                    {"id": e["id"], "name": e["name"], "level": e["level"]}
                    for e in exams.exams_for(code)
                ],
            }
        )
    pairs = close_pairs(store, [x["code"] for x in languages])
    return {
        "languages": languages,
        "close_pairs": sorted(sorted(p) for p in pairs),
        "limits": {"min_minutes": MIN_DAY_MINUTES, "max_minutes": MAX_DAY_MINUTES,
                   "max_weeks": MAX_WEEKS, "review_share": REVIEW_SHARE},
    }  # fmt: skip
