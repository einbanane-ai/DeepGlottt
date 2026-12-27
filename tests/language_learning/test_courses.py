from __future__ import annotations

import asyncio
import gzip
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pymupdf
import pytest

from deepglottt.language_learning import courses
from deepglottt.language_learning.store import LanguageStore

LESSON_TEXT = (
    "Lekcja {n}\nW domu jest kuchnia. Mam dom i kota. To jest mój pokój. "
    "Słownictwo: dom = house, kot = cat, kuchnia = kitchen. Gramatyka: rodzaj męski i żeński."
)


def make_pdf(path: Path, lessons: int = 3, pages_each: int = 2, outline: bool = True) -> Path:
    doc = pymupdf.open()
    toc = []
    for n in range(1, lessons + 1):
        for page_no in range(pages_each):
            page = doc.new_page()
            text = (
                LESSON_TEXT.format(n=n)
                if page_no == 0
                else f"Ćwiczenia do lekcji {n}. Przetłumacz zdania."
            )
            page.insert_text((72, 72), text.replace(". ", ".\n"), fontsize=10)
        toc.append([1, f"Lekcja {n}", (n - 1) * pages_each + 1])
    if outline:
        doc.set_toc(toc)
    doc.save(path)
    return path


LESSON_JSON = {
    "title": "At home",
    "summary": "Rooms and pets.",
    "objectives": ["You can name rooms"],
    "grammar": [{"point": "Gender", "explanation": "Nouns have gender.", "example": "dom = house"}],
    "vocabulary": [{"word": "dom", "meaning": "house"}, {"word": "kuchenka", "meaning": "stove"}],
    "exercises": [
        {"type": "choice", "prompt": "house?", "choices": ["dom", "kot"], "answer": "dom"},
        {
            "type": "choice",
            "prompt": "bad",
            "choices": ["a", "b"],
            "answer": "c",
        },  # dropped: answer not a choice
        {"type": "fill", "prompt": "To jest mój ___.", "answer": "pokój"},
        {"type": "translate", "prompt": "I have a cat.", "answer": "Mam kota."},
    ],
}


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            for rank, word in enumerate(["dom", "kot", "Haus"], 1):
                handle.write(
                    json.dumps(
                        {"rank": rank, "word": word, "pos": "noun", "glosses": [{"text": word}]}
                    )
                    + "\n"
                )
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def test_split_uses_the_outline(tmp_path: Path) -> None:
    lessons = courses.split_pdf(make_pdf(tmp_path / "a.pdf"))
    assert [(x["title"], x["page_start"], x["page_end"]) for x in lessons] == [
        ("Lekcja 1", 1, 2), ("Lekcja 2", 3, 4), ("Lekcja 3", 5, 6)
    ]  # fmt: skip
    assert "kuchnia" in lessons[0]["text"]


def test_split_falls_back_to_headings_then_chunks(tmp_path: Path) -> None:
    lessons = courses.split_pdf(make_pdf(tmp_path / "b.pdf", outline=False))
    assert [x["page_start"] for x in lessons] == [1, 3, 5]
    assert lessons[1]["title"].startswith("Lekcja 2")

    doc = pymupdf.open()
    for i in range(10):
        doc.new_page().insert_text(
            (72, 72), f"Plain page {i} with enough text to count as content, more words here."
        )
    doc.save(tmp_path / "c.pdf")
    chunks = courses.split_pdf(tmp_path / "c.pdf")
    assert [(c["page_start"], c["page_end"]) for c in chunks] == [(1, 8), (9, 10)]


def test_scanned_pdf_is_rejected(tmp_path: Path) -> None:
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "scan.pdf")
    with pytest.raises(ValueError, match="no text layer"):
        courses.split_pdf(tmp_path / "scan.pdf")


def test_clean_lesson_drops_broken_exercises() -> None:
    lesson = courses.clean_lesson(LESSON_JSON, "Lekcja 1")
    assert [e["type"] for e in lesson["exercises"]] == ["choice", "fill", "translate"]
    assert lesson["vocabulary"][0] == {"word": "dom", "meaning": "house"}


