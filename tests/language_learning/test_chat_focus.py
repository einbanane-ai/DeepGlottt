from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError
import pytest

from deepglottt.core.turn_request import TurnRequest
from deepglottt.language_learning import chat_focus
from deepglottt.language_learning.store import LanguageStore

LESSON = {
    "id": "book-1",
    "title": "Guten Tag",
    "passed": False,
    "data": {
        "summary": "Greetings.",
        "grammar": [{"point": "sein", "explanation": "to be"}],
        "vocabulary": [{"word": "Tag", "meaning": "day"}],
    },
}


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LanguageStore:
    monkeypatch.setattr(
        chat_focus, "book_lessons", lambda _store, code: [LESSON] if code == "de" else []
    )
    return LanguageStore(tmp_path / "languages.db")


def test_the_prompt_names_the_language_level_and_picked_lessons(store) -> None:
    store.update_profile("de", {"active": True, "level": "A2"})
    alone = chat_focus.focus_prompt("de", store)
    assert "German" in alone and "A2" in alone and "Guten Tag" not in alone
    full = chat_focus.focus_prompt("de:book-1,gone", store)
    assert "Guten Tag" in full and "sein" in full and "Tag = day" in full
    assert chat_focus.focus_prompt("xx", store) == ""
    # A lesson of another language isn't brought along.
    assert "Guten Tag" not in chat_focus.focus_prompt("pl:book-1", store)


def test_the_menu_lists_studied_languages_and_marks_the_current_lesson(store) -> None:
    store.update_profile("de", {"active": True})
    store.update_profile("pl", {"active": False})
    found = {x["code"]: x for x in chat_focus.choices(store)["languages"]}
    assert "pl" not in found
    assert found["de"]["lessons"] == [
        {"id": "book-1", "title": "Guten Tag", "passed": False, "current": True}
    ]


@pytest.mark.parametrize("value", ["de", "de:a-1,b_2", ""])
def test_a_turn_accepts_a_focus(value) -> None:
    assert TurnRequest(content="hi", study_focus=value).study_focus == value


@pytest.mark.parametrize("value", ["german", "de:", "de:a b", "de:1,2,3,4,5,6"])
def test_a_turn_refuses_a_malformed_focus(value) -> None:
    with pytest.raises(ValidationError):
        TurnRequest(content="hi", study_focus=value)
