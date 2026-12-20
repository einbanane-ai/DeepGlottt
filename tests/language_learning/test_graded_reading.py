from __future__ import annotations

from datetime import UTC, datetime
import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import graded_reading as reading
from deepglottt.language_learning import instructor
from deepglottt.language_learning.store import LanguageStore

WORDS = ["Haus", "groß", "Garten", "Hund", "spielen"]


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            for rank, word in enumerate(WORDS if code == "de" else [f"{code}word"], start=1):
                row = {"rank": rank, "word": word, "pos": "noun", "parts_of_speech": ["noun"],
                       "glosses": [{"text": word.lower(), "tags": [], "pos": "noun"}]}  # fmt: skip
                handle.write(json.dumps(row) + "\n")
    store = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
    store.ensure_seeded("de")
    with store.connect() as conn:  # the learner has started "Haus"
        conn.execute(
            "INSERT INTO cards(lexeme_id, lang, status, introduced_at) VALUES ('de:Haus', 'de', 'learning', ?)",
            (datetime.now(UTC).isoformat(),),
        )
    return store


TEXT = {
    "title": "Das Haus",
    "title_en": "The house",
    "text": "Das Haus ist groß.\n\nIm Garten spielt ein Hund.",
    "translation": "The house is big.\n\nA dog plays in the garden.",
    "glossary": [
        {"form": "Haus", "lemma": "Haus", "meaning": "house"},
        {"form": "Garten", "lemma": "Garten", "meaning": "garden"},
        {"form": "spielt", "lemma": "spielen", "meaning": "plays"},
        {"form": "Katze", "lemma": "Katze", "meaning": "cat"},
    ],
    "questions": [
        {"prompt": "How is the house?", "choices": ["big", "small"], "answer": "big"},
        {"prompt": "Who plays?", "choices": ["a dog", "a cat"], "answer": "a dog"},
        {"prompt": "Where?", "choices": ["garden", "kitchen"], "answer": "garden"},
        {"prompt": "Broken", "choices": ["x"], "answer": "y"},
    ],
}


def test_prompt_uses_known_and_next_words(store) -> None:
    _system, prompt, level = reading.reading_prompt(store, "de", "food")
    assert "Words they already know (use many of them): Haus." in prompt
    assert "New words to introduce naturally (use each once): groß, Garten, Hund." in prompt
    assert "Topic: food, cooking and eating out." in prompt
    assert f"about {reading.WORDS_BY_LEVEL[level]} words" in prompt


def test_clean_reading_keeps_only_forms_in_the_text_and_valid_questions() -> None:
    cleaned = reading.clean_reading(TEXT, "de")
    assert [g["form"] for g in cleaned["glossary"]] == ["Haus", "Garten", "spielt"]
    assert len(cleaned["questions"]) == 3
    assert reading.clean_reading({"text": "kurz"}, "de") is None


@pytest.mark.asyncio
async def test_reading_is_written_linked_checked_and_queues_words(store, monkeypatch) -> None:
    async def claude(_system, _prompt):
        return json.dumps(TEXT)

    monkeypatch.setattr(reading, "claude_complete", claude)
    made = await reading.make_reading(store, "de", "daily")
    by_form = {g["form"]: g for g in made["glossary"]}
    assert by_form["Haus"]["lexeme_id"] == "de:Haus" and by_form["Haus"]["status"] == "learning"
    assert by_form["spielt"]["lexeme_id"] == "de:spielen" and by_form["spielt"]["status"] is None

    assert reading.queue_words(store, "de", ["de:spielen", "fr:frword", "de:Haus"]) == 1
    assert reading.get_reading(store, made["id"])["glossary"][2]["status"] == "queued"

    two_of_three = [
        {"index": 0, "answer": "big"},
        {"index": 1, "answer": "a dog"},
        {"index": 2, "answer": "kitchen"},
    ]
    assert reading.check_reading(store, made["id"], two_of_three)["passed"] is True
    assert reading.recent_readings(store, "de")[0]["passed"] is True


