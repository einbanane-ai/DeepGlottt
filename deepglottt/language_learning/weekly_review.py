"""The weekly review (v1.4): a page the instructor writes about one Monday–Sunday week.

The facts come from the learner's own data: time studied, reviews and new words, retention
(memory tests, as on the Progress tab), the words that slipped, recurring mistakes, input (texts
and words read, listening sentences heard, conversation turns), the plan's
sessions done, and what the weekly rebalance changed for the week after. Claude writes the review
from those facts only, in the instructor's voice; it is saved per week. Without Claude the page
shows the facts with a short summary built from them (never a local model's guess).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
import hashlib
import json
import re

WORD = re.compile(r"\w+(?:['’-]\w+)*")

from deepglottt.language_learning.analytics import (
    LEARNING_GAP,
    MAX_REVIEW_MS,
    _has_table,
    _parse,
    _week_start,
)
from deepglottt.language_learning.mixups import name
from deepglottt.language_learning.store import LanguageStore, iso, now_utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS weekly_reviews (
    week TEXT PRIMARY KEY,          -- the Monday, YYYY-MM-DD
    key TEXT NOT NULL,              -- hash of the facts the note was written from
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
SLIPPED = 8  # words that slipped, per language
MISTAKE_GROUPS = 3


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def week_bounds(week: date, tz) -> tuple[datetime, datetime]:
    start = datetime.combine(week, time.min, tz)
    return start, start + timedelta(days=7)


def default_week(today: date) -> date:
    """The last finished week; on a Monday or Sunday the one just ending is what matters."""
    monday = _week_start(today)
    return monday if today.weekday() == 6 else monday - timedelta(days=7)


def _language_facts(conn, code: str, start: datetime, end: datetime, tz) -> dict | None:
    rows = conn.execute(
        "SELECT r.lexeme_id, r.rating, r.reviewed_at, r.duration_ms, r.was_new, "
        "json_extract(l.data, '$.word') AS word FROM reviews r "
        "LEFT JOIN lexemes l ON l.id=r.lexeme_id WHERE r.lang=? AND r.reviewed_at<? "
        "ORDER BY r.reviewed_at",
        (code, iso(end)),
    ).fetchall()
    last: dict[str, datetime] = {}
    reviews = new = ms = tests = passed = 0
    days: set[date] = set()
    slipped: Counter[str] = Counter()
    for r in rows:
        at = _parse(r["reviewed_at"])
        before = last.get(r["lexeme_id"])
        last[r["lexeme_id"]] = at
        if at < start:
            continue
        reviews += 1
        new += 1 if r["was_new"] else 0
        ms += min(r["duration_ms"] or 0, MAX_REVIEW_MS)
        days.add(at.astimezone(tz).date())
        if r["was_new"] or before is None or at - before < LEARNING_GAP:
            continue
        tests += 1
        if r["rating"] > 1:
            passed += 1
        elif r["word"]:
            slipped[r["word"]] += 1
    mistakes: list[dict] = []
    if _has_table(conn, "mistakes"):
        found = conn.execute(
            "SELECT type, wrong, right, interference FROM mistakes WHERE lang=? "
            "AND created_at>=? AND created_at<? ORDER BY id",
            (code, iso(start), iso(end)),
        ).fetchall()
        groups: dict[str, list] = defaultdict(list)
        for m in found:
            groups[m["type"]].append(m)
        for kind, items in sorted(groups.items(), key=lambda g: -len(g[1]))[:MISTAKE_GROUPS]:
            sources = Counter(m["interference"] for m in items if m["interference"])
            mistakes.append(
                {
                    "type": kind,
                    "count": len(items),
                    "example": {"wrong": items[-1]["wrong"], "right": items[-1]["right"]},
                    "from": sources.most_common(1)[0][0] if sources else None,
                }
            )
    sessions = {"planned": 0, "done": 0, "by_kind": {}}
    if _has_table(conn, "plan_sessions"):
        for s in conn.execute(
            "SELECT kind, done_at FROM plan_sessions WHERE lang=? AND day>=? AND day<?",
            (code, start.date().isoformat(), end.date().isoformat()),
        ):
            sessions["planned"] += 1
            sessions["done"] += 1 if s["done_at"] else 0
            kind = sessions["by_kind"].setdefault(s["kind"], {"planned": 0, "done": 0})
            kind["planned"] += 1
            kind["done"] += 1 if s["done_at"] else 0
    taken_in = _input(conn, code, start, end)
    if not reviews and not mistakes and not sessions["planned"] and not any(taken_in.values()):
        return None
    return {
        "lang": code,
        "name": name(code),
        "minutes": int(ms / 60000 + 0.5),
        "days": len(days),
        "reviews": reviews,
        "new_words": new,
        "retention": round(passed / tests, 3) if tests else None,
        "memory_tests": tests,
        "slipped": [{"word": w, "times": n} for w, n in slipped.most_common(SLIPPED)],
        "mistakes": mistakes,
        "sessions": sessions,
        "input": taken_in,
    }


def _input(conn, code: str, start: datetime, end: datetime) -> dict:
    """What the learner read, heard and said this week: readings made (words, or characters in
    Japanese), listening sentences tried, conversation turns."""
    window = (code, iso(start), iso(end))
    texts = words = heard = turns = 0
    if _has_table(conn, "readings"):
        for r in conn.execute(
            "SELECT data FROM readings WHERE lang=? AND created_at>=? AND created_at<?", window
        ):
            text = json.loads(r["data"]).get("text", "")
            texts += 1
            words += (
                sum(1 for ch in text if ch.isalnum()) if code == "ja" else len(WORD.findall(text))
            )
    if _has_table(conn, "listening"):
        for r in conn.execute(
            "SELECT results FROM listening WHERE lang=? AND created_at>=? AND created_at<?", window
        ):
            heard += len(json.loads(r["results"] or "{}"))
    if _has_table(conn, "practice"):
        turns = conn.execute(
            "SELECT COUNT(*) FROM practice WHERE lang=? AND created_at>=? AND created_at<? "
            "AND kind IN ('conversation', 'conversation_free')",
            window,
        ).fetchone()[0]
    return {"texts": texts, "words": words, "listening": heard, "talk_turns": turns}


def input_text(code: str, taken_in: dict) -> str | None:
    parts = []
    if taken_in.get("texts"):
        unit = "characters" if code == "ja" else "words"
        parts.append(f"{taken_in['texts']} text(s) read (~{taken_in['words']} {unit})")
    if taken_in.get("listening"):
        parts.append(f"{taken_in['listening']} listening sentence(s)")
    if taken_in.get("talk_turns"):
        parts.append(f"{taken_in['talk_turns']} conversation turn(s)")
    return ", ".join(parts) or None


def _plan_changes(store: LanguageStore, week: date) -> list[dict]:
    """What the rebalance after this week changed (stamped during the following week)."""
    with store.connect() as conn:
        if not _has_table(conn, "study_plan"):
            return []
        row = conn.execute("SELECT changes FROM study_plan WHERE id=1").fetchone()
    if row is None:
        return []
    first, last = week + timedelta(days=7), week + timedelta(days=13)
    return [
        {**c, "name": name(c["lang"])} if c.get("lang") else c
        for c in json.loads(row["changes"] or "[]")
        if first.isoformat() <= str(c.get("at", "")) <= last.isoformat()
    ]


def facts(store: LanguageStore, week: date, tz) -> dict:
    start, end = week_bounds(week, tz)
    with store.connect() as conn:
        languages = [
            row
            for code in [p["lang"] for p in store.profiles()]
            if (row := _language_facts(conn, code, start, end, tz))
        ]
    return {
        "week": week.isoformat(),
        "end": (week + timedelta(days=6)).isoformat(),
        "languages": languages,
        "plan_changes": _plan_changes(store, week),
    }


def change_text(change: dict) -> str:
    who = change.get("name", "")
    kind = change.get("type")
    if kind == "moved":
        return (
            f"{who}: {change['count']} missed lesson(s) or test(s) moved to the next free session."
        )
    if kind == "missed":
        return f"{who}: {change['count']} planned session(s) were missed and not moved."
    if kind == "new_words":
        return (
            f"{who}: new words a day {change['from']} → {change['to']} "
            f"(memory at {round(change['retention'] * 100)}%)."
        )
    if kind == "on_track":
        return "The plan stayed as it was: everything was on track."
    return ""


def facts_note(data: dict) -> str:
    """A summary built from the facts alone."""
    if not data["languages"]:
        return "No study was recorded this week."
    lines = []
    for lang in data["languages"]:
        parts = (
            [f"{lang['minutes']} min over {lang['days']} day(s)", f"{lang['reviews']} reviews"]
            if lang["reviews"]
            else ["no reviews"]
        )
        if lang["new_words"]:
            parts.append(f"{lang['new_words']} new words")
        if lang["retention"] is not None:
            parts.append(
                f"memory {round(lang['retention'] * 100)}% of {lang['memory_tests']} tests"
            )
        if lang["sessions"]["planned"]:
            parts.append(
                f"{lang['sessions']['done']}/{lang['sessions']['planned']} plan sessions done"
            )
        line = f"{lang['name']}: " + ", ".join(parts) + "."
        if taken := input_text(lang["lang"], lang.get("input") or {}):
            line += f" Input: {taken}."
        if lang["slipped"]:
            line += " Slipped: " + ", ".join(s["word"] for s in lang["slipped"][:5]) + "."
        if lang["mistakes"]:
            top = lang["mistakes"][0]
            line += f" Most mistakes: {top['type'].replace('_', ' ')} ({top['count']})."
        lines.append(line)
    lines += [text for c in data["plan_changes"] if (text := change_text(c))]
    return "\n".join(lines)


def note_prompt(data: dict, fluent: list[str]) -> tuple[str, str]:
    system = (
        "You are the learner's language instructor writing their weekly review. Use ONLY the facts "
        "given: never invent numbers, words, mistakes or plans. Plain, warm, direct English; "
        "address the learner as you. 4 to 7 sentences in one or two short paragraphs, no lists, "
        "no headings. Say what went well, what slipped (name a few slipped words if there are "
        "any), the mistake pattern worth attention, how much reading, listening and conversation "
        "they took in (input you mostly understand builds the language; praise it, or suggest more "
        "if it was little), and what changes next week and why. End with "
        "one concrete thing to focus on next week."
    )
    prompt = (
        f"The learner speaks {', '.join(name(c) for c in fluent)} fluently.\n"
        f"Week {data['week']} to {data['end']}. Facts (JSON):\n"
        + json.dumps({k: data[k] for k in ("languages", "plan_changes")}, ensure_ascii=False)
    )
    return system, prompt


def cache_key(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def clean_note(text: str) -> str | None:
    text = re.sub(r"^\s*#+.*\n", "", text.strip())
    return text.strip()[:2500] or None


async def weekly_review(
    store: LanguageStore, tz_name: str | None = None, week: date | None = None
) -> dict:
    from deepglottt.language_learning import study_plan
    from deepglottt.language_learning.service import zone
    from deepglottt.language_learning.tutor import claude_complete

    tz = zone(tz_name)
    today = now_utc().astimezone(tz).date()
    week = _week_start(week) if week else default_week(today)
    study_plan.ensure_schema(store)
    study_plan.rebalance(store, tz_name)  # the look back that decides next week's changes
    ensure_schema(store)
    data = facts(store, week, tz)
    nav = {
        "previous": (week - timedelta(days=7)).isoformat(),
        "next": (week + timedelta(days=7)).isoformat()
        if week + timedelta(days=7) <= today
        else None,
        "current": week <= today < week + timedelta(days=7),
    }
    if not data["languages"]:
        return {**data, **nav, "note": None, "source": None}
    if nav["current"]:  # still going: the facts change with every review, so no written review yet
        return {**data, **nav, "note": facts_note(data), "source": "facts"}
    key = cache_key(data)
    with store.connect() as conn:
        saved = conn.execute(
            "SELECT key, note FROM weekly_reviews WHERE week=?", (data["week"],)
        ).fetchone()
    if saved and saved["key"] == key:
        return {**data, **nav, "note": saved["note"], "source": "claude"}
    fluent = store.learner().get("fluent") or ["en"]
    reply = await claude_complete(*note_prompt(data, fluent), model="sonnet")
    note = clean_note(reply) if reply else None
    if note:
        with store.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO weekly_reviews(week, key, note, created_at) VALUES (?,?,?,?)",
                (data["week"], key, note, iso(now_utc())),
            )
        return {**data, **nav, "note": note, "source": "claude"}
    if (
        saved
    ):  # the facts moved on (e.g. a late offline review) but Claude is away: keep the old note
        return {**data, **nav, "note": saved["note"], "source": "claude"}
    return {**data, **nav, "note": facts_note(data), "source": "facts"}
