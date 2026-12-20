"""Progress analytics for one language: study activity, retention, vocabulary growth,
upcoming workload, grammar mastery and recurring mistakes.

Everything is computed from what the app already records (reviews, cards, lessons, drills,
mistakes); nothing extra is stored.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
import json
import sqlite3

from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.listening import stats as listening_stats
from deepglottt.language_learning.service import zone
from deepglottt.language_learning.store import LanguageStore, now_utc

ACTIVITY_DAYS = 84  # 12 weeks
RETENTION_WEEKS = 12
FORECAST_DAYS = 14
MATURE_DAYS = 21  # a review after a gap this long tests long-term memory
LEARNING_GAP = timedelta(hours=20)  # closer repeats are learning steps, not memory tests
MAX_REVIEW_MS = 60_000  # an idle card doesn't count as an hour of study
MASTERED = 0.9
SOLID = 0.8
RECENT_DAYS = 30

# Mistake types that are about grammar (the rest are spelling and word choice).
GRAMMAR_TYPES = (
    "gender", "case", "agreement", "verb_form", "tense", "aspect", "word_order", "preposition",
    "article", "particle", "politeness",
)  # fmt: skip


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        is not None
    )


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def activity(reviews: list[dict], today: date, tz) -> dict:
    """Reviews, new words and minutes for each of the last 12 weeks' days."""
    per_day: dict[date, dict] = defaultdict(lambda: {"reviews": 0, "new": 0, "ms": 0})
    for r in reviews:
        day = r["at"].astimezone(tz).date()
        entry = per_day[day]
        entry["reviews"] += 1
        entry["new"] += 1 if r["was_new"] else 0
        entry["ms"] += min(r["duration_ms"] or 0, MAX_REVIEW_MS)
    first = today - timedelta(days=ACTIVITY_DAYS - 1)
    days = []
    for i in range(ACTIVITY_DAYS):
        day = first + timedelta(days=i)
        entry = per_day.get(day, {"reviews": 0, "new": 0, "ms": 0})
        days.append(
            {
                "date": day.isoformat(),
                "reviews": entry["reviews"],
                "new": entry["new"],
                "minutes": round(entry["ms"] / 60000, 1),
            }
        )
    return {"days": days}


def memory_tests(reviews: list[dict]) -> list[dict]:
    """Reviews that tested memory: not a card's first showing and not a same-day repeat.
    Each is marked mature when the gap since the last review was MATURE_DAYS or more."""
    last: dict[str, datetime] = {}
    tests = []
    for r in reviews:  # oldest first
        before = last.get(r["lexeme_id"])
        last[r["lexeme_id"]] = r["at"]
        if r["was_new"] or before is None or r["at"] - before < LEARNING_GAP:
            continue
        tests.append(
            {
                "at": r["at"],
                "passed": r["rating"] > 1,
                "mature": r["at"] - before >= timedelta(days=MATURE_DAYS),
            }
        )
    return tests


def _rate(items: list[dict]) -> dict:
    passed = sum(1 for t in items if t["passed"])
    return {
        "passed": passed,
        "total": len(items),
        "rate": round(passed / len(items), 3) if items else None,
    }


def retention(reviews: list[dict], today: date, tz) -> dict:
    tests = memory_tests(reviews)
    this_week = _week_start(today)
    weeks = []
    for i in range(RETENTION_WEEKS - 1, -1, -1):
        start = this_week - timedelta(weeks=i)
        items = [t for t in tests if _week_start(t["at"].astimezone(tz).date()) == start]
        weeks.append({"week": start.isoformat(), **_rate(items)})
    recent = [t for t in tests if (today - t["at"].astimezone(tz).date()).days < RECENT_DAYS]
    return {
        "target": 0.9,
        "recent": _rate(recent),
        "young": _rate([t for t in recent if not t["mature"]]),
        "mature": _rate([t for t in recent if t["mature"]]),
        "weeks": weeks,
    }


