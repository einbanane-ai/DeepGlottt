"""Textbook → course (v0.5).

A PDF textbook is read page by page (scanned pages go through OCR) and split into
lessons: the PDF's own outline (unless it is only the publisher's file names or far too
coarse), else Claude finds the lesson openers from the start of every page, else "Lesson 3"-style
headings, else page chunks. Claude then labels the parts: front and back matter are dropped, titles
come from the printed chapter number and name, and in a book that bundles a course book with its
workbook, each workbook chapter is placed right after its course-book chapter. Each lesson is then turned into
course material with one lean prompt: summary, objectives, grammar points,
vocabulary and exercises. Claude (through the Mac bridge) does this when it's
up, the local main model otherwise. Books are processed one at a time in upload order (so the
first book of a series is ready first), two lessons at a time.

Lesson vocabulary is linked to the deck: words already there are reused, new ones
become textbook cards (lexeme ids ``<lang>:course:<course>:<word>``), and "study"
queues them ahead of the frequency order.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import json
import logging
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import unicodedata

from deepglottt.language_learning.languages import require_language, without_article
from deepglottt.language_learning.store import LanguageStore
from deepglottt.language_learning.tutor import claude_complete, learner_summary, parse_json_object

logger = logging.getLogger(__name__)

LESSON_HEADING = re.compile(
    r"^\s*(lesson|lektion|chapter|kapitel|unit|leçon|lecon|chapitre|unité|lekcja|rozdział|rozdzial|"
    r"les(?=\s*\d)|hoofdstuk|"  # Dutch "Les 3" (only with its number: French "Les …")
    r"第\s*[0-9一二三四五六七八九十百]+\s*[課章])\s*[0-9IVXLC]*\b",
    re.IGNORECASE | re.MULTILINE,
)
MAX_LESSONS = 40
CHUNK_PAGES = 8
MAX_LESSON_CHARS = 45_000  # a whole chapter (incl. its grammar summary page) for Claude
LOCAL_LESSON_CHARS = 14_000  # the local model's context is smaller
MAX_OUTLINE_LESSON = 40  # pages; an outline with longer "lessons" is too coarse to use
EXTRACT_PARALLEL = 2  # the Mac bridge runs two Claude calls at once
FILE_NAME = re.compile(r"\.(pdf|indd|idml|docx?|xml)\s*$", re.IGNORECASE)
LABEL_SNIPPET = 400
LESSON_KINDS = ("course", "workbook", "extra", "skip")
MAX_VOCAB = 25
EXERCISE_TYPES = ("choice", "fill", "translate")

_workers: dict[str, asyncio.Task] = {}  # one background worker per database
_running: dict[str, asyncio.Task] = {}  # course id → its processing, so a delete can stop it


def now() -> str:
    return datetime.now(UTC).isoformat()


# ---------- splitting ----------


SNIPPET_CHARS = 500  # of each page, for finding the lessons
MAX_SPLIT_PROMPT = 36_000  # page text per request (the Mac bridge takes 40k prompts)
SPLIT_OVERLAP = 3
SPLIT_RUNS = 3
OCR_LANGS = {"de": "deu", "fr": "fra", "pl": "pol", "ja": "jpn", "nl": "nld"}
OCR_WIDTH = 1800  # pixels: enough for textbook print, whatever size the PDF says its pages are
OCR_WORKERS = 3
SCANNED_SHARE = 0.3  # this share of image-only pages means the book is scanned
TESSDATA_DIRS = (
    "/usr/share/tesseract-ocr/5/tessdata",
    "/usr/share/tesseract-ocr/4.00/tessdata",
    "/usr/share/tessdata",
    "/opt/homebrew/share/tessdata",
)


def tessdata_dir(code: str) -> str | None:
    """Where the OCR language files are (None when OCR for this language isn't installed)."""
    wanted = [f"{OCR_LANGS.get(code, 'eng')}.traineddata", "eng.traineddata"]
    for folder in (os.environ.get("TESSDATA_PREFIX"), *TESSDATA_DIRS):
        if folder and all((Path(folder) / name).exists() for name in wanted):
            return folder
    return None


def _ocr_page(path: str, index: int, language: str, tessdata: str) -> str:
    import pymupdf

    with pymupdf.open(path) as doc:
        page = doc[index]
        # Scans often claim huge page sizes, so the resolution follows a pixel width.
        dpi = max(70, min(300, int(72 * OCR_WIDTH / max(page.rect.width, 1))))
        textpage = page.get_textpage_ocr(language=language, dpi=dpi, full=True, tessdata=tessdata)
        return page.get_text(textpage=textpage)


def clean_ocr(text: str) -> str:
    """Drop OCR debris (stray symbols read from pictures), keep lines with real words."""
    kept = []
    for line in text.splitlines():
        letters = sum(ch.isalpha() for ch in line)
        visible = sum(not ch.isspace() for ch in line)
        if letters >= 3 and letters >= 0.6 * visible:
            kept.append(line.strip())
    return "\n".join(kept)


def read_pages(path: Path, code: str = "en", progress=None) -> tuple[list[str], list, list[str]]:
    """Every page's text (OCR for image-only pages, cleaned), the PDF outline, and the
    raw start of every page (headings and lesson numbers survive there for splitting)."""
    import pymupdf

    with pymupdf.open(path) as doc:
        pages = [doc[i].get_text("text") for i in range(doc.page_count)]
        toc = doc.get_toc(simple=True)  # [[level, title, page], ...]
        pictures = [bool(doc[i].get_images()) for i in range(doc.page_count)]
    scanned = [i for i, text in enumerate(pages) if len(text.strip()) < 60 and pictures[i]]
    if not pages or len(scanned) < SCANNED_SHARE * len(pages):
        if not any(p.strip() for p in pages):
            raise ValueError(
                "This PDF has no text layer (it may be scanned). Try a PDF with selectable text."
            )
        return pages, toc, [p[:SNIPPET_CHARS] for p in pages]
    tessdata = tessdata_dir(code)
    if tessdata is None:
        raise ValueError(
            "This PDF is scanned (its pages are pictures) and text recognition isn't installed."
        )
    language = f"{OCR_LANGS.get(code, 'eng')}+eng"
    heads = [p[:SNIPPET_CHARS] for p in pages]
    for index, text in _ocr_pages(path, scanned, language, tessdata, progress):
        heads[index] = text[:SNIPPET_CHARS]
        pages[index] = clean_ocr(text)
    return pages, toc, heads


def _ocr_pages(path: Path, indexes: list[int], language: str, tessdata: str, progress=None):
    """OCR in a few worker programs (MuPDF's OCR runs one page at a time per process)."""
    shares = [indexes[k::OCR_WORKERS] for k in range(OCR_WORKERS) if indexes[k::OCR_WORKERS]]
    workers = [
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "deepglottt.language_learning.courses",
                "ocr",
                str(path),
                language,
                tessdata,
                *map(str, share),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )  # fmt: skip
        for share in shares
    ]
    lines: queue.Queue = queue.Queue()

    def pump(stream) -> None:
        for line in stream:
            lines.put(line)
        lines.put(None)  # this worker is finished

    for worker in workers:
        threading.Thread(target=pump, args=(worker.stdout,), daemon=True).start()
    done, running = 0, len(workers)
    try:
        while running:
            line = lines.get()
            if line is None:
                running -= 1
                continue
            item = json.loads(line)
            done += 1
            yield item["page"], item["text"]
            if progress and (done % 5 == 0 or done == len(indexes)):
                progress(done, len(indexes))
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
            worker.wait()
    if done < len(indexes):
        raise ValueError("Text recognition stopped part way through the book. Try again.")