def test_vocabulary_links_to_the_deck_and_survives_a_seed_refresh(store: LanguageStore) -> None:
    linked = courses.link_vocabulary(
        store,
        "pl",
        "c1",
        [{"word": "dom", "meaning": "house"}, {"word": "kuchenka", "meaning": "stove"}],
    )
    assert linked[0]["lexeme_id"] == "pl:dom"
    assert linked[1]["lexeme_id"] == "pl:course:c1:kuchenka"
    store._seen_seeds.clear()
    store.ensure_seeded("pl")  # the seed refresh must not delete textbook words
    assert store.lexeme("pl:course:c1:kuchenka")["glosses"][0]["text"] == "stove"


def test_score_exercises() -> None:
    lesson = {"data": courses.clean_lesson(LESSON_JSON, "x")}
    result = courses.score_exercises(
        lesson,
        [
            {"index": 0, "answer": "dom"},
            {"index": 1, "answer": " Pokój. "},
            {"index": 2, "self": False},
        ],
    )
    assert [r["correct"] for r in result["results"]] == [True, True, False]
    assert result["score"] == 0.67 and result["passed"] is False


@pytest.mark.asyncio
async def test_process_course_end_to_end(store: LanguageStore, tmp_path: Path, monkeypatch) -> None:
    async def claude(system, prompt, model="haiku"):
        return json.dumps(LESSON_JSON)

    monkeypatch.setattr(courses, "claude_complete", claude)
    pdf = make_pdf(tmp_path / "t.pdf")
    store.create_course("c1", "pl", "Polish 1", str(pdf))
    await courses.process_course(store, "c1")
    assert store.course("c1")["status"] == "ready"
    lessons = store.lessons("c1")
    assert len(lessons) == 3 and all(
        x["status"] == "ready" and x["source"] == "claude" for x in lessons
    )
    assert lessons[0]["data"]["vocabulary"][1]["lexeme_id"] == "pl:course:c1:kuchenka"
    store.delete_course("c1")
    assert store.lexeme("pl:course:c1:kuchenka") is None and store.course("c1") is None


def test_course_routes(store: LanguageStore, tmp_path: Path, monkeypatch) -> None:
    from deepglottt.api.routers import languages as router_module

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)

    class Paths:
        def get_workspace_dir(self):
            return tmp_path / "ws"

    monkeypatch.setattr("deepglottt.services.path_service.get_path_service", lambda: Paths())
    monkeypatch.setattr(courses, "ensure_processing", lambda *_a, **_k: None)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)

    pdf = make_pdf(tmp_path / "u.pdf").read_bytes()
    assert (
        client.post("/api/languages/pl/courses", files={"file": ("x.txt", b"hi")}).status_code
        == 400
    )
    fake = client.post("/api/languages/pl/courses", files={"file": ("fake.pdf", b"nope" * 10)})
    assert fake.status_code == 400
    # Large books are copied in pieces; anything over the limit is refused and not kept.
    monkeypatch.setattr(router_module, "PDF_CHUNK", 64)
    monkeypatch.setattr(router_module, "MAX_PDF_BYTES", len(pdf) - 1)
    too_big = client.post("/api/languages/pl/courses", files={"file": ("big.pdf", pdf)})
    assert too_big.status_code == 413 and "1 GB" in too_big.json()["detail"]
    assert not list((tmp_path / "ws" / "languages" / "courses").glob("*.pdf"))
    monkeypatch.setattr(router_module, "MAX_PDF_BYTES", len(pdf))
    course = client.post(
        "/api/languages/pl/courses", files={"file": ("Polish 1.pdf", pdf, "application/pdf")}
    ).json()
    saved = list((tmp_path / "ws" / "languages" / "courses").glob("*.pdf"))
    assert len(saved) == 1 and saved[0].read_bytes() == pdf
    assert course["title"] == "Polish 1" and course["status"] == "parsing" and "path" not in course

    # Fill one lesson by hand, then use it through the API.
    store.add_lessons(
        course["id"], [{"title": "Lekcja 1", "page_start": 1, "page_end": 2, "text": "t"}]
    )
    lesson_id = f"{course['id']}-1"
    store.update_lesson(lesson_id, status="ready", data=courses.clean_lesson(LESSON_JSON, "x"))
    detail = client.get(f"/api/languages/courses/{course['id']}").json()
    assert detail["lessons"][0]["data"]["vocabulary"][0]["status"] == "new"
    assert client.get("/api/languages/pl/courses").json()["courses"][0]["lessons"] == 1

    edited = client.put(
        f"/api/languages/courses/{course['id']}/lessons/{lesson_id}",
        json={"title": "Home", "vocabulary": [{"word": "kot", "meaning": "cat"}]},
    ).json()
    assert edited["title"] == "Home" and edited["data"]["vocabulary"][0]["lexeme_id"] == "pl:kot"
    assert (
        client.post(f"/api/languages/courses/{course['id']}/lessons/{lesson_id}/study").json()[
            "queued"
        ]
        == 1
    )

    checked = client.post(
        f"/api/languages/courses/{course['id']}/lessons/{lesson_id}/check",
        json={
            "answers": [
                {"index": 0, "answer": "dom"},
                {"index": 1, "answer": "pokój"},
                {"index": 2, "self": True},
            ]
        },
    ).json()
    assert checked["progress"]["passed"] is True
    assert client.delete(f"/api/languages/courses/{course['id']}").json()["deleted"] == course["id"]
    assert client.get(f"/api/languages/courses/{course['id']}").status_code == 404