@pytest.mark.asyncio
async def test_without_any_model_the_error_is_clear(store, monkeypatch) -> None:
    async def nothing(*_a, **_k):
        return None

    async def broken(*_a, **_k):
        raise RuntimeError("offline")

    monkeypatch.setattr(reading, "claude_complete", nothing)
    monkeypatch.setattr("deepglottt.services.llm.complete", broken)
    with pytest.raises(ValueError, match="could not be written"):
        await reading.make_reading(store, "de")


@pytest.mark.asyncio
async def test_a_plan_reading_session_opens_once_and_ticks_off(store, monkeypatch) -> None:
    async def claude(_system, _prompt):
        return json.dumps(TEXT)

    monkeypatch.setattr(reading, "claude_complete", claude)
    instructor.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target) "
            "VALUES ('r1', 'de', ?, 1, 1, 'reading', 'Read', '', 20, 'food')",
            (datetime.now(UTC).date().isoformat(),),
        )
    first = await reading.make_reading(store, "de", session_id="r1")
    assert first["topic"] == "food"
    assert (await reading.make_reading(store, "de", session_id="r1"))["id"] == first["id"]
    assert (
        instructor.session_link("de", "reading", "food", "r1")
        == "/languages/de?tab=read&reading=r1"
    )
    reading.check_reading(
        store,
        first["id"],
        [{"index": i, "answer": q["answer"]} for i, q in enumerate(TEXT["questions"][:3])],
    )
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='r1'").fetchone()[0]


def test_rules_plan_includes_reading_days(store) -> None:
    plan = instructor.rules_plan(store, "de", {"weeks": 1}, 8, [])
    assert [d["kind"] for d in plan["days"]].count("reading") == 2


def test_coverage_counts_unknown_glossary_words() -> None:
    glossary = [
        {"form": "Haus", "status": "learning"},
        {"form": "Garten", "status": None},
        {"form": "spielt", "status": "queued"},
    ]
    # 9 running words, 2 unknown (Garten, spielt).
    assert reading.coverage(TEXT["text"], glossary, "de") == round(1 - 2 / 9, 3)
    assert reading.coverage("猫が好き。猫だ。", [{"form": "猫", "status": None}], "ja") == round(
        1 - 2 / 6, 3
    )
    assert reading.coverage("", [], "de") is None


@pytest.mark.asyncio
async def test_new_words_aim_at_high_coverage(store) -> None:
    _system, prompt, _level = reading.reading_prompt(store, "de", "food")
    assert "about 97% of the running words are familiar" in prompt
    assert reading.new_word_count(80) == 2 and reading.new_word_count(280) == 4


@pytest.mark.asyncio
async def test_series_continue_with_the_same_story(store, monkeypatch) -> None:
    prompts: list[str] = []

    async def claude(_system, prompt):
        prompts.append(prompt)
        return json.dumps({**TEXT, "title": f"Teil {len(prompts)}"})

    monkeypatch.setattr(reading, "claude_complete", claude)
    first = await reading.make_reading(store, "de", reading.SERIES)
    assert (first["series"], first["part"]) == (first["id"], 1)
    assert "part 1 of a story series" in prompts[0] and "Topic:" not in prompts[0]
    assert first["coverage"] is not None and first["coverage_now"] is not None
    second = await reading.make_reading(store, "de", continue_from=first["id"])
    assert (second["series"], second["part"]) == (first["id"], 2)
    assert "part 2 of a story series" in prompts[1] and "Part 1: Teil 1:" in prompts[1]
    assert "Reuse these words from earlier parts: Garten, spielen" in prompts[1]
    third = await reading.make_reading(store, "de", reading.SERIES)  # the plan's "series" target
    assert third["part"] == 3
    plain = await reading.make_reading(store, "de", "daily")
    assert plain["series"] is None and plain["part"] is None
    with pytest.raises(ValueError, match="not part of a series"):
        await reading.make_reading(store, "de", continue_from=plain["id"])
