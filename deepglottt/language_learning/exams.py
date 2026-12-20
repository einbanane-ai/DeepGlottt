"""Exam goals (v1.4): the exams a learner can aim for, and mock sections in their format.

A study-plan language can carry an exam goal (exam + date). The plan then works back from the
date: without a textbook target of its own, it aims to finish the last textbook at or below the
exam's level ``MOCK_WEEKS`` before the exam, and in those final weeks its talks, readings and
drills become mock sections. Reading and language sections are written as scored drills,
listening goes to the Listen tab, and writing and speaking become a Talk with an examiner who
sets the section's task.
"""

from __future__ import annotations

from datetime import date, timedelta
import re

from deepglottt.language_learning.grammar_check import LEVEL_ORDER

MOCK_WEEKS = 4

READING, LISTENING, WRITING, SPEAKING, LANGUAGE = (
    "reading", "listening", "writing", "speaking", "language",
)  # fmt: skip

GOETHE = [
    ("lesen", "Lesen", READING, "short texts (notices, emails, ads, articles) with true/false, "
     "multiple-choice and matching questions"),
    ("hoeren", "Hören", LISTENING, "announcements, conversations and interviews with true/false "
     "and multiple-choice questions"),
    ("schreiben", "Schreiben", WRITING, "a message, email or (from B1) an opinion text on a set task"),
    ("sprechen", "Sprechen", SPEAKING, "introducing yourself, asking and answering, planning "
     "something together and (from B1) a short presentation"),
]  # fmt: skip
DELF = [
    ("co", "Compréhension de l'oral", LISTENING, "recorded announcements, conversations and "
     "broadcasts with multiple-choice and short-answer questions"),
    ("ce", "Compréhension des écrits", READING, "documents and articles with multiple-choice and "
     "short-answer questions"),
    ("pe", "Production écrite", WRITING, "a message, letter or (from B1) an argued text on a set task"),
    ("po", "Production orale", SPEAKING, "a guided interview, an exchange and (from B1) presenting "
     "and defending a point of view"),
]  # fmt: skip
JLPT_LOWER = [
    ("moji", "言語知識（文字・語彙）", LANGUAGE, "kanji readings, spelling and vocabulary in context, "
     "multiple choice"),
    ("bunpou", "言語知識（文法）・読解", READING, "grammar in sentences and short and mid-length "
     "reading passages, multiple choice"),
    ("choukai", "聴解", LISTENING, "short and longer conversations, multiple choice"),
]  # fmt: skip
JLPT_UPPER = [
    ("gengo", "言語知識（文字・語彙・文法）・読解", READING, "vocabulary, grammar and reading "
     "passages of several lengths, multiple choice"),
    ("choukai", "聴解", LISTENING, "conversations and talks, multiple choice"),
]  # fmt: skip
POLISH = [
    ("sluchanie", "Rozumienie ze słuchu", LISTENING, "recordings with multiple-choice and "
     "true/false questions"),
    ("czytanie", "Rozumienie tekstów pisanych", READING, "texts with multiple-choice, matching and "
     "true/false questions"),
    ("gramatyka", "Poprawność gramatyczna", LANGUAGE, "grammar tasks: the right form of a word, "
     "gap filling (from B1)"),
    ("pisanie", "Pisanie", WRITING, "short texts such as a message, a letter or a description"),
    ("mowienie", "Mówienie", SPEAKING, "talking about yourself, describing pictures and reacting "
     "to situations"),
]  # fmt: skip
CNAVT = [
    (
        "luisteren",
        "Luisteren",
        LISTENING,
        "recordings with questions tied to the profile's situations",
    ),
    ("lezen", "Lezen", READING, "texts with questions tied to the profile's situations"),
    ("schrijven", "Schrijven", WRITING, "messages and texts for the profile's situations"),
    ("spreken", "Spreken", SPEAKING, "speaking tasks for the profile's situations"),
]