def _ocr_worker(path: str, language: str, tessdata: str, indexes: list[str]) -> None:
    for index in map(int, indexes):
        try:
            text = _ocr_page(path, index, language, tessdata)
        except Exception:  # noqa: BLE001 - one unreadable page must not stop the book
            text = ""
        print(json.dumps({"page": index, "text": text}, ensure_ascii=False), flush=True)


def split_pages(pages: list[str], toc: list) -> list[dict]:
    """Lessons from the outline or headings, else page chunks (no AI)."""
    return _from_outline(toc, len(pages)) or _from_headings(pages) or _from_chunks(len(pages))


def fill_lessons(lessons: list[dict], pages: list[str]) -> list[dict]:
    for lesson in lessons[:MAX_LESSONS]:
        text = "\n".join(pages[lesson["page_start"] - 1 : lesson["page_end"]])
        lesson["text"] = re.sub(r"[ \t]+", " ", text).strip()
    return [lesson for lesson in lessons[:MAX_LESSONS] if len(lesson["text"]) > 80]


def split_pdf(path: Path, code: str = "en") -> list[dict]:
    """Lessons as [{title, page_start, page_end, text}] (pages 1-based, inclusive)."""
    pages, toc, _heads = read_pages(path, code)
    return fill_lessons(split_pages(pages, toc), pages)