def test_lesson_titles_drop_the_number_prefix() -> None:
    assert (
        courses.clean_lesson({**LESSON_JSON, "title": "Lesson 2: My Family"}, "x")["title"]
        == "My Family"
    )


# ---------- scanned books ----------


def make_scan(path: Path, lines: list[str]) -> Path:
    """An image-only PDF (like a scanner makes), one picture page per line."""
    doc = pymupdf.open()
    for line in lines:
        text_page = pymupdf.open()
        page = text_page.new_page(width=420, height=300)
        page.insert_text((30, 140), line, fontsize=26)
        pixmap = page.get_pixmap(dpi=150)
        scan = doc.new_page(width=420, height=300)
        scan.insert_image(scan.rect, pixmap=pixmap)
    doc.save(path)
    return path


def test_ocr_debris_is_dropped() -> None:
    text = '|\n— Dzień dobry.\n©\nEE] 5 |\nJak się pan nazywa?\n>."'
    assert courses.clean_ocr(text) == "— Dzień dobry.\nJak się pan nazywa?"


def test_model_split_is_checked() -> None:
    data = {
        "lessons": [
            {"page": 3, "title": "Lekcja 1"},
            {"page": 2, "title": "out of order"},
            {"page": 9, "title": "Lekcja 2"},
            {"page": 99, "title": "past the end"},
        ],
        "last_page": 12,
    }
    assert courses.clean_split(data, 14) == [
        {"title": "Lekcja 1", "page_start": 3, "page_end": 8},
        {"title": "Lekcja 2", "page_start": 9, "page_end": 12},
    ]
    assert courses.clean_split({"lessons": [{"page": 1, "title": "only one"}]}, 5) == []
    assert courses.clean_split(None, 5) == []


