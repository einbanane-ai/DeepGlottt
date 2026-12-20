from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from deepglottt.language_learning import script_track
from deepglottt.language_learning.store import LanguageStore, lexeme_id


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    return LanguageStore(tmp_path / "languages.db")  # the real starter deck


def test_the_data_has_every_kana_and_the_decks_kanji() -> None:
    table = script_track.data()
    assert len(table["kana"]) == 92 and all(k["strokes"] for k in table["kana"])
    rest = table["kanji"]["休"]
    assert len(rest["strokes"]) == 6 and rest["on"] == ["キュウ"]
    assert [(p["char"], p["radical"], p["meanings"][0]) for p in rest["parts"]] == [
        ("亻", True, "person"),
        ("木", False, "tree"),
    ]


def test_kanji_follow_the_learners_words(store) -> None:
    store.ensure_seeded("ja")
    empty = script_track.overview(store)
    assert empty["kanji"] == [] and empty["kana_learned"] == 0 and empty["coming"]
    now = datetime.now(UTC)
    store.set_status(lexeme_id("ja", "毎日"), "ja", "known", now)
    store.set_status(lexeme_id("ja", "kana:あ"), "ja", "known", now)
    found = script_track.overview(store)
    assert [k["char"] for k in found["kanji"]] == ["毎", "日"]
    assert found["kanji"][0]["words"] == ["毎日"] and found["kanji"][0]["known"]
    assert found["kana_learned"] == 1
    assert "日" not in {c["char"] for c in found["coming"]}


def test_character_detail_and_practice(store) -> None:
    detail = script_track.character(store, "語")
    assert detail["kind"] == "kanji" and len(detail["strokes"]) == 14
    assert any(w["word"] == "日本語" for w in detail["words"])
    assert script_track.character(store, "か")["romaji"] == "ka"
    first = script_track.record(store, "語", 2)
    assert (first["drawn"], first["clean"]) == (1, 0)
    script_track.record(store, "語", 0)
    practice = script_track.character(store, "語")["practice"]
    assert practice["drawn"] == 2 and practice["clean"] == 1
    with pytest.raises(KeyError):
        script_track.record(store, "x", 0)