def split_prompt(
    heads: list[str], code: str, first: int = 1, total: int | None = None
) -> tuple[str, str]:
    lang = require_language(code)
    flat = [re.sub(r"\s+", " ", text)[:SNIPPET_CHARS] for text in heads]
    lines = [f"[page {i}] {text}" for i, text in enumerate(flat, first)]
    last = first + len(heads) - 1
    part = (
        f"These are pages {first}-{last} of a {total}-page book; a lesson may have begun before "
        "them or go on after them, so only name the openers you see.\n"
        if total and (first > 1 or last < total)
        else ""
    )
    system = "You find the lessons in a language textbook. Reply with JSON only."
    prompt = (
        f"Below is the start of every page of a {lang.name} textbook, partly read by OCR (noisy: "
        'big decorative headings are often garbled, e.g. "lekcja" may read "|ekcja").\n'
        + part
        + "Find the page where each lesson / unit / chapter begins. A lesson's first page usually "
        "repeats the layout of the other lesson openers (the lesson word, a number and a title, "
        "often a box listing what the lesson covers). Pages that continue exercises are not "
        "openers. Every page that looks like an opener starts its own lesson, even when lessons "
        "are only a few pages apart (a short introductory lesson 0 is common). Use only pages "
        "that really look like openers; do not guess an even spacing. "
        "Front matter (cover, contents) and back matter (answer keys, glossary, transcripts, "
        "grammar tables) are not lessons.\n"
        'Reply with JSON: {"lessons": [{"page": <first page>, "title": "<number and title as '
        'printed, cleaned up>"}], "last_page": <last page of the final lesson>}, in page order.\n\n'
        + "\n".join(lines)
    )
    return system, prompt


def clean_split(
    data: dict | None, page_count: int, first: int = 1, min_lessons: int = 2
) -> list[dict]:
    """Lesson ranges (pages first..page_count) from the model's answer; [] when it doesn't
    make sense."""
    if not isinstance(data, dict):
        return []
    starts = []
    for item in data.get("lessons") or []:
        if not isinstance(item, dict):
            continue
        try:
            page = int(item.get("page"))
        except (TypeError, ValueError):
            continue
        title = str(item.get("title") or "").strip()[:120]
        if first <= page <= page_count and title and (not starts or page > starts[-1][1]):
            starts.append((title, page))
    if len(starts) < min_lessons:
        return []
    lessons = _ranges(starts, page_count)
    try:
        last = int(data.get("last_page") or page_count)
    except (TypeError, ValueError):
        last = page_count
    if lessons[-1]["page_start"] <= last <= page_count:
        lessons[-1]["page_end"] = last
    return lessons


LESSON_WORD = re.compile(
    r"^(?:lesson|lektion|lekcja|leçon|lecon|unit|unité|chapter|chapitre|kapitel|rozdział|"
    r"rozdzial)?\s*(\d+)\s*[.:–—-]?\s*",
    re.IGNORECASE,
)


def tidy_title(title: str) -> str:
    """One style for every lesson title: "9. Robimy zakupy"."""
    match = LESSON_WORD.match(title)
    if not match or not match.group(1):
        return title
    rest = title[match.end() :].strip(" .–—-")
    return f"{match.group(1)}. {rest}" if rest else f"Lesson {match.group(1)}"


def placeholder_title(title: str, written: str) -> str | None:
    """A "Lesson 4" heading (none could be read on the page) named after what the lesson
    turned out to teach: "4. Introducing yourself". None when the title is already real."""
    match = re.fullmatch(r"Lesson (\d+)", title.strip())
    written = written.strip()
    if not match or not written or written == title.strip():
        return None
    return f"{match.group(1)}. {written}"[:120]