def _exam(exam_id: str, lang: str, name: str, level: str, sections: list) -> dict:
    return {
        "id": exam_id,
        "lang": lang,
        "name": name,
        "level": level,
        "sections": [
            {"key": key, "name": label, "skill": skill, "format": fmt}
            for key, label, skill, fmt in sections
        ],
    }


EXAMS: dict[str, dict] = {
    e["id"]: e
    for e in [
        _exam("goethe-a1", "de", "Goethe-Zertifikat A1: Start Deutsch 1", "A1", GOETHE),
        _exam("goethe-a2", "de", "Goethe-Zertifikat A2", "A2", GOETHE),
        _exam("goethe-b1", "de", "Goethe-Zertifikat B1", "B1", GOETHE),
        _exam("goethe-b2", "de", "Goethe-Zertifikat B2", "B2", GOETHE),
        _exam("goethe-c1", "de", "Goethe-Zertifikat C1", "C1", GOETHE),
        _exam("delf-a1", "fr", "DELF A1", "A1", DELF),
        _exam("delf-a2", "fr", "DELF A2", "A2", DELF),
        _exam("delf-b1", "fr", "DELF B1", "B1", DELF),
        _exam("delf-b2", "fr", "DELF B2", "B2", DELF),
        _exam("dalf-c1", "fr", "DALF C1", "C1", DELF),
        _exam("jlpt-n5", "ja", "JLPT N5", "A1", JLPT_LOWER),
        _exam("jlpt-n4", "ja", "JLPT N4", "A2", JLPT_LOWER),
        _exam("jlpt-n3", "ja", "JLPT N3", "B1", JLPT_LOWER),
        _exam("jlpt-n2", "ja", "JLPT N2", "B2", JLPT_UPPER),
        _exam("jlpt-n1", "ja", "JLPT N1", "C1", JLPT_UPPER),
        *[
            _exam(
                f"pl-cert-{lvl.lower()}",
                "pl",
                f"Państwowy egzamin certyfikatowy z języka polskiego {lvl}",
                lvl,
                [s for s in POLISH if s[0] != "gramatyka" or lvl not in {"A1", "A2"}],
            )  # fmt: skip
            for lvl in ("A1", "A2", "B1", "B2", "C1")
        ],
        _exam("cnavt-a2", "nl", "CNaVT A2: Maatschappelijk Informeel", "A2", CNAVT),
        _exam("cnavt-b1", "nl", "CNaVT B1: Maatschappelijk Formeel", "B1", CNAVT),
        _exam("cnavt-b2", "nl", "CNaVT B2: Zakelijk Formeel", "B2", CNAVT),
        _exam("cnavt-c1", "nl", "CNaVT C1: Educatief Professioneel", "C1", CNAVT),
    ]
}


def exams_for(code: str) -> list[dict]:
    return [e for e in EXAMS.values() if e["lang"] == code]


def section(target: str | None) -> tuple[dict, dict] | None:
    """(exam, section) for a mock session target "<exam id>:<section key>"."""
    exam_id, _, key = (target or "").partition(":")
    exam = EXAMS.get(exam_id)
    found = next((s for s in exam["sections"] if s["key"] == key), None) if exam else None
    return (exam, found) if found else None


def level_index(level: str | None) -> int:
    return LEVEL_ORDER.index(level) if level in LEVEL_ORDER else -1


def book_level(title: str) -> str | None:
    """The CEFR level a textbook's title names ("Netzwerk neu B1.2" → B1)."""
    match = re.search(r"\b([ABC][12])(?:[.+]\d)?\b", title)
    return match.group(1) if match else None


def clean_goal(raw: object, code: str, today: date) -> dict | None:
    if not isinstance(raw, dict):
        return None
    exam = EXAMS.get(str(raw.get("id") or ""))
    try:
        when = date.fromisoformat(str(raw.get("date")))
    except ValueError:
        return None
    if exam is None or exam["lang"] != code or when <= today:
        return None
    return {"id": exam["id"], "date": when.isoformat()}


def mock_window(goal: dict) -> tuple[date, date]:
    """[first day of mock sections, exam day)."""
    day = date.fromisoformat(goal["date"])
    return day - timedelta(weeks=MOCK_WEEKS), day