def growth(conn: sqlite3.Connection, code: str, today: date, tz) -> dict:
    rows = conn.execute(
        "SELECT introduced_at, status, stability FROM cards WHERE lang=? AND status!='skipped'",
        (code,),
    ).fetchall()
    per_week: Counter = Counter()
    for row in rows:
        per_week[_week_start(_parse(row["introduced_at"]).astimezone(tz).date())] += 1
    learning = [r for r in rows if r["status"] == "learning"]
    points = []
    if per_week:
        cursor, end, total = min(per_week), _week_start(today), 0
        while cursor <= end:
            total += per_week.get(cursor, 0)
            points.append({"week": cursor.isoformat(), "words": total})
            cursor += timedelta(weeks=1)
    return {
        "weeks": points[-26:],
        "words": len(rows),
        "known": sum(1 for r in rows if r["status"] == "known"),
        "learning": len(learning),
        "mature": sum(1 for r in learning if (r["stability"] or 0) >= MATURE_DAYS),
    }


def forecast(conn: sqlite3.Connection, code: str, now: datetime, tz) -> dict:
    today = now.astimezone(tz).date()
    rows = conn.execute(
        "SELECT due FROM cards WHERE lang=? AND status='learning' AND due IS NOT NULL", (code,)
    ).fetchall()
    per_day: Counter = Counter()
    overdue = 0
    for row in rows:
        due = _parse(row["due"])
        if due <= now:
            overdue += 1
            continue
        per_day[due.astimezone(tz).date()] += 1
    days = [
        {
            "date": (today + timedelta(days=i)).isoformat(),
            "due": per_day.get(today + timedelta(days=i), 0),
        }
        for i in range(FORECAST_DAYS)
    ]
    days[0]["due"] += overdue
    return {"days": days, "due_now": overdue}


def _status(score: float | None) -> str:
    if score is None:
        return "new"
    return "mastered" if score >= MASTERED else "solid" if score >= SOLID else "practising"


def grammar(conn: sqlite3.Connection, code: str, now: datetime) -> dict:
    """Grammar points met in textbook lessons and drills, each with the best score so far,
    and the grammar mistake areas with how often they came up lately."""
    points: dict[str, dict] = {}

    def add(name: str, score: float | None, where: str) -> None:
        name = name.strip()
        if not name:
            return
        key = name.casefold()
        entry = points.setdefault(key, {"point": name, "score": None, "seen_in": []})
        if score is not None:
            entry["score"] = max(entry["score"] or 0.0, score)
        if where not in entry["seen_in"]:
            entry["seen_in"].append(where)

    for row in conn.execute(
        "SELECT l.title, l.data, l.progress FROM lessons l JOIN courses c ON c.id=l.course_id "
        "WHERE c.lang=? AND l.status='ready' ORDER BY c.created_at, l.position",
        (code,),
    ):
        data = json.loads(row["data"] or "{}")
        progress = json.loads(row["progress"] or "{}")
        score = progress.get("score") if progress.get("attempts") else None
        for item in data.get("grammar") or []:
            add(str(item.get("point") or ""), score, row["title"])
    if _has_table(conn, "drills"):
        for row in conn.execute(
            "SELECT topic, best FROM drills WHERE lang=? ORDER BY created_at", (code,)
        ):
            add(row["topic"], row["best"], "drill")
    from deepglottt.language_learning.lesson_tests import point_scores

    for point, score in point_scores(conn, code):
        add(point, score, "test")
    from deepglottt.language_learning.inflection import point_scores as form_scores

    for point, score in form_scores(conn, code):
        add(point, score, "forms")

    recent_since = (now - timedelta(days=RECENT_DAYS)).isoformat()
    earlier_since = (now - timedelta(days=2 * RECENT_DAYS)).isoformat()
    marks = ",".join("?" for _ in GRAMMAR_TYPES)
    areas = []
    for row in conn.execute(
        "SELECT type, SUM(created_at >= ?) AS recent, "
        "SUM(created_at >= ? AND created_at < ?) AS earlier, COUNT(*) AS total "
        f"FROM mistakes WHERE lang=? AND type IN ({marks}) GROUP BY type ORDER BY recent DESC, total DESC",
        (recent_since, earlier_since, recent_since, code, *GRAMMAR_TYPES),
    ):
        areas.append(
            {
                "type": row["type"],
                "recent": row["recent"] or 0,
                "earlier": row["earlier"] or 0,
                "total": row["total"],
            }
        )
    # Weakest first; within a group, in the order the book teaches them (stable sort).
    items = sorted(
        points.values(),
        key=lambda p: {"practising": 0, "solid": 1, "new": 2, "mastered": 3}[_status(p["score"])],
    )
    for item in items:
        item["status"] = _status(item["score"])
    counts = Counter(item["status"] for item in items)
    return {"points": items, "counts": dict(counts), "areas": areas}