def test_scanned_book_without_ocr_files_says_so(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(courses, "tessdata_dir", lambda _code: None)
    with pytest.raises(ValueError, match="scanned"):
        courses.read_pages(make_scan(tmp_path / "s.pdf", ["Lekcja pierwsza"] * 3), "pl")


@pytest.mark.skipif(courses.tessdata_dir("pl") is None, reason="OCR language files not installed")
def test_scanned_book_is_read_with_ocr(tmp_path: Path) -> None:
    seen = []
    pages, _toc, heads = courses.read_pages(
        make_scan(tmp_path / "s.pdf", ["Lekcja pierwsza: dom", "Mam na imie Anna"]),
        "pl",
        progress=lambda done, total: seen.append((done, total)),
    )
    assert "Lekcja pierwsza" in pages[0] and "imie Anna" in pages[1]
    assert seen[-1] == (2, 2)
    assert "Lekcja" in heads[0]


@pytest.mark.asyncio
async def test_claude_finds_the_lessons_when_there_is_no_outline(
    store: LanguageStore, tmp_path: Path, monkeypatch
) -> None:
    pdf = make_pdf(tmp_path / "plain.pdf", lessons=3, pages_each=2, outline=False)
    course = store.create_course("c1", "pl", "Book", str(pdf))

    async def claude(_system, prompt, model="haiku"):
        if "Find the page where each lesson" in prompt:
            assert model == "sonnet" and "[page 6]" in prompt
            return json.dumps(
                {
                    "lessons": [{"page": 1, "title": "One"}, {"page": 5, "title": "Two"}],
                    "last_page": 6,
                }
            )
        return json.dumps(LESSON_JSON)

    monkeypatch.setattr(courses, "claude_complete", claude)
    await courses.process_course(store, course["id"])
    lessons = store.lessons("c1")
    assert [(x["title"], x["page_start"], x["page_end"]) for x in lessons] == [
        ("1. One", 1, 4),
        ("2. Two", 5, 6),
    ]
    assert store.course("c1")["status"] == "ready" and store.course("c1")["note"] is None


@pytest.mark.asyncio
async def test_split_keeps_the_lesson_starts_most_answers_agree_on(monkeypatch) -> None:
    replies = iter(
        [
            {"lessons": [{"page": 1, "title": "Zero"}, {"page": 4, "title": "One"}]},
            {"lessons": [{"page": 1, "title": "One"}, {"page": 7, "title": "Two"}]},
            {
                "lessons": [
                    {"page": 1, "title": "Zero"},
                    {"page": 4, "title": "1"},
                    {"page": 7, "title": "2"},
                ]
            },
        ]
    )
    calls = []

    async def claude(_system, _prompt, model="haiku"):
        calls.append(model)
        return json.dumps(next(replies))

    monkeypatch.setattr(courses, "claude_complete", claude)
    lessons = await courses.ai_split(["page text"] * 9, "pl")
    assert calls == ["sonnet"] * 3
    assert [(x["title"], x["page_start"], x["page_end"]) for x in lessons] == [
        ("1. Zero", 1, 3),
        ("2. One", 4, 6),
        ("3. Two", 7, 9),
    ]


@pytest.mark.asyncio
async def test_split_without_claude_asks_once(monkeypatch) -> None:
    calls = []

    async def offline(*_args, **_kwargs):
        calls.append(1)

    monkeypatch.setattr(courses, "claude_complete", offline)
    assert await courses.ai_split(["page"] * 5, "pl") == []
    assert len(calls) == 1


def test_listing_courses_resumes_unfinished_ones(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages as router_module

    started = []

    async def fake_process(_store, course_id):
        started.append(course_id)
        _store.update_course(course_id, status="ready")

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    monkeypatch.setattr(courses, "process_course", fake_process)
    store.create_course("c9", "pl", "Book", "/nowhere.pdf")
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    with TestClient(app) as client:
        assert client.get("/api/languages/pl/courses").status_code == 200
        client.get("/api/languages/pl/courses")
    assert started == ["c9"]


@pytest.mark.asyncio
async def test_books_are_processed_one_at_a_time_in_upload_order(
    store: LanguageStore, monkeypatch
) -> None:
    order = []

    async def fake_process(_store, course_id):
        order.append(course_id)
        await asyncio.sleep(0)
        _store.update_course(course_id, status="ready")

    monkeypatch.setattr(courses, "process_course", fake_process)
    for course_id in ("a1", "a2", "b1"):
        store.create_course(course_id, "de", course_id, "/nowhere.pdf")
    store.create_course("stuck", "de", "x", "/nowhere.pdf")
    store.update_course("stuck", status="error")
    courses.ensure_processing(store, "b1")
    courses.ensure_processing(store, "a2")  # joins the running worker
    await courses._workers[str(store.db_path)]
    assert order == ["a1", "a2", "b1"] and not courses._workers


def test_outline_of_file_names_or_whole_books_is_ignored() -> None:
    files = [[1, "DO01_3-12-607169_001_005.pdf", 2], [1, "DO01_006_077_KB.pdf", 7],
             [1, "DO01_078_157_UB.pdf", 79], [1, "DO01_158_176.pdf", 159]]  # fmt: skip
    assert courses._from_outline(files, 177) == []
    coarse = [[1, "Front", 1], [1, "Kursbuch", 7], [1, "Übungsbuch", 79]]
    assert courses._from_outline(coarse, 160) == []
    good = [[1, "Lektion 1", 3], [1, "Lektion 2", 13], [1, "Lektion 3", 25]]
    assert [x["page_start"] for x in courses._from_outline(good, 36)] == [3, 13, 25]


def test_labels_drop_front_matter_and_pair_workbook_chapters() -> None:
    lessons = [
        {"title": t, "page_start": p, "page_end": p + 9}
        for t, p in [
            ("x", 1),
            ("1. A", 11),
            ("2. B", 21),
            ("Lesson 3", 31),
            ("4. A", 41),
            ("5. B", 51),
            ("6. Gr", 61),
        ]  # fmt: skip
    ]
    parts = [
        {"index": 0, "kind": "skip"},
        {"index": 1, "kind": "course", "number": "1", "title": "Guten Tag!"},
        {"index": 2, "kind": "course", "number": "2", "title": "Freizeit"},
        {"index": 3, "kind": "extra", "number": "1", "title": "Plattform 1"},
        {"index": 4, "kind": "workbook", "number": "1", "title": "Guten Tag!"},
        {"index": 5, "kind": "workbook", "number": "2", "title": "Freizeit"},
        {"index": 6, "kind": "skip"},
    ]
    labelled = courses.apply_labels(lessons, {"parts": parts})
    assert [(x["title"], x["page_start"]) for x in labelled] == [
        ("1. Guten Tag!", 11),
        ("1. Guten Tag! (workbook)", 41),
        ("2. Freizeit", 21),
        ("Plattform 1", 31),  # the review unit stays after the chapter it follows
        ("2. Freizeit (workbook)", 51),
    ]
    # An unusable answer keeps the split as it was.
    assert courses.apply_labels(lessons, None) == lessons
    assert courses.apply_labels(lessons, {"parts": parts[:2]}) == lessons


def test_claude_gets_whole_chapters_and_the_local_model_a_shorter_cut(
    store: LanguageStore,
) -> None:
    text = "Wort " * 12_000  # 60k characters
    _system, prompt = courses.lesson_prompt(store, "de", "1. Guten Tag!", text)
    assert prompt.count("Wort") == courses.MAX_LESSON_CHARS // 5
    _system, local = courses.lesson_prompt(
        store, "de", "1. Guten Tag!", text, courses.LOCAL_LESSON_CHARS
    )
    assert local.count("Wort") == courses.LOCAL_LESSON_CHARS // 5


@pytest.mark.asyncio
async def test_long_books_are_split_in_overlapping_windows(monkeypatch) -> None:
    import re

    openers = {1: "Lekcja 0", 5: "Lekcja 1", 40: "Lekcja 2", 75: "Lekcja 3", 110: "Lekcja 4"}
    prompts = []

    async def claude(_system, prompt, model="haiku"):
        prompts.append(prompt)
        assert len(prompt) < 40_000
        pages = [int(p) for p in re.findall(r"\[page (\d+)\]", prompt)]
        seen = [{"page": p, "title": t} for p, t in openers.items() if p in pages]
        return json.dumps({"lessons": seen, "last_page": 118 if 118 in pages else max(pages)})

    monkeypatch.setattr(courses, "claude_complete", claude)
    lessons = await courses.ai_split(["x" * 500] * 120, "pl")
    assert len(prompts) >= 4  # several windows, each answered twice
    assert [(x["title"], x["page_start"], x["page_end"]) for x in lessons] == [
        ("Lesson 0", 1, 4),
        ("Lesson 1", 5, 39),
        ("Lesson 2", 40, 74),
        ("Lesson 3", 75, 109),
        ("Lesson 4", 110, 118),
    ]


def test_placeholder_title_takes_the_written_title():
    assert (
        courses.placeholder_title("Lesson 1", "Introducing yourself") == "1. Introducing yourself"
    )
    assert courses.placeholder_title("2. Co to jest?", "Objects") is None
    assert courses.placeholder_title("Lesson 3", "") is None


def test_text_in_place_of_a_list_stays_one_item() -> None:
    lesson = courses.clean_lesson({**LESSON_JSON, "objectives": "You can name rooms"}, "x")
    assert lesson["objectives"] == ["You can name rooms"]


def test_curly_apostrophes_and_articles_match() -> None:
    lesson = {
        "data": {"exercises": [{"type": "fill", "prompt": "___", "answer": "l’eau"}], "grammar": []}
    }
    assert courses.score_exercises(lesson, [{"index": 0, "answer": "l'eau"}])["score"] == 1
    assert courses._norm("l'eau", "fr") == courses._norm("l’eau", "fr") == "eau"
    assert courses._norm("het huis", "nl") == "huis" and courses._norm("de", "de") == "de"


def test_reading_a_book_again_replaces_its_lessons(store: LanguageStore) -> None:
    store.create_course("c1", "pl", "Book", "/tmp/x.pdf")
    rows = [
        {"title": f"Lekcja {n}", "page_start": n, "page_end": n, "text": "x"} for n in (1, 2, 3)
    ]
    store.add_lessons("c1", rows)
    store.add_lessons("c1", rows[:2])
    assert len(store.lessons("c1")) == 2