def number_titles(titles: list[str], pages: list[int]) -> list[tuple[str, int]]:
    """Number lessons by their order (each window of a long book guesses numbers on its own),
    counting from the first lesson's own number."""
    tidy = [tidy_title(t) for t in titles]
    first = LESSON_WORD.match(titles[0]) if titles else None
    base = int(first.group(1)) if first and first.group(1) else 1
    numbered = []
    for index, (title, page) in enumerate(zip(tidy, pages, strict=True)):
        rest = re.sub(r"^(?:\d+\.\s*|Lesson \d+$)", "", title).strip()
        numbered.append((f"{base + index}. {rest}" if rest else f"Lesson {base + index}", page))
    return numbered


async def _split_window(
    heads: list[str], code: str, first: int, total: int
) -> tuple[list[dict], bool]:
    """(lesson ranges in this window, whether Claude answered at all)."""
    whole = len(heads) == total
    system, prompt = split_prompt(heads, code, first, total)
    last = first + len(heads) - 1
    answers: list[list[dict]] = []
    replied = False
    for _ in range(SPLIT_RUNS):
        reply = await claude_complete(system, prompt, model="sonnet")
        if reply is None:
            break
        replied = True
        answer = clean_split(parse_json_object(reply), last, first, 2 if whole else 1)
        if answer:
            answers.append(answer)
        starts = [[lesson["page_start"] for lesson in a] for a in answers]
        if len(starts) >= 2 and starts[-1] in starts[:-1]:
            return answers[-1], replied
    if len(answers) < 2:
        return (answers[0] if answers else []), replied
    return vote_split(answers, last), replied