def mistakes(conn: sqlite3.Connection, code: str, today: date, tz) -> dict:
    rows = conn.execute(
        "SELECT type, wrong, right, created_at FROM mistakes WHERE lang=? ORDER BY id", (code,)
    ).fetchall()
    this_week = _week_start(today)
    weekly: Counter = Counter(
        _week_start(_parse(r["created_at"]).astimezone(tz).date()) for r in rows
    )
    weeks = [
        {
            "week": (this_week - timedelta(weeks=i)).isoformat(),
            "mistakes": weekly.get(this_week - timedelta(weeks=i), 0),
        }
        for i in range(RETENTION_WEEKS - 1, -1, -1)
    ]
    practice = defaultdict(int)
    for row in conn.execute("SELECT created_at FROM practice WHERE lang=?", (code,)):
        practice[_week_start(_parse(row["created_at"]).astimezone(tz).date()).isoformat()] += 1
    for week in weeks:
        week["checked"] = practice.get(week["week"], 0)
    repeated: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["right"].strip().casefold(), row["type"])
        entry = repeated.setdefault(
            key, {"right": row["right"], "type": row["type"], "wrong": [], "count": 0}
        )
        entry["count"] += 1
        entry["last"] = row["created_at"]
        if row["wrong"] not in entry["wrong"]:
            entry["wrong"].append(row["wrong"])
    again = sorted(
        (e for e in repeated.values() if e["count"] > 1), key=lambda e: (-e["count"], e["right"])
    )
    return {"weeks": weeks, "total": len(rows), "repeated": again[:8]}


def progress(store: LanguageStore, code: str, tz_name: str | None = None) -> dict:
    require_language(code)
    tz = zone(tz_name)
    now = now_utc()
    today = now.astimezone(tz).date()
    with store.connect() as conn:
        reviews = [
            {**dict(r), "at": _parse(r["reviewed_at"])}
            for r in conn.execute(
                "SELECT lexeme_id, rating, reviewed_at, duration_ms, was_new FROM reviews "
                "WHERE lang=? ORDER BY reviewed_at",
                (code,),
            )
        ]
        recent = [
            r
            for r in reviews
            if r["at"]
            >= datetime.combine(today - timedelta(days=ACTIVITY_DAYS), time.min, tzinfo=tz)
        ]
        result = {
            "activity": {**activity(recent, today, tz), **_totals(reviews, today, tz)},
            "retention": retention(reviews, today, tz),
            "growth": growth(conn, code, today, tz),
            "forecast": forecast(conn, code, now, tz),
            "grammar": grammar(conn, code, now),
            "mistakes": mistakes(conn, code, today, tz),
        }
    from deepglottt.language_learning import srs_tuning

    result["schedule"] = srs_tuning.status(store, code)
    result["listening"] = listening_stats(
        store, code, (now - timedelta(days=RECENT_DAYS)).isoformat()
    )
    return result


def _totals(reviews: list[dict], today: date, tz) -> dict:
    """Lifetime figures (the activity strip only covers the last 12 weeks)."""
    days = {r["at"].astimezone(tz).date() for r in reviews}
    streak = 0
    cursor = today if today in days else today - timedelta(days=1)
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    best = run = 0
    previous: date | None = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return {
        "streak": streak,
        "studied_today": today in days,
        "best_streak": best,
        "study_days": len(days),
        "reviews_total": len(reviews),
        "minutes_total": round(
            sum(min(r["duration_ms"] or 0, MAX_REVIEW_MS) for r in reviews) / 60000
        ),
    }
