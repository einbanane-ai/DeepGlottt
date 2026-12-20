"""Textbook progress on the dashboard (v1.4).

For each language being studied, the textbook in progress (the first, in upload order, with
lessons left): which book of the series it is, lessons done out of total, the lesson to do next
with its topic, the one after, and the last test score. A lesson is done when its exercises were
passed or a test on that lesson was passed.
"""

from __future__ import annotations

import json
import re
import sqlite3

from deepglottt.language_learning.store import LanguageStore

# Words that start the edition/publisher part of an uploaded file name.
TITLE_CUT = re.compile(
    r"\s(course and workbook|kurs- und arbeitsbuch|kursbuch|arbeitsbuch|lehrbuch|übungsbuch"
    r"|textbook|coursebook|workbook|student'?s book|podr[eę]?cznik|zeszyt|ćwiczeń|hybrid"
    r"|edition|ausgabe|wydanie)\b.*$",
    re.IGNORECASE,
)


def short_title(title: str) -> str:
    """'[Netzwerk neu] Netzwerk neu A1.1_ course and workbook - Hybrid…' → 'Netzwerk neu A1.1'."""
    text = re.sub(r"\[[^\]]*\]|\{[^}]*\}?|\([^)]*\)", " ", title)
    text = re.sub(r"\.(pdf|epub)$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*\d{5,}[-_ ]*", "", text)  # a shop's numeric id in front
    text = re.sub(r"[_]+|(?<=\w)-(?=\w)", " ", text)
    text = re.sub(r"\s+-\s.*$", "", text)
    text = TITLE_CUT.sub("", re.sub(r"\s+", " ", text).strip())
    text = re.sub(r"[\s,;:–-]+$", "", text).strip()
    return text or title.strip()


def topic(data: dict) -> str:
    """A lesson's topic in a line: its first grammar points, else its summary."""
    points = [str(g.get("point") or "").strip() for g in data.get("grammar") or []]
    points = [p for p in points if p][:2]
    if points:
        return "; ".join(points)
    summary = str(data.get("summary") or "").strip()
    return summary.split(". ")[0].rstrip(".")[:140]


def _passed_tests(conn: sqlite3.Connection, code: str) -> tuple[set[str], list[dict]]:
    """(lessons whose own test was passed, tests taken newest first)."""
    try:
        rows = conn.execute(
            "SELECT scope, lessons, last, passed_at, created_at FROM lesson_tests "
            "WHERE lang=? AND last IS NOT NULL ORDER BY created_at DESC",
            (code,),
        ).fetchall()
    except sqlite3.OperationalError:  # no test written yet: the table doesn't exist
        return set(), []
    passed: set[str] = set()
    taken = []
    for row in rows:
        lessons = [x.get("id") for x in json.loads(row["lessons"] or "[]")]
        if row["scope"] == "lesson" and row["passed_at"] and lessons:
            passed.add(lessons[-1])
        score = (json.loads(row["last"] or "{}") or {}).get("score")
        if score is not None:
            taken.append({"lessons": set(lessons), "score": score, "at": row["created_at"]})
    return passed, taken


def language_progress(store: LanguageStore, code: str) -> dict | None:
    with store.connect() as conn:
        courses = conn.execute(
            "SELECT id, title FROM courses WHERE lang=? AND status != 'error' ORDER BY created_at",
            (code,),
        ).fetchall()
        if not courses:
            return None
        passed_tests, taken = _passed_tests(conn, code)
        books = []
        for course in courses:
            lessons = conn.execute(
                "SELECT id, title, status, data, progress FROM lessons WHERE course_id=? "
                "ORDER BY position",
                (course["id"],),
            ).fetchall()
            books.append((course, lessons))

    def done(lesson) -> bool:
        progress = json.loads(lesson["progress"] or "{}") or {}
        return bool(progress.get("passed")) or lesson["id"] in passed_tests

    index = next(
        (i for i, (_, lessons) in enumerate(books) if not lessons or not all(map(done, lessons))),
        None,
    )
    finished = index is None
    course, lessons = books[-1 if finished else index]
    left = [lesson for lesson in lessons if not done(lesson)]
    ready = [lesson for lesson in left if lesson["status"] == "ready"]

    def brief(lesson) -> dict:
        return {
            "id": lesson["id"],
            "title": lesson["title"],
            "topic": topic(json.loads(lesson["data"] or "{}") or {}),
        }

    ids = {lesson["id"] for lesson in lessons}
    last = next((t for t in taken if t["lessons"] & ids), None)
    return {
        "lang": code,
        "course_id": course["id"],
        "title": short_title(course["title"]),
        "book": len(books) if finished else index + 1,
        "books": len(books),
        "total": len(lessons),
        "done": len(lessons) - len(left),
        "preparing": len(left) - len(ready),
        "finished": finished,
        "current": brief(ready[0]) if ready else None,
        "next": brief(ready[1]) if len(ready) > 1 else None,
        "last_test": {"score": last["score"], "at": last["at"]} if last else None,
    }


def textbook_progress(store: LanguageStore) -> dict:
    active = [p["lang"] for p in store.profiles() if p["active"]]
    rows = [row for code in active if (row := language_progress(store, code))]
    return {"textbooks": rows}
