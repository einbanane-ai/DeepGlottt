from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from deepglottt.language_learning import grammar_compare as gc
from deepglottt.language_learning.store import LanguageStore


def points(*names: str) -> list[dict]:
    return [
        {"point": n, "explanation": "Masculine nouns take a different case here."} for n in names
    ]


def test_topics_come_from_point_names_only() -> None:
    assert gc.topics_for(points("Accusative case with articles", "Verb position in the sentence")) == [
        "case", "articles", "word_order"]  # fmt: skip
    assert gc.topics_for(points("Formal Sie vs. informal du")) == ["polite_you"]
    assert gc.topics_for(points("Imperfective vs. perfective aspect in the past")) == ["aspect"]
    assert gc.topics_for(points("Ja-/Nein-Frage (yes/no question)")) == ["yes_no_questions"]
    # Explanations mention cases and genders in passing; possessive articles aren't "the"/"a".
    assert (
        gc.topics_for(points("Present tense of mieć", "Possessive articles mein and meine")) == []
    )
    assert gc.topics_for(points("Polite requests with Konjunktiv II")) == []
    many = points("Dative case", "Gender of nouns", "Definite article", "Word order", "Aspect")
    assert len(gc.topics_for(many)) == gc.MAX_TOPICS


def test_shipped_facts_cover_the_decks_and_mark_supplements() -> None:
    data = gc.facts()
    assert "CC BY 4.0" in data["source"]
    for code in ("de", "fr", "pl", "nl", "ja", "en"):
        assert set(data["languages"][code]) == set(data["topics"])
    assert data["languages"]["de"]["gender"] == {"label": "three genders", "source": "wals:30A-3"}
    assert data["languages"]["en"]["gender"]["source"] == "supplement"  # WALS counts he/she/it
    assert data["languages"]["pl"]["articles"]["label"] == "no articles"


def test_comparison_and_facts_note() -> None:
    rows = gc.comparison("de", ["en", "pl", "nl", "no"], ["case", "gender"])
    assert [r["topic"] for r in rows] == ["case", "gender"]
    assert [o["lang"] for o in rows[0]["others"]] == ["en", "pl", "nl"]  # no Norwegian facts
    note = gc.facts_note(rows).splitlines()
    assert note[0].startswith("Cases: German has 4 cases")
    assert "Polish: 7 cases." in note[0]
    assert note[1].startswith("Gender: German has three genders, like Polish.")


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    s = LanguageStore(tmp_path / "languages.db", seed_dir=tmp_path / "seed")
    s.update_learner({"fluent": ["en"]})
    for code in ("de", "fr", "pl", "ja", "nl"):
        s.update_profile(code, {"active": code in {"de", "pl"}})
    s.create_course("c1", "de", "Netzwerk", str(tmp_path / "book.pdf"))
    s.add_lessons("c1", [{"title": "Guten Appetit!", "page_start": 1, "page_end": 9, "text": ""}])
    s.update_lesson("c1-1", status="ready", data={"title": "Guten Appetit!", "grammar": points(
        "Accusative case with articles")})  # fmt: skip
    return s


def test_lesson_note_from_facts_without_claude(store: LanguageStore, monkeypatch) -> None:
    async def offline(system: str, prompt: str, model: str = "haiku") -> None:
        return None

    monkeypatch.setattr("deepglottt.language_learning.tutor.claude_complete", offline)
    result = asyncio.run(gc.lesson_comparison(store, store.lesson("c1-1"), "de"))
    assert result["source"] == "facts"
    assert [r["topic"] for r in result["topics"]] == ["case", "articles"]
    assert [o["lang"] for o in result["topics"][0]["others"]] == ["en", "pl"]
    assert result["note"].startswith("Cases: German has 4 cases")
    assert "comparison" not in store.lesson("c1-1")["data"]  # only Claude's notes are kept


def test_claude_note_is_cached_until_the_facts_change(store: LanguageStore, monkeypatch) -> None:
    calls: list[str] = []

    async def claude(system: str, prompt: str, model: str = "haiku") -> str:
        calls.append(prompt)
        return 'Note: "Like Polish, German has cases, but only four."'

    monkeypatch.setattr("deepglottt.language_learning.tutor.claude_complete", claude)
    first = asyncio.run(gc.lesson_comparison(store, store.lesson("c1-1"), "de"))
    assert first == {
        **first,
        "source": "claude",
        "note": "Like Polish, German has cases, but only four.",
    }
    assert "Polish: 7 cases" in calls[0]
    assert "ONLY the facts given" in gc.note_prompt(first["topics"], [], ["en"])[0]
    asyncio.run(gc.lesson_comparison(store, store.lesson("c1-1"), "de"))
    assert len(calls) == 1
    store.update_profile("fr", {"active": True})  # another language to compare with
    asyncio.run(gc.lesson_comparison(store, store.lesson("c1-1"), "de"))
    assert len(calls) == 2


def test_no_topics_no_note(store: LanguageStore) -> None:
    store.update_lesson("c1-1", data={"grammar": points("Present tense of essen")})
    assert asyncio.run(gc.lesson_comparison(store, store.lesson("c1-1"), "de")) == {
        "topics": [], "note": None, "source": None}  # fmt: skip
