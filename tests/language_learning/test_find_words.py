"""Looking many words up at once (glossaries) finds what looking them up one by one does."""

from pathlib import Path

from deepglottt.language_learning.store import LanguageStore, lexeme_id


def test_find_words_prefers_the_exact_spelling_then_any_case(tmp_path: Path) -> None:
    store = LanguageStore(tmp_path / "languages.db")
    store.ensure_seeded("de")
    found = store.find_words("de", ["Haus", "HAUS", "nichtdabei", "Haus"])
    assert found == {"Haus": lexeme_id("de", "Haus"), "HAUS": lexeme_id("de", "Haus")}
    assert store.find_words("de", []) == {}


def test_find_words_reads_japanese_by_reading(tmp_path: Path) -> None:
    store = LanguageStore(tmp_path / "languages.db")
    store.ensure_seeded("ja")
    word = next(
        w for w in store.words("ja", limit=200)[0] if w.get("reading") not in (None, w["word"])
    )
    assert store.find_words("ja", [word["reading"]]).get(word["reading"])