async def ai_split(heads: list[str], code: str) -> list[dict]:
    """Claude reads the start of every page and names the lesson openers.

    Long books go in overlapping windows that fit one request. Noisy scans make single
    answers wobble, so each window is asked up to three times and keeps the lesson starts
    most answers agree on (two matching answers settle it early)."""
    total = len(heads)
    size = max(20, MAX_SPLIT_PROMPT // (SNIPPET_CHARS + 12))
    starts: dict[int, str] = {}
    final_end = total
    begin = 0
    while begin < total:
        window = heads[begin : begin + size]
        lessons, replied = await _split_window(window, code, begin + 1, total)
        if not replied:
            return []  # Claude isn't reachable: fall back to headings / chunks
        for lesson in lessons:
            starts.setdefault(lesson["page_start"], lesson["title"])
        if lessons:
            final_end = lessons[-1]["page_end"]
        if begin + size >= total:
            break
        begin += size - SPLIT_OVERLAP
    if len(starts) < 2:
        return []
    lessons = _ranges(
        number_titles([starts[page] for page in sorted(starts)], sorted(starts)), total
    )
    if lessons[-1]["page_start"] <= final_end <= total:
        lessons[-1]["page_end"] = final_end
    return lessons


def vote_split(answers: list[list[dict]], page_count: int) -> list[dict]:
    """Lesson starts named by most answers, with the first title given for each."""
    votes: dict[int, int] = {}
    titles: dict[int, str] = {}
    for answer in answers:
        for lesson in answer:
            votes[lesson["page_start"]] = votes.get(lesson["page_start"], 0) + 1
            titles.setdefault(lesson["page_start"], lesson["title"])
    starts = [(titles[page], page) for page in sorted(votes) if votes[page] * 2 > len(answers)]
    if len(starts) < 2:
        return answers[0]
    lessons = _ranges(starts, page_count)
    ends = sorted(a[-1]["page_end"] for a in answers)
    last = ends[len(ends) // 2]
    if lessons[-1]["page_start"] <= last:
        lessons[-1]["page_end"] = last
    return lessons


def _ranges(starts: list[tuple[str, int]], page_count: int) -> list[dict]:
    starts = sorted({(page, title) for title, page in starts if 1 <= page <= page_count})
    lessons = []
    for index, (page, title) in enumerate(starts):
        end = starts[index + 1][0] - 1 if index + 1 < len(starts) else page_count
        lessons.append(
            {"title": title.strip()[:120], "page_start": page, "page_end": max(page, end)}
        )
    return lessons


def _from_outline(toc: list, page_count: int) -> list[dict]:
    """Lessons from the PDF outline, when it names lessons. Outlines that are only the
    publisher's source file names ("DO01_3-12-607169_006_077_KB.pdf") or that lump many
    lessons together are ignored."""
    if not toc:
        return []
    if sum(bool(FILE_NAME.search(str(title))) for _lvl, title, _page in toc) * 2 > len(toc):
        return []
    for level in (1, 2):
        entries = [(title, page) for lvl, title, page in toc if lvl == level and page > 0]
        if len(entries) >= 3:
            lessons = _ranges(entries, page_count)
            if all(x["page_end"] - x["page_start"] < MAX_OUTLINE_LESSON for x in lessons):
                return lessons
    return []


# ---------- labelling: printed titles, course book vs workbook, front/back matter ----------


def label_prompt(lessons: list[dict], pages: list[str], code: str) -> tuple[str, str]:
    lang = require_language(code)
    lines = []
    for index, lesson in enumerate(lessons):
        start = re.sub(r"\s+", " ", pages[lesson["page_start"] - 1])[:LABEL_SNIPPET]
        second = (
            re.sub(r"\s+", " ", pages[lesson["page_start"]])[:200]
            if lesson["page_start"] < len(pages)
            else ""
        )
        lines.append(
            f"[{index}] pages {lesson['page_start']}-{lesson['page_end']}, "
            f'found as "{lesson["title"]}"\n  first page: {start}\n  next page: {second}'
        )
    system = "You sort the parts of a language textbook. Reply with JSON only."
    prompt = (
        f"A {lang.name} textbook was split into the parts below (page ranges, with the start of each "
        "part's first two pages). Label every part:\n"
        '- "course": a lesson / unit / chapter of the main course book\n'
        '- "workbook": a chapter of the exercise book (workbook, Arbeitsbuch, Übungsbuch, '
        "cahier d'exercices, zeszyt ćwiczeń) that practises a course-book chapter. Books that bundle "
        "both repeat the chapter numbers and titles in a second half; those are workbook\n"
        '- "extra": a review, revision or exam-practice unit worth studying (e.g. "Plattform", '
        '"Wiederholung", "Prüfungstraining")\n'
        '- "skip": cover, contents, how-to-use pages, credits, and back matter (grammar overview, '
        "word lists, transcripts, answer keys)\n"
        "Give the chapter number as printed (a workbook chapter has the number of the course-book "
        "chapter it practises) and the chapter title as printed, cleaned up, in the book's language.\n"
        'Reply with JSON: {"parts": [{"index": <n>, "kind": "course|workbook|extra|skip", '
        '"number": "<printed number or empty>", "title": "<printed title>"}]}\n\n'
        + "\n".join(lines)
    )
    return system, prompt


def apply_labels(lessons: list[dict], data: dict | None) -> list[dict]:
    """Titles from the printed number and name, skipped parts dropped, and each workbook
    chapter moved right after its course-book chapter. Unchanged when the answer is unusable."""
    if not isinstance(data, dict) or not isinstance(data.get("parts"), list):
        return lessons
    labels: dict[int, dict] = {}
    for part in data["parts"]:
        try:
            index = int(part.get("index"))
        except (AttributeError, TypeError, ValueError):
            continue
        if 0 <= index < len(lessons) and part.get("kind") in LESSON_KINDS:
            labels[index] = part
    if len(labels) * 2 < len(lessons):
        return lessons  # too little of the book was labelled to trust it
    items = []
    for index, lesson in enumerate(lessons):
        label = labels.get(index, {"kind": "course"})
        if label["kind"] == "skip":
            continue
        number = re.sub(r"\s+", " ", str(label.get("number") or "")).strip(" .")[:12]
        title = re.sub(r"\s+", " ", str(label.get("title") or "")).strip()[:100]
        if label["kind"] == "extra":
            number = ""  # "Plattform 3", not "3. Plattform 3"
        if title or number:
            name = f"{number}. {title}" if number and title else (title or f"Lesson {number}")
            if label["kind"] == "workbook":
                name += " (workbook)"
            lesson = {**lesson, "title": name[:120]}
        items.append((label["kind"], number, lesson))
    if not items:
        return lessons
    # A review unit travels with the chapter before it.
    groups: list[tuple[str, str, list[dict]]] = []
    for kind, number, lesson in items:
        if kind == "extra" and groups:
            groups[-1][2].append(lesson)
        else:
            groups.append((kind, number, [lesson]))
    workbook: dict[str, list[dict]] = {}
    has_course = {number for kind, number, _ in groups if kind == "course" and number}
    for kind, number, group in groups:
        if kind == "workbook" and number in has_course:
            workbook.setdefault(number, []).extend(group)
    ordered = []
    for kind, number, group in groups:
        if kind == "workbook" and number in has_course:
            continue  # placed after its course-book chapter
        ordered.extend(group)
        if kind == "course" and number in workbook:
            ordered.extend(workbook.pop(number))
    return ordered


async def label_lessons(lessons: list[dict], pages: list[str], code: str) -> list[dict]:
    if len(lessons) < 2:
        return lessons
    system, prompt = label_prompt(lessons, pages, code)
    reply = await claude_complete(system, prompt, model="sonnet")
    return apply_labels(lessons, parse_json_object(reply) if reply else None)


def _from_headings(pages: list[str]) -> list[dict]:
    starts = []
    for number, text in enumerate(pages, start=1):
        match = LESSON_HEADING.search(text[:600])
        if match:
            line = text[match.start() :].splitlines()[0]
            starts.append((line, number))
    # One heading per lesson: keep the first page each heading appears on.
    seen, unique = set(), []
    for title, page in starts:
        key = re.sub(r"\s+", " ", title.lower())
        if key not in seen:
            seen.add(key)
            unique.append((title, page))
    return _ranges(unique, len(pages)) if len(unique) >= 2 else []


def _from_chunks(page_count: int) -> list[dict]:
    return [
        {"title": f"Pages {start}–{min(start + CHUNK_PAGES - 1, page_count)}", "page_start": start,
         "page_end": min(start + CHUNK_PAGES - 1, page_count)}
        for start in range(1, page_count + 1, CHUNK_PAGES)
    ]  # fmt: skip


# ---------- extraction ----------


def lesson_prompt(
    store: LanguageStore, code: str, title: str, text: str, limit: int = MAX_LESSON_CHARS
) -> tuple[str, str]:
    lang = require_language(code)
    profile = store.profile(code)
    system = (
        f"You turn one lesson of a {lang.name} textbook into course material for a learner. Use only what "
        "the lesson text teaches. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner_summary(store)}. {lang.name} level: {profile['level']}.\n"
        f"Lesson heading: {title}\n\nLesson text:\n<<<\n{text[:limit]}\n>>>\n\n"
        "Return JSON with exactly these keys:\n"
        '{"title": "<short lesson title in English>",\n'
        ' "summary": "<two English sentences: what this lesson teaches>",\n'
        ' "objectives": ["<3 to 5 items, each starting with \'You can\'>"],\n'
        ' "grammar": [{"point": "<name>", "explanation": "<1-2 English sentences>", '
        f'"example": "<{lang.name} example> = <English>"}}],\n'
        f' "vocabulary": [{{"word": "<{lang.name} dictionary form'
        + (", with article for nouns" if code in {"de", "fr"} else "")
        + (", in Japanese script" if code == "ja" else "")
        + '>", "meaning": "<English>"}],\n'
        ' "exercises": [\n'
        '   {"type": "choice", "prompt": "...", "choices": ["a", "b", "c", "d"], "answer": "<one of the choices>"},\n'
        '   {"type": "fill", "prompt": "<sentence with ___>", "answer": "<the missing word>"},\n'
        f'   {{"type": "translate", "prompt": "<English sentence>", "answer": "<{lang.name} translation>"}}]}}\n'
        f"Up to {MAX_VOCAB} vocabulary items from the lesson. Exactly 6 exercises: 2 of each type, "
        "answerable from this lesson."
    )
    return system, prompt


def clean_lesson(data: dict, fallback_title: str) -> dict:
    def strings(value, limit, size=300):
        if isinstance(value, str):  # one item written without its list
            value = [value]
        if not isinstance(value, list):
            return []
        return [str(v).strip()[:size] for v in value if str(v).strip()][:limit]

    grammar = [
        {k: str(g.get(k) or "").strip()[:400] for k in ("point", "explanation", "example")}
        for g in (data.get("grammar") or [])
        if isinstance(g, dict) and g.get("point")
    ][:8]
    vocabulary = []
    for item in data.get("vocabulary") or []:
        if isinstance(item, dict) and str(item.get("word") or "").strip():
            vocabulary.append(
                {
                    "word": str(item["word"]).strip()[:60],
                    "meaning": str(item.get("meaning") or "").strip()[:160],
                }
            )
    exercises = []
    for item in data.get("exercises") or []:
        if not isinstance(item, dict) or item.get("type") not in EXERCISE_TYPES:
            continue
        exercise = {
            "type": item["type"],
            "prompt": str(item.get("prompt") or "").strip()[:400],
            "answer": str(item.get("answer") or "").strip()[:300],
        }
        if item["type"] == "choice":
            exercise["choices"] = strings(item.get("choices"), 6, 200)
            if exercise["answer"] not in exercise["choices"]:
                continue
        if exercise["prompt"] and exercise["answer"]:
            exercises.append(exercise)
    title = str(data.get("title") or fallback_title).strip()
    # The list already numbers lessons: drop a "Lesson 2:" / "Lekcja 2 -" prefix for a uniform look.
    title = re.sub(
        r"^(lesson|lekcja|lektion|leçon|chapter|unit|kapitel)\s*\d+\s*[:.\-–]\s*",
        "",
        title,
        flags=re.I,
    )
    return {
        "title": (title or fallback_title)[:120],
        "summary": str(data.get("summary") or "").strip()[:600],
        "objectives": strings(data.get("objectives"), 6),
        "grammar": grammar,
        "vocabulary": vocabulary[:MAX_VOCAB],
        "exercises": exercises[:8],
    }


async def extract_lesson(
    store: LanguageStore, code: str, title: str, text: str
) -> tuple[dict, str]:
    from deepglottt.services.llm import complete

    system, prompt = lesson_prompt(store, code, title, text)
    reply = await claude_complete(system, prompt)
    data, source = (parse_json_object(reply), "claude") if reply else (None, "local")
    if data is None:
        source = "local"
        system, prompt = lesson_prompt(store, code, title, text, LOCAL_LESSON_CHARS)
        for attempt in range(2):
            raw = await complete(
                prompt=prompt if attempt == 0 else prompt + "\n\nReply with the JSON object only.",
                system_prompt=system,
                temperature=0.2,
                max_tokens=2500,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            data = parse_json_object(raw)
            if data is not None:
                break
    if data is None:
        raise ValueError("The lesson could not be read by the model.")
    return clean_lesson(data, title), source


# ---------- vocabulary → deck ----------


def _norm(word: str, code: str) -> str:
    return unicodedata.normalize("NFC", without_article(word, code)).replace("’", "'")


def link_vocabulary(
    store: LanguageStore, code: str, course_id: str, vocabulary: list[dict]
) -> list[dict]:
    """Attach a lexeme id to each word: the deck's own entry, else a new textbook card."""
    store.ensure_seeded(code)
    linked = []
    for item in vocabulary:
        bare = _norm(item["word"], code)
        existing = store.find_word(code, bare)
        if existing:
            lexeme_id = existing
        else:
            lexeme_id = f"{code}:course:{course_id}:{bare}"
            store.add_course_word(lexeme_id, code, bare, item["meaning"], item["word"])
        linked.append({**item, "lexeme_id": lexeme_id})
    return linked


# ---------- background processing ----------


async def process_course(store: LanguageStore, course_id: str) -> None:
    course = store.course(course_id)
    if course is None:
        return
    code = course["lang"]
    try:
        if course["status"] == "parsing":

            def progress(done: int, total: int) -> None:
                store.update_course(course_id, note=json.dumps({"ocr": [done, total]}))

            pages, toc, heads = await asyncio.to_thread(
                read_pages, Path(course["path"]), code, progress
            )
            ranges = _from_outline(toc, len(pages)) or await ai_split(heads, code)
            ranges = ranges or split_pages(pages, toc)
            lessons = fill_lessons(await label_lessons(ranges[:MAX_LESSONS], pages, code), pages)
            store.update_course(course_id, note=None)
            if not lessons:
                raise ValueError("No lessons could be found in this PDF.")
            store.add_lessons(course_id, lessons)
            store.update_course(course_id, status="extracting")
        slots = asyncio.Semaphore(EXTRACT_PARALLEL)

        async def extract(lesson: dict) -> None:
            async with slots:
                try:
                    data, source = await extract_lesson(
                        store, code, lesson["title"], lesson["text"]
                    )
                    data["vocabulary"] = link_vocabulary(store, code, course_id, data["vocabulary"])
                    fields = {"status": "ready", "data": data, "source": source}
                    named = placeholder_title(lesson["title"], data["title"])
                    if named:
                        fields["title"] = named
                    store.update_lesson(lesson["id"], **fields)
                except Exception as error:  # noqa: BLE001 - one bad lesson must not stop the rest
                    logger.warning("Lesson %s failed: %s", lesson["id"], error)
                    store.update_lesson(lesson["id"], status="error", error=str(error)[:300])

        pending = [x for x in store.lessons(course_id, with_text=True) if x["status"] != "ready"]
        await asyncio.gather(*(extract(lesson) for lesson in pending))
        if store.course(course_id):
            store.update_course(course_id, status="ready")
    except Exception as error:  # noqa: BLE001
        logger.warning("Course %s failed: %s", course_id, error)
        store.update_course(course_id, status="error", error=str(error)[:300])


async def _run_queue(store: LanguageStore) -> None:
    """Unfinished courses one at a time, oldest upload first, until none are left. A course
    still unfinished right after its turn (it couldn't move on) waits for the next start."""
    stuck: set[str] = set()
    try:
        while True:
            waiting = [c for c in store.unfinished_courses() if c not in stuck]
            if not waiting:
                return
            task = asyncio.get_running_loop().create_task(process_course(store, waiting[0]))
            _running[waiting[0]] = task
            try:
                await asyncio.wait({task})  # a deleted course's cancel doesn't stop the worker
            finally:
                _running.pop(waiting[0], None)
                if not task.done():
                    task.cancel()
            if waiting[0] in store.unfinished_courses():
                stuck.add(waiting[0])
    finally:
        _workers.pop(str(store.db_path), None)


def cancel_course(course_id: str) -> None:
    """Stop preparing lessons for a course that's going away."""
    task = _running.pop(course_id, None)
    if task is not None:  # called from a worker thread: only the task's own loop may cancel it
        task.get_loop().call_soon_threadsafe(task.cancel)


def ensure_processing(store: LanguageStore, course_id: str | None = None) -> None:
    """Start (or resume after a restart) the background worker for unfinished courses."""
    if course_id is not None:
        course = store.course(course_id)
        if not course or course["status"] in {"ready", "error"}:
            return
    key = str(store.db_path)
    if key in _workers:
        return  # the running worker picks the course up in upload order
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _workers[key] = loop.create_task(_run_queue(store))


# ---------- exercises ----------


def _answer_key(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().strip()
    return re.sub(r"[\s.,!?;:。、！？「」\"'’‘«»„“”]+", " ", text).strip()


def score_exercises(lesson: dict, answers: list[dict]) -> dict:
    """Choice and fill-in are checked here; translations are self-marked ("self": true/false)."""
    exercises = lesson["data"].get("exercises", [])
    results = []
    for index, exercise in enumerate(exercises):
        given = next((a for a in answers if a.get("index") == index), None)
        if given is None:
            results.append({"index": index, "correct": False, "answer": exercise["answer"]})
            continue
        if exercise["type"] == "translate":
            correct = bool(given.get("self"))
        else:
            correct = _answer_key(str(given.get("answer") or "")) == _answer_key(exercise["answer"])
        results.append({"index": index, "correct": correct, "answer": exercise["answer"]})
    score = sum(r["correct"] for r in results) / len(results) if results else 0.0
    return {"score": round(score, 2), "passed": score >= 0.8, "results": results}


if __name__ == "__main__" and len(sys.argv) > 4 and sys.argv[1] == "ocr":
    _ocr_worker(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