def textbook_target(courses: list[dict], goal: dict, today: date) -> dict | None:
    """The book to finish before the exam: the last one at or below its level with lessons left,
    due when the mock weeks start (or on the exam day if that is too close)."""
    from deepglottt.language_learning.textbook_progress import short_title

    exam = EXAMS[goal["id"]]
    fitting = [
        c
        for c in courses
        if (level := book_level(short_title(c["title"]))) is not None
        and level_index(level) <= level_index(exam["level"])
    ]
    if not fitting or all(c["passed"] >= c["total"] for c in fitting):
        return None
    start, exam_day = mock_window(goal)
    when = start if start > today + timedelta(days=7) else exam_day
    return {"course_id": fitting[-1]["id"], "date": when.isoformat(), "from_exam": True}


def mock_activity(goal: dict, index: int) -> dict:
    """The index-th mock section (sections taken in turn)."""
    exam = EXAMS[goal["id"]]
    part = exam["sections"][index % len(exam["sections"])]
    return {
        "kind": "mock",
        "title": f"Mock {exam['name'].split(':')[0]}: {part['name']}",
        "detail": f"In the exam's format: {part['format']}.",
        "target": f"{exam['id']}:{part['key']}",
    }


def add_mocks(
    items: list[tuple[int, dict]], days: list[date], goal: dict
) -> list[tuple[int, dict]]:
    """Talks, readings and drills in the mock weeks become mock sections; lessons and tests stay."""
    first, exam_day = mock_window(goal)
    out, count = [], 0
    for day_index, activity in items:
        day = days[day_index]
        if first <= day < exam_day and activity["kind"] in ("talk", "reading", "drill"):
            activity = mock_activity(goal, count)
            count += 1
        out.append((day_index, activity))
    return out


def mock_prompt(
    level: str, lang_name: str, exam: dict, part: dict, learner: str
) -> tuple[str, str]:
    """A scored mock section (reading or language) as drill exercises."""
    system = (
        f"You write a mock section of the {exam['name']} exam for practice. Match the real exam's "
        "task types and difficulty as closely as the exercise format allows. Every answer must be "
        "correct and unambiguous. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner}. Their {lang_name} level now: {level}; the exam is {exam['level']}.\n"
        f"Section: {part['name']}: {part['format']}.\n"
        f"Write 8 exercises in {lang_name}, at the exam's level, with task instructions as the exam "
        "words them. For reading, put a short text (2–4 sentences, under 300 characters: a notice, message or article "
        "extract) in each prompt, then the question. Return JSON:\n"
        '{"exercises": [\n'
        '  {"type": "choice", "prompt": "<text and question>", "choices": ["a", "b", "c"], '
        '"answer": "<one of the choices>"},\n'
        '  {"type": "fill", "prompt": "<sentence or text with ___>", "answer": "<the missing word or words>"}]}\n'
        "Mostly choice (5 or 6), the rest fill."
    )
    return system, prompt


def examiner(code: str, topic: str, goal: dict | None = None) -> dict | None:
    """A Talk persona for a writing or speaking mock: topic "exam:<exam id>:<section key>"."""
    if not topic.startswith("exam:"):
        return None
    found = section(topic.removeprefix("exam:"))
    if found is None or found[0]["lang"] != code or found[1]["skill"] not in (WRITING, SPEAKING):
        return None
    exam, part = found
    writing = part["skill"] == WRITING
    return {
        "id": topic,
        "name": "Examiner",
        "role": f"{exam['name'].split(':')[0]} examiner · {part['name']}",
        "scene": (
            f"A mock of the {exam['name']} {part['name']} section ({part['format']}). "
            + (
                "Set one writing task exactly as the exam would (situation, points to cover, "
                "length), then mark the learner's text against the exam's criteria and set the next task."
                if writing
                else "Run it as the oral exam does: give the task, ask the examiner's questions one "
                "at a time and keep to the exam's level."
            )
        ),
    }
