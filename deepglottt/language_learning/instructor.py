"""Instructor mode: what one language does inside the study plan, and grammar drills.

The shared plan (``study_plan.py``) decides how many activity sessions each language gets
and on which days. This module writes their content: the instructor looks at everything
DeepGlottt knows about the learner in that language (level, skill self-ratings, the mistake
log, textbook lessons not yet passed) and picks one activity per session: a textbook lesson,
a conversation (Talk), a grammar drill, a graded reading or a lesson test. Sessions are
ticked off on their own as the learner studies.

Claude writes the activities when the Mac bridge is up; otherwise the local main model
does; and if neither answers, rules do, so a plan always comes out.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
import json
import logging
import math
import sqlite3
from typing import Any
from uuid import uuid4

from deepglottt.language_learning import ai_choice
from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.tutor import (
    PERSONAS,
    TOPICS,
    claude_complete,
    learner_summary,
    parse_json_object,
)

logger = logging.getLogger(__name__)

ACTIVITIES = ("lesson", "talk", "drill", "forms", "reading", "listening", "test")
INPUT_KINDS = ("reading", "listening")
CORE_SHARE = 1 / 3  # textbook lessons are the core: at least this share when no pace is set
INPUT_SHARE = (
    2 / 3
)  # input-first: at least this share of the free activities is reading or listening
KINDS = ("review", *ACTIVITIES)
REVIEW_MINUTES = 10
MAX_WEEKS = 8
CALENDAR_COLOR = {
    "de": "#d4a72c",
    "fr": "#4f7fd6",
    "pl": "#d9534f",
    "ja": "#c2477a",
    "nl": "#e8772e",
}
# Fallback grammar themes when the mistake log is still empty, by language.
STARTER_GRAMMAR = {
    "de": ["noun genders and articles", "the accusative case", "the dative case", "verb-second word order",
           "separable verbs", "the perfect tense with haben/sein", "subordinate clauses (dass, weil)"],
    "fr": ["gender and articles", "passé composé with avoir/être", "imparfait vs passé composé",
           "object pronouns (le, la, lui, y, en)", "the subjunctive after il faut que", "partitive articles"],
    "pl": ["noun genders", "the accusative case", "the locative case", "the genitive after negation",
           "verb aspect (perfective/imperfective)", "the instrumental case", "past tense endings"],
    "nl": ["de and het", "verb-second word order", "separable verbs", "the perfect tense with hebben/zijn",
           "subordinate clauses (dat, omdat)", "the word er", "diminutives (-je)"],
    "ja": ["particles は and が", "particles を, に and で", "masu-form verbs", "past tense (〜ました)",
           "て-form", "adjectives (い and な)", "counters"],
}  # fmt: skip

SCHEMA = """
-- Per-language plans from before the shared plan (v1.2); study_plan.py merges them once.
CREATE TABLE IF NOT EXISTS plans (
    lang TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    settings TEXT NOT NULL,         -- JSON: weeks, weekdays, minutes, time, focus, tz
    overview TEXT NOT NULL,
    weeks TEXT NOT NULL,            -- JSON: [{"week": 1, "goal": "..."}]
    source TEXT NOT NULL            -- claude | local | rules
);
CREATE TABLE IF NOT EXISTS plan_sessions (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    day TEXT NOT NULL,              -- YYYY-MM-DD in the learner's zone
    position INTEGER NOT NULL,      -- 0 = review, 1 = the day's activity
    week INTEGER NOT NULL,
    kind TEXT NOT NULL,             -- review | lesson | talk | drill | reading | test
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    minutes INTEGER NOT NULL,
    target TEXT,                    -- lesson id, talk topic/persona, drill grammar point, or
                                    -- for a test the last lesson it covers
    done_at TEXT,
    event_id TEXT,
    start_time TEXT                 -- HH:MM the session starts (sessions of one day run back to back)
);
CREATE INDEX IF NOT EXISTS plan_sessions_lang_day ON plan_sessions(lang, day, position);
CREATE TABLE IF NOT EXISTS drills (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    topic TEXT NOT NULL,
    session_id TEXT,
    exercises TEXT NOT NULL,        -- JSON, same shape as textbook lesson exercises
    source TEXT NOT NULL,
    best REAL,
    passed_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS drills_lang ON drills(lang, created_at);
"""


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)
        columns = {r[1] for r in conn.execute("PRAGMA table_info(plan_sessions)")}
        if "start_time" not in columns:  # databases from before the shared plan
            conn.execute("ALTER TABLE plan_sessions ADD COLUMN start_time TEXT")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _zone(tz: str | None):
    from deepglottt.language_learning.service import zone

    return zone(tz)


# ---------- what the instructor knows ----------


def _lesson_rows(store: LanguageStore, code: str, passed: bool, limit: int) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.id, l.title, l.data FROM lessons l JOIN courses c ON c.id=l.course_id "
            "WHERE c.lang=? AND l.status='ready' "
            "AND COALESCE(json_extract(l.progress, '$.passed'), 0) = ? "
            + (
                "ORDER BY c.created_at DESC, l.position DESC LIMIT ?"
                if passed
                else "ORDER BY c.created_at, l.position LIMIT ?"
            ),
            (code, int(passed), limit),
        ).fetchall()
    lessons = []
    for row in rows:
        data = json.loads(row["data"] or "{}")
        lessons.append(
            {
                "id": row["id"],
                "title": data.get("title") or row["title"],
                # What the lesson teaches, so the plan can build the other days around it.
                "grammar": [g["point"] for g in data.get("grammar") or [] if g.get("point")][:4],
                "words": [v["word"] for v in data.get("vocabulary") or [] if v.get("word")][:6],
            }
        )
    return lessons[::-1] if passed else lessons


def open_lessons(store: LanguageStore, code: str, limit: int = 12) -> list[dict]:
    """Ready textbook lessons not passed yet, in book order."""
    return _lesson_rows(store, code, False, limit)


def passed_lessons(store: LanguageStore, code: str, limit: int = 6) -> list[dict]:
    """The most recent lessons already passed, in book order: material for review tests."""
    return _lesson_rows(store, code, True, limit)


def describe_lesson(lesson: dict) -> str:
    parts = []
    if lesson.get("grammar"):
        parts.append("grammar: " + ", ".join(lesson["grammar"]))
    if lesson.get("words"):
        parts.append("words: " + ", ".join(lesson["words"]))
    return f"{lesson['id']} = {lesson['title']}" + (f" ({'; '.join(parts)})" if parts else "")


def weak_points(store: LanguageStore, code: str) -> list[str]:
    """Mistake types with examples, most frequent first: what drills should target."""
    counts = store.mistake_counts(code)["by_type"]
    examples: dict[str, list[str]] = {}
    for item in store.mistakes(code, 60):
        bucket = examples.setdefault(item["type"], [])
        if len(bucket) < 2:
            bucket.append(f"{item['wrong']} → {item['right']}")
    return [
        f"{kind.replace('_', ' ')} ({n}×: {'; '.join(examples.get(kind, []))})"
        for kind, n in list(counts.items())[:5]
    ]


def study_days(start: date, weeks: int, weekdays: list[int]) -> list[tuple[int, date]]:
    """(week number, day) for each chosen weekday (0 = Monday) over the next `weeks` weeks."""
    days = []
    for offset in range(weeks * 7):
        day = start + timedelta(days=offset)
        if day.weekday() in weekdays:
            days.append((offset // 7 + 1, day))
    return days


# ---------- writing the plan ----------


def plan_prompt(
    store: LanguageStore,
    code: str,
    settings: dict,
    slots: int,
    lessons: list[dict],
    done: list[dict] | None = None,
    *,
    activity_minutes: int | None = None,
    lessons_wanted: int | None = None,
    others: list[str] | None = None,
    input_first: bool = False,
) -> tuple[str, str]:
    done = done or []
    lang = require_language(code)
    profile = store.profile(code)
    weak = weak_points(store, code)
    if activity_minutes is None:
        activity_minutes = max(10, settings.get("minutes", 30) - REVIEW_MINUTES)
    system = (
        f"You are an experienced {lang.name} instructor planning one learner's study. "
        "Be concrete and realistic. Reply with JSON only."
    )
    personas = ", ".join(f"{p['id']} ({p['role']})" for p in PERSONAS.get(code, []))
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {profile['level']}.\n"
        + (f"Recurring mistakes: {'; '.join(weak)}.\n" if weak else "No mistakes logged yet.\n")
        + (
            "Textbook lessons already passed (most recent last): "
            + "; ".join(describe_lesson(x) for x in done)
            + ".\n"
            if done
            else ""
        )
        + (
            "Textbook lessons not yet passed, in order: "
            + "; ".join(describe_lesson(x) for x in lessons)
            + ".\n"
            if lessons
            else ("" if done else "No textbook uploaded.\n")
        )
        + (
            f"The learner's focus for {lang.name}: {settings['focus']}.\n"
            if settings.get("focus")
            else ""
        )
        + (
            f"The learner also studies {', '.join(others)}; those have their own sessions, so plan "
            f"only {lang.name} here.\n"
            if others
            else ""
        )
        + f"\nPlan {settings['weeks']} week(s) with {slots} {lang.name} study days. Every study day already "
        f"has a flashcard review; you choose ONE {activity_minutes}-minute activity per day:\n"
        "- lesson: work through the next textbook lesson (use the lesson ids above, in order, once each)\n"
        f"- talk: a conversation; topic is one of {', '.join(TOPICS)}"
        + (f", or a role-play partner: {personas}" if personas else "")
        + "\n- drill: grammar exercises on one point (target the recurring mistakes first)\n"
        + _forms_line(store, code)
        + f"- reading: a short graded text built from words they know; target is a topic ({', '.join(TOPICS)}), "
        "or series for the next part of an ongoing story\n"
        + "- listening: a listening set at their level (target: empty)\n"
        + (
            "- test: a test on the textbook lessons so far, written from their content; target is the id "
            "of the last lesson it covers (a lesson that comes before the test in this plan, or one "
            "already passed)\n"
            if lessons or done
            else ""
        )
        + (
            "Input first: at least two thirds of the non-lesson days are reading or listening (story "
            "series welcome); talks and drills share the rest.\n"
            if input_first
            else "Mix the activities so speaking, reading and grammar all get time; follow the learner's weak skills.\n"
        )
        + (
            f"Schedule exactly {lessons_wanted} lesson day(s), spread out (the learner's textbook pace).\n"
            if lessons_wanted is not None and lessons
            else ""
        )
        + (
            "The textbook lessons are the core of this plan and everything else supports them. "
            "Build the days after a lesson around it: drills on its grammar points, talks and readings "
            "on its topic and words. After every two or three lesson days, add a test covering the "
            "lessons so far.\n"
            if lessons or done
            else ""
        )
        + "Return JSON with exactly these keys:\n"
        '{"overview": "<two sentences in English: what this plan gets the learner to>",\n'
        ' "weeks": [{"week": 1, "goal": "<one sentence>"}],\n'
        ' "days": [{"day": 1, "kind": "lesson|talk|drill|forms|reading|listening|test", "title": "<short English title>", '
        '"detail": "<one sentence: what to do and why>", "target": "<lesson id, topic or persona id, '
        'the grammar point, or for a test the last lesson id>"}]}\n'
        f'"days" has exactly {slots} items, day 1 to {slots}.'
    )
    return system, prompt


def suggested_paradigms(store: LanguageStore, code: str) -> list[tuple[str, str]]:
    """(key, name) of the forms practice at the learner's level, the least practised first."""
    from deepglottt.language_learning import inflection

    try:
        found = inflection.overview(store, code)["paradigms"]
    except Exception:
        logger.debug("forms overview failed", exc_info=True)
        return []
    found = [p for p in found if p["suggested"]]
    found.sort(key=lambda p: (p["best"] is not None and p["best"] >= 0.9, p["sets"]))
    return [(p["key"], p["name"]) for p in found]


def store_free_paradigms(code: str) -> list[str]:
    from deepglottt.language_learning.inflection import PARADIGMS

    return [p.key for p in PARADIGMS.get(code, ())]


def forms_target(keys: list[str], target: str) -> str:
    """A planned forms session's paradigm: the one named, or the language's first."""
    if target in keys:
        return target
    return keys[0] if keys else ""


def _forms_line(store: LanguageStore, code: str) -> str:
    found = suggested_paradigms(store, code)
    if not found:
        return ""
    names = ", ".join(f"{key} ({name})" for key, name in found)
    return f"- forms: conjugation or declension practice from the word tables; target is one of: {names}\n"


def rules_plan(
    store: LanguageStore,
    code: str,
    settings: dict,
    slots: int,
    lessons: list[dict],
    done: list[dict] | None = None,
) -> dict:
    """A sensible plan without any model: lessons first, then rotate talk and drills; drills
    follow the latest lesson's grammar, and a test comes after every two lessons."""
    lang = require_language(code)
    counts = store.mistake_counts(code)["by_type"]
    grammar = [k.replace("_", " ") for k in counts] or STARTER_GRAMMAR.get(code, ["core grammar"])
    topics = [t for t in TOPICS if t != "free"]
    pending = list(lessons)
    latest = (done or [None])[-1]  # the most recent lesson covered so far
    since_test = 0
    forms = suggested_paradigms(store, code)
    drills_made = 0
    days = []
    for index in range(slots):
        turn = index % 4
        if turn == 3:
            topic = topics[(index // 4) % len(topics)]
            days.append({"kind": "reading", "title": f"Read: {TOPICS[topic]}", "target": topic,
                         "detail": "A short text at your level; tap new words, then answer the questions."})  # fmt: skip
        elif turn == 0 and pending:
            lesson = pending.pop(0)
            latest, since_test = lesson, since_test + 1
            days.append({"kind": "lesson", "title": lesson["title"], "target": lesson["id"],
                         "detail": "Read the lesson, then do its exercises until you pass."})  # fmt: skip
        elif turn == 1 or (turn == 0 and not pending and index % 2):
            topic = topics[index % len(topics)]
            days.append({"kind": "talk", "title": f"Talk about {TOPICS[topic]}", "target": topic,
                         "detail": f"Hold a short conversation in {lang.name}; read the corrections."})  # fmt: skip
        elif latest and (since_test >= 2 or (not pending and index % 8 == 2)):
            since_test = 0
            days.append({"kind": "test", "title": f"Test: lessons up to {latest['title']}", "target": latest["id"],
                         "detail": "A test on what the lessons so far teach; aim for 80%."})  # fmt: skip
        elif forms and drills_made % 2 == 1:
            drills_made += 1
            key, name = forms[(drills_made // 2) % len(forms)]
            days.append({"kind": "forms", "title": f"Forms: {name}", "target": key,
                         "detail": "Ten forms from your own words; look at the whole table when one slips."})  # fmt: skip
        else:
            drills_made += 1
            points = [*(latest or {}).get("grammar", []), *grammar]
            point = points[(index // 4) % len(points)]
            days.append({"kind": "drill", "title": f"Drill: {point}", "target": point,
                         "detail": "Six exercises on this point; repeat until you pass."})  # fmt: skip
    weeks = max(1, settings["weeks"])
    return {
        "overview": f"A steady {lang.name} routine: daily review plus lessons, conversation and grammar drills.",
        "weeks": [
            {"week": w, "goal": "Keep the streak and finish every session."}
            for w in range(1, weeks + 1)
        ],
        "days": days,
    }


def clean_days(
    data: dict, slots: int, lessons: list[dict], code: str, done: list[dict] | None = None
) -> list[dict] | None:
    lesson_ids = {x["id"]: x["title"] for x in lessons}
    passed_ids = {x["id"] for x in done or []}
    persona_ids = {p["id"] for p in PERSONAS.get(code, [])}
    days = []
    used_lessons: set[str] = set()
    for item in data.get("days") or []:
        if not isinstance(item, dict) or item.get("kind") not in ACTIVITIES:
            continue
        target = str(item.get("target") or "").strip()[:200]
        if item["kind"] == "lesson":
            if target not in lesson_ids or target in used_lessons:
                continue  # an invented or repeated lesson: leave the slot for another activity
            used_lessons.add(target)
        if item["kind"] == "test" and target not in used_lessons and target not in passed_ids:
            continue  # a test on a lesson the learner hasn't reached by then
        if item["kind"] == "talk" and target not in TOPICS and target not in persona_ids:
            target = "free"
        if item["kind"] == "reading" and target not in TOPICS and target != "series":
            target = "daily"
        if item["kind"] == "listening":
            target = ""
        if item["kind"] == "drill" and not target:
            continue
        if item["kind"] == "forms":
            target = forms_target(store_free_paradigms(code), target)
            if not target:
                continue
        days.append(
            {
                "kind": item["kind"],
                "title": str(item.get("title") or "").strip()[:120] or item["kind"].title(),
                "detail": str(item.get("detail") or "").strip()[:400],
                "target": target,
            }
        )
    return days[:slots] if len(days) >= max(1, slots // 2) else None


MAINTAIN_KINDS = ("talk", "reading")


def maintain_plan(code: str, slots: int) -> list[dict]:
    """A language kept up without new material: conversations and readings in turn."""
    lang = require_language(code)
    topics = [t for t in TOPICS if t != "free"]
    days = []
    for index in range(slots):
        topic = topics[(index // 2) % len(topics)]
        if index % 2 == 0:
            days.append({"kind": "talk", "title": f"Talk about {TOPICS[topic]}", "target": topic,
                         "detail": f"Keep your {lang.name} going: a short conversation, then read the corrections."})  # fmt: skip
        else:
            days.append({"kind": "reading", "title": f"Read: {TOPICS[topic]}", "target": topic,
                         "detail": "A short text at your level; tap new words, then answer the questions."})  # fmt: skip
    return days


def tilt_to_input(days: list[dict]) -> list[dict]:
    """Input first: turn talks and drills into readings and listening until at least
    INPUT_SHARE of the free days (not lessons, tests or mocks) are input. Added sessions rotate
    reading on the talk's topic, the next part of a story series, and listening."""
    days = [dict(d) for d in days]
    free = [i for i, d in enumerate(days) if d["kind"] in ("talk", "drill", "forms", *INPUT_KINDS)]
    have = sum(1 for i in free if days[i]["kind"] in INPUT_KINDS)
    need = math.ceil(len(free) * INPUT_SHARE - 1e-9) - have
    # Drills go first, then talks; the first of each stays so both still appear.
    drills = [i for i in free if days[i]["kind"] in ("drill", "forms")]
    talks = [i for i in free if days[i]["kind"] == "talk"]
    for n, i in enumerate((drills[1:] + talks[1:])[: max(0, need)]):
        topic = (
            days[i]["target"]
            if days[i]["kind"] == "talk" and days[i]["target"] in TOPICS
            else "daily"
        )
        if n % 3 == 2:
            days[i] = {"kind": "listening", "title": "Listening", "target": "",
                       "detail": "A listening set at your level: listen first, then check what you understood."}  # fmt: skip
        elif n % 3 == 1:
            days[i] = {"kind": "reading", "title": "Read: the next part of your story", "target": "series",
                       "detail": "The same characters and setting as last time, so the words come back."}  # fmt: skip
        else:
            days[i] = {"kind": "reading", "title": f"Read: {TOPICS[topic]}", "target": topic,
                       "detail": "A text at your level; tap the words that slipped, then answer the questions."}  # fmt: skip
    return days


def fit_lessons(
    days: list[dict], lessons: list[dict], done: list[dict], wanted: int | None, code: str
) -> list[dict]:
    """Make the plan hold `wanted` lesson days (None: keep what was written), lessons in book
    order, and every test after a lesson it can cover."""
    days = [dict(d) for d in days]
    if wanted is not None:
        wanted = max(0, min(wanted, len(lessons)))
        slots = [i for i, d in enumerate(days) if d["kind"] == "lesson"]
        for i in slots[wanted:]:  # too many: the extra ones become drills
            days[i] = {"kind": "drill", "title": "", "detail": "", "target": ""}
        missing = wanted - min(len(slots), wanted)
        if missing:
            free = [i for i, d in enumerate(days) if d["kind"] in ("talk", "reading", "drill")]
            chosen: list[int] = []
            for k in range(missing):  # spread the added lessons over the plan
                aim = (k + 0.5) * len(days) / missing
                pick = min(
                    (i for i in free if i not in chosen), key=lambda i: abs(i - aim), default=None
                )
                if pick is None:
                    break
                chosen.append(pick)
            for i in chosen:
                days[i] = {"kind": "lesson", "title": "", "detail": "", "target": ""}
    # Lessons in book order; tests cover the latest lesson before them.
    pending = list(lessons)
    latest = done[-1] if done else None
    grammar = STARTER_GRAMMAR.get(code, ["core grammar"])
    drills = 0  # drills since the latest lesson: they work through its grammar first
    for day in days:
        if day["kind"] == "lesson":
            if not pending:
                day.update(kind="drill", title="", detail="", target="")
            else:
                lesson = pending.pop(0)
                latest, drills = lesson, 0
                if day.get("target") != lesson["id"] or not day.get("title"):
                    day.update(title=lesson["title"], target=lesson["id"],
                               detail=day.get("detail") or "Read the lesson, then do its exercises until you pass.")  # fmt: skip
        elif day["kind"] == "test":
            if latest is None:
                day.update(kind="drill", title="", detail="", target="")
            else:
                day.update(target=latest["id"], title=f"Test: lessons up to {latest['title']}",
                           detail=day.get("detail") or "A test on what the lessons so far teach; aim for 80%.")  # fmt: skip
        if day["kind"] == "drill" and not day.get("target"):
            points = [*(latest or {}).get("grammar", []), *grammar]
            point = points[drills % len(points)]
            drills += 1
            day.update(title=f"Drill: {point}", target=point,
                       detail="Six exercises on this point; repeat until you pass.")  # fmt: skip
    return days


async def write_plan(
    store: LanguageStore,
    code: str,
    settings: dict,
    slots: int,
    *,
    activity_minutes: int | None = None,
    maintain: bool = False,
    fast_track: bool = False,
    input_first: bool = False,
    lessons_wanted: int | None = None,
    others: list[str] | None = None,
) -> tuple[dict, str]:
    """The activities for `slots` sessions of one language, in order, and who wrote them."""
    from deepglottt.services.llm import complete

    if maintain:
        return {"overview": "", "weeks": [], "days": maintain_plan(code, slots)}, "rules"
    if fast_track:  # back into a dormant language: no textbook lessons, advanced practice
        from deepglottt.language_learning.refresh import plan as fast_plan

        return {"overview": "", "weeks": [], "days": fast_plan(code, slots)}, "rules"
    lessons = open_lessons(store, code, max(12, min(lessons_wanted or 0, 24)))
    done = passed_lessons(store, code)
    system, prompt = plan_prompt(
        store, code, settings, slots, lessons, done,
        activity_minutes=activity_minutes, lessons_wanted=lessons_wanted, others=others,
        input_first=input_first,
    )  # fmt: skip
    reply = await claude_complete(system, prompt)
    source = "claude"
    data = parse_json_object(reply) if reply else None
    if data is None and not ai_choice.is_off(store):
        source = "local"
        try:
            raw = await complete(
                prompt=prompt,
                system_prompt=system,
                temperature=0.4,
                max_tokens=2500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            data = parse_json_object(raw)
        except Exception:
            logger.warning("local model could not write a plan", exc_info=True)
            data = None
    days = clean_days(data, slots, lessons, code, done) if data else None
    if days is None:
        data, source = rules_plan(store, code, settings, slots, lessons, done), "rules"
        days = data["days"]
    # Pad a short model plan with rule-based days so every study day has an activity.
    if len(days) < slots:
        extra = rules_plan(store, code, settings, slots, [])["days"]
        days = days + extra[len(days) : slots]
    if lessons_wanted is None and lessons and not maintain:
        written = sum(1 for d in days if d["kind"] == "lesson")
        lessons_wanted = max(written, math.ceil(len(days) * CORE_SHARE))
    days = fit_lessons(days, lessons, done, lessons_wanted, code)
    if input_first:
        days = tilt_to_input(days)
    weeks = [
        {"week": i + 1, "goal": str(w.get("goal") or "").strip()[:300]}
        for i, w in enumerate(data.get("weeks") or [])
        if isinstance(w, dict)
    ][: settings["weeks"]]
    return {
        "overview": str(data.get("overview") or "").strip()[:600],
        "weeks": weeks,
        "days": days,
    }, source


# ---------- links, calendar ----------


def session_link(code: str, kind: str, target: str | None, session_id: str) -> str:
    base = f"/languages/{code}"
    if kind == "review":
        return f"{base}?tab=review"
    if kind == "lesson":
        return f"{base}?tab=course&lesson={target or ''}"
    if kind == "talk":
        return f"{base}?tab=talk&topic={target or 'free'}"
    if kind == "reading":
        return f"{base}?tab=read&reading={session_id}"
    if kind == "test":
        return f"{base}?tab=tests&test={session_id}"
    if kind == "listening":
        return f"{base}?tab=listen"
    if kind == "forms":
        return f"{base}?tab=forms&paradigm={target or ''}"
    if kind == "mock":
        from deepglottt.language_learning.exams import LANGUAGE, LISTENING, READING, section

        found = section(target)
        skill = found[1]["skill"] if found else READING
        if skill == LISTENING:
            return f"{base}?tab=listen"
        if skill not in (READING, LANGUAGE):
            return f"{base}?tab=talk&topic=exam:{target}"
        return f"{base}?tab=plan&drill={session_id}"
    return f"{base}?tab=plan&drill={session_id}"


def _delete_events(event_ids: list[str]) -> None:
    if not event_ids:
        return
    try:
        from deepglottt.services.calendar.store import get_calendar_store

        cal = get_calendar_store()
        for event_id in event_ids:
            try:
                cal.delete(event_id)
            except Exception:
                logger.debug("plan event %s already gone", event_id, exc_info=True)
    except Exception:
        logger.warning("calendar unavailable; plan events not removed", exc_info=True)


def _mark_event(event_id: str | None, done: bool) -> None:
    if not event_id:
        return
    try:
        from deepglottt.services.calendar.models import EventPatch, EventPatchRequest
        from deepglottt.services.calendar.store import get_calendar_store

        cal = get_calendar_store()
        _calendars, events = cal.export()
        event = next((e for e in events if e.id == event_id), None)
        if event is None:
            return
        title = event.title.removeprefix("✓ ")
        cal.update(
            event_id, EventPatchRequest(changes=EventPatch(title=f"✓ {title}" if done else title))
        )
    except Exception:
        logger.debug("could not mark plan event %s", event_id, exc_info=True)


# ---------- progress ----------


def _local_day(stamp: str, tz) -> str:
    return datetime.fromisoformat(stamp).astimezone(tz).date().isoformat()


def _reviews_cleared(store: LanguageStore, code: str, tz_name: str | None) -> bool:
    """Whether the learner studied words today and has none left: a small pile is a whole review."""
    from deepglottt.language_learning import service

    now, tz = datetime.now(UTC), service.zone(tz_name)
    counts = service.language_summary(store, code, now, tz)["counts"]
    studied = counts["reviews_today"] or counts["new_today"]
    return bool(studied) and not counts["due"] and not counts["new_available"]


def refresh_done(store: LanguageStore, code: str, tz_name: str | None) -> None:
    """Tick off sessions the learner has done: reviews that day, a passed lesson, a talk, a passed
    drill, reading or test."""
    tz = _zone(tz_name)
    today = datetime.now(tz).date().isoformat()
    with store.connect() as conn:
        open_rows = conn.execute(
            "SELECT * FROM plan_sessions WHERE lang=? AND done_at IS NULL AND day<=?", (code, today)
        ).fetchall()
        if not open_rows:
            return
        first_day = min(r["day"] for r in open_rows)
        since = (
            datetime.combine(date.fromisoformat(first_day), time(0), tz).astimezone(UTC).isoformat()
        )
        reviews = conn.execute(
            "SELECT reviewed_at FROM reviews WHERE lang=? AND reviewed_at>=?", (code, since)
        ).fetchall()
        talks = conn.execute(
            "SELECT created_at FROM practice WHERE lang=? "
            "AND kind IN ('conversation', 'conversation_free') AND created_at>=?",
            (code, since),
        ).fetchall()
        drills = conn.execute(
            "SELECT session_id, passed_at FROM drills WHERE lang=? AND passed_at IS NOT NULL",
            (code,),
        ).fetchall()
        try:
            listened = conn.execute(
                "SELECT created_at FROM listening WHERE lang=? AND created_at>=? "
                "AND results IS NOT NULL AND results != '{}'",
                (code, since),
            ).fetchall()
        except sqlite3.OperationalError:  # no listening set made yet
            listened = []
        formed = conn.execute(
            "SELECT created_at, json_extract(result, '$.paradigm') AS paradigm FROM practice "
            "WHERE lang=? AND kind='forms' AND created_at>=?",
            (code, since),
        ).fetchall()
        try:
            readings = conn.execute(
                "SELECT session_id FROM readings WHERE lang=? AND passed_at IS NOT NULL", (code,)
            ).fetchall()
        except sqlite3.OperationalError:  # no reading made yet: the table doesn't exist
            readings = []
        try:
            tests = conn.execute(
                "SELECT session_id FROM lesson_tests WHERE lang=? AND passed_at IS NOT NULL",
                (code,),
            ).fetchall()
        except sqlite3.OperationalError:  # no test written yet
            tests = []
        passed_lessons = {
            r["id"]
            for r in conn.execute(
                "SELECT l.id FROM lessons l JOIN courses c ON c.id=l.course_id "
                "WHERE c.lang=? AND json_extract(l.progress, '$.passed')",
                (code,),
            ).fetchall()
        }
    cleared = any(r["kind"] == "review" and r["day"] == today for r in open_rows) and (
        _reviews_cleared(store, code, tz_name)
    )
    review_days: dict[str, int] = {}
    for r in reviews:
        key = _local_day(r["reviewed_at"], tz)
        review_days[key] = review_days.get(key, 0) + 1
    talk_days = {_local_day(r["created_at"], tz) for r in talks}
    drill_sessions = {r["session_id"] for r in drills if r["session_id"]}
    reading_sessions = {r["session_id"] for r in readings if r["session_id"]}
    test_sessions = {r["session_id"] for r in tests if r["session_id"]}
    listen_days = {_local_day(r["created_at"], tz) for r in listened}
    form_days = {(_local_day(r["created_at"], tz), r["paradigm"]) for r in formed}
    done = []
    for row in open_rows:
        kind, day = row["kind"], row["day"]
        finished = (
            (kind == "review" and (review_days.get(day, 0) >= 10 or (cleared and day == today)))
            or (kind == "lesson" and row["target"] in passed_lessons)
            or (kind == "talk" and day in talk_days)
            or (kind == "drill" and row["id"] in drill_sessions)
            or (kind == "reading" and row["id"] in reading_sessions)
            or (kind == "test" and row["id"] in test_sessions)
            or (kind == "mock" and _mock_done(row, drill_sessions, talk_days, listen_days))
            or (kind == "listening" and row["day"] in listen_days)
            or (kind == "forms" and (day, row["target"]) in form_days)
        )
        if finished:
            done.append(row)
    if done:
        with store.connect() as conn:
            conn.executemany(
                "UPDATE plan_sessions SET done_at=? WHERE id=?", [(_now(), r["id"]) for r in done]
            )
        for row in done:
            _mark_event(row["event_id"], True)


def _mock_done(row, drill_sessions: set, talk_days: set, listen_days: set) -> bool:
    from deepglottt.language_learning.exams import LANGUAGE, LISTENING, READING, section

    found = section(row["target"])
    skill = found[1]["skill"] if found else READING
    if skill in (READING, LANGUAGE):
        return row["id"] in drill_sessions
    if skill == LISTENING:
        return row["day"] in listen_days
    return row["day"] in talk_days


def set_done(store: LanguageStore, session_id: str, done: bool) -> dict | None:
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM plan_sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE plan_sessions SET done_at=? WHERE id=?", (_now() if done else None, session_id)
        )
    _mark_event(row["event_id"], done)
    return {"id": session_id, "done": done}


def session_dict(row) -> dict:
    return {
        "id": row["id"],
        "lang": row["lang"],
        "day": row["day"],
        "week": row["week"],
        "kind": row["kind"],
        "title": row["title"],
        "detail": row["detail"],
        "minutes": row["minutes"],
        "start": row["start_time"] if "start_time" in row.keys() else None,
        "target": row["target"],
        "done": row["done_at"] is not None,
        "link": session_link(row["lang"], row["kind"], row["target"], row["id"]),
        "on_calendar": row["event_id"] is not None,
    }


# ---------- grammar drills ----------


def drill_prompt(store: LanguageStore, code: str, topic: str, extra: str = "") -> tuple[str, str]:
    lang = require_language(code)
    profile = store.profile(code)
    examples = [
        f"{m['wrong']} → {m['right']} ({m['why']})"
        for m in store.mistakes(code, 40)
        if topic.replace(" ", "_") in m["type"] or topic in m["why"]
    ][:4]
    system = (
        f"You are a {lang.name} grammar teacher writing a short drill. Every answer must be correct "
        "and unambiguous. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {profile['level']}.\n"
        f"Grammar point: {topic}.\n"
        + (f"Their own mistakes on it: {'; '.join(examples)}.\n" if examples and not extra else "")
        + extra
        + "Write 6 exercises at their level, mostly with everyday words. Return JSON:\n"
        '{"exercises": [\n'
        '  {"type": "choice", "prompt": "<sentence with ___ or a question>", "choices": ["a", "b", "c", "d"], '
        '"answer": "<one of the choices>"},\n'
        '  {"type": "fill", "prompt": "<sentence with ___ (base form in brackets if needed)>", '
        '"answer": "<the missing word or words>"},\n'
        f'  {{"type": "translate", "prompt": "<English sentence>", "answer": "<{lang.name} translation>"}}]}}\n'
        "Exactly 2 of each type."
    )
    return system, prompt


async def make_drill(
    store: LanguageStore,
    code: str,
    topic: str | None = None,
    session_id: str | None = None,
    mixup: str | None = None,
) -> dict:
    from deepglottt.language_learning.courses import clean_lesson
    from deepglottt.services.llm import complete

    ensure_schema(store)
    require_language(code)
    session = None
    if session_id:
        with store.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM drills WHERE session_id=? ORDER BY created_at DESC LIMIT 1",
                (session_id,),
            ).fetchone()
            session = conn.execute(
                "SELECT kind, target FROM plan_sessions WHERE id=?", (session_id,)
            ).fetchone()
        if existing:
            return drill_dict(existing)
        topic = topic or (session["target"] if session else None)
    if not topic:
        counts = store.mistake_counts(code)["by_type"]
        topic = (
            next(iter(counts), "").replace("_", " ")
            or STARTER_GRAMMAR.get(code, ["core grammar"])[0]
        )
    extra = ""
    if mixup:
        from deepglottt.language_learning.mixups import drill_brief

        topic, extra = drill_brief(store, code, mixup.strip()[:40])
    mock = None
    if session and session["kind"] == "mock":
        from deepglottt.language_learning.exams import mock_prompt, section

        mock = section(session["target"])
    if topic == "hunt":
        from deepglottt.language_learning.refresh import hunt_prompt

        topic = "Error hunt"
        system, prompt = hunt_prompt(store, code, learner_summary(store))
    elif mock:
        exam, part = mock
        topic = f"Mock {exam['name'].split(':')[0]}: {part['name']}"
        system, prompt = mock_prompt(
            store.profile(code)["level"], require_language(code).name, exam, part,
            learner_summary(store),
        )  # fmt: skip
    else:
        topic = topic.strip()[:200]
        system, prompt = drill_prompt(store, code, topic, extra)
    reply = await claude_complete(system, prompt)
    source = "claude"
    data = parse_json_object(reply) if reply else None
    if data is None:
        source = "local"
        try:
            raw = await complete(
                prompt=prompt,
                system_prompt=system,
                temperature=0.3,
                max_tokens=1500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            data = parse_json_object(raw)
        except Exception:
            logger.warning("local model could not write a drill", exc_info=True)
            data = None
    exercises = clean_lesson(data or {}, topic)["exercises"]
    if len(exercises) < 3:
        raise ValueError("The drill could not be written. Try again.")
    drill_id = uuid4().hex[:12]
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO drills(id, lang, topic, session_id, exercises, source, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                drill_id,
                code,
                topic,
                session_id,
                json.dumps(exercises, ensure_ascii=False),
                source,
                _now(),
            ),
        )
        row = conn.execute("SELECT * FROM drills WHERE id=?", (drill_id,)).fetchone()
    return drill_dict(row)


def drill_dict(row) -> dict:
    return {
        "id": row["id"],
        "lang": row["lang"],
        "topic": row["topic"],
        "session_id": row["session_id"],
        "exercises": json.loads(row["exercises"]),
        "source": row["source"],
        "best": row["best"],
        "passed": row["passed_at"] is not None,
        "created_at": row["created_at"],
    }


def get_drill(store: LanguageStore, drill_id: str) -> dict | None:
    ensure_schema(store)
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM drills WHERE id=?", (drill_id,)).fetchone()
    return drill_dict(row) if row else None


def recent_drills(store: LanguageStore, code: str, limit: int = 10) -> list[dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM drills WHERE lang=? ORDER BY created_at DESC LIMIT ?", (code, limit)
        ).fetchall()
    return [drill_dict(r) for r in rows]


def check_drill(store: LanguageStore, drill_id: str, answers: list[dict[str, Any]]) -> dict | None:
    from deepglottt.language_learning.courses import score_exercises

    drill = get_drill(store, drill_id)
    if drill is None:
        return None
    result = score_exercises({"data": {"exercises": drill["exercises"]}}, answers)
    best = max(result["score"], drill["best"] or 0.0)
    with store.connect() as conn:
        conn.execute(
            "UPDATE drills SET best=?, passed_at=COALESCE(passed_at, ?) WHERE id=?",
            (best, _now() if result["passed"] else None, drill_id),
        )
    return {**result, "best": best}
