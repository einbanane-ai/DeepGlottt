from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
import sqlite3

import pytest

from deepglottt.language_learning import journal, own_material, service
from deepglottt.language_learning.store import LanguageStore, lexeme_id


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    return LanguageStore(tmp_path / "languages.db")  # the real starter decks


def test_forms_lead_to_their_word(store) -> None:
    store.ensure_seeded("de")
    found = own_material.Resolver(store, "de")
    assert found.resolve("ging")["word"] == "gehen"
    assert found.resolve("Häusern")["word"] == "Haus"
    past_deck = found.resolve("Schublade")
    assert past_deck["id"] is None and past_deck["rank"] > 3000 and "drawer" in past_deck["meaning"]
    store.ensure_seeded("pl")
    assert own_material.Resolver(store, "pl").resolve("poszedł")["word"] == "pójść"


def test_japanese_text_is_split_and_conjugations_undone(store) -> None:
    store.ensure_seeded("ja")
    resolver = own_material.Resolver(store, "ja")
    assert "食べる" in own_material.ja_candidates("食べました")
    assert "書く" in own_material.ja_candidates("書きます")
    words = [
        resolver.resolve(t)["word"] for t in own_material.tokens(resolver, "私は本を読みました。")
    ]
    assert "本" in words and "読む" in words


def test_analyze_lists_unknown_words_with_their_sentence(store) -> None:
    store.ensure_seeded("de")
    store.set_status(lexeme_id("de", "Haus"), "de", "known", datetime.now(UTC))
    text = "Das Haus ist alt. Die Schublade klemmt, und der Schlüssel ging verloren."
    result = own_material.analyze(store, "de", text)
    words = {w["word"]: w for w in result["words"]}
    assert "Haus" not in words
    assert (
        words["Schublade"]["sentence"] == "Die Schublade klemmt, und der Schlüssel ging verloren."
    )
    assert words["gehen"]["seen_as"] == ["ging"]
    assert 0 < result["known_share"] < 1


def test_adding_words_queues_them_with_their_sentence(store) -> None:
    store.ensure_seeded("de")
    result = own_material.add_words(
        store,
        "de",
        [
            {"word": "Schublade", "sentence": "Die Schublade klemmt."},
            {"word": "gehen", "sentence": ""},
        ],
        "Mein Buch",
    )
    assert result == {"added": 2, "queued": 2}
    queue = service.queue(store, "de", "UTC")
    first = queue["cards"][0]
    assert first["word"] in ("Schublade", "gehen")
    drawer = next(c for c in queue["cards"] if c["word"] == "Schublade")
    assert drawer["contexts"] == [{"text": "Die Schublade klemmt.", "source": "Mein Buch"}]
    assert drawer["glosses"][0]["text"].startswith("drawer")


def _koreader_db(path: Path) -> bytes:
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE title (id INTEGER PRIMARY KEY, name TEXT UNIQUE, filter INTEGER DEFAULT 1);"
        "CREATE TABLE vocabulary (word TEXT PRIMARY KEY, title_id INTEGER, create_time INTEGER, "
        "review_time INTEGER, due_time INTEGER, review_count INTEGER DEFAULT 0, prev_context TEXT, "
        "next_context TEXT, streak_count INTEGER DEFAULT 0, highlight TEXT);"
        "INSERT INTO title(id, name) VALUES (1, 'Der Process');"
        "INSERT INTO vocabulary(word, title_id, create_time, prev_context, next_context) VALUES "
        "('verhaftet', 1, 1, 'Jemand musste Josef K. verleumdet haben, denn ohne dass er etwas Böses getan hätte, wurde er eines Morgens ', '. Die Köchin kam nicht.'),"
        "('Köchin', 1, 2, 'Er wartete. Die ', ' der Frau Grubach kam nicht.');"
    )
    conn.commit()
    conn.close()
    return path.read_bytes()


def _kindle_db(path: Path) -> bytes:
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE WORDS (id TEXT PRIMARY KEY, word TEXT, stem TEXT, lang TEXT);"
        "CREATE TABLE LOOKUPS (id TEXT PRIMARY KEY, word_key TEXT, book_key TEXT, usage TEXT, timestamp INTEGER);"
        "CREATE TABLE BOOK_INFO (id TEXT PRIMARY KEY, title TEXT, lang TEXT);"
        "INSERT INTO WORDS VALUES ('fr:yeux', 'yeux', 'œil', 'fr'), ('en:door', 'door', 'door', 'en');"
        "INSERT INTO BOOK_INFO VALUES ('b1', 'Le Petit Prince', 'fr');"
        "INSERT INTO LOOKUPS VALUES ('1', 'fr:yeux', 'b1', 'On ne voit bien qu''avec le cœur. L''essentiel est invisible pour les yeux.', 1),"
        "('2', 'en:door', 'b1', 'The door.', 2);"
    )
    conn.commit()
    conn.close()
    return path.read_bytes()


def test_koreader_lookups_with_their_sentence(store, tmp_path) -> None:
    result = own_material.lookups(store, "de", _koreader_db(tmp_path / "vocab.sqlite3"))
    assert result["kind"] == "koreader" and result["looked_up"] == 2
    words = {w["word"]: w for w in result["words"]}
    assert words["verhaften"]["sentence"].endswith("wurde er eines Morgens verhaftet.")
    assert words["verhaften"]["book"] == "Der Process"
    assert "Köchin" in words


def test_kindle_lookups_keep_only_the_language(store, tmp_path) -> None:
    result = own_material.lookups(store, "fr", _kindle_db(tmp_path / "vocab.db"))
    assert result["kind"] == "kindle" and result["looked_up"] == 1
    assert result["words"][0]["word"] == "œil"
    with pytest.raises(ValueError):
        own_material.lookups(store, "fr", b"not a database")


def test_subtitles_pre_teach_the_useful_words(store) -> None:
    srt = (
        "1\n00:00:01,000 --> 00:00:02,000\n<i>Où est la clé ?</i>\n\n"
        "2\n00:00:03,000 --> 00:00:04,500\n- La clé est sur l'étagère.\n- Merci.\n\n"
    )
    assert own_material.subtitle_text(srt) == "Où est la clé ?\nLa clé est sur l'étagère. Merci."
    result = own_material.subtitles(store, "fr", srt)
    assert result["lines"] == 2 and any(w["word"] == "clé" for w in result["preteach"])


def test_keep_a_pasted_text_as_a_reading(store) -> None:
    from deepglottt.language_learning import graded_reading

    store.ensure_seeded("de")
    text = "Die Schublade klemmt."
    result = own_material.analyze(store, "de", text)
    reading_id = own_material.keep_as_reading(store, "de", "Küche", text, result["words"])
    reading = graded_reading.get_reading(store, reading_id)
    assert reading["title"] == "Küche" and reading["text"] == text
    assert any(g["lemma"] == "Schublade" for g in reading["glossary"])


def test_journal_saves_then_corrects_and_logs(store, monkeypatch) -> None:
    store.ensure_seeded("de")

    async def offline(*_a, **_k):
        return {}

    monkeypatch.setattr(journal, "correct", offline)
    saved = asyncio.run(journal.write(store, "de", "Ich habe gestern ins Kino gegangen."))
    assert saved["pending"] and saved["feedback"] is None

    async def tutor(*_a, **_k):
        return {
            "correct": False,
            "corrected": "Ich bin gestern ins Kino gegangen.",
            "issues": [
                {
                    "type": "verb_form",
                    "wrong": "habe",
                    "right": "bin",
                    "why": "Movement takes sein.",
                    "interference": None,
                }
            ],
            "note": "Good.",
        }

    monkeypatch.setattr(journal, "correct", tutor)
    fixed = asyncio.run(journal.recorrect(store, saved["id"]))
    assert fixed["feedback"]["corrected"] == "Ich bin gestern ins Kino gegangen."
    assert store.mistakes("de")[0]["right"] == "bin"
    assert journal.entries(store, "de")[0]["id"] == saved["id"]
    with pytest.raises(ValueError):
        asyncio.run(journal.write(store, "de", "   "))


def test_ambiguous_forms_pick_the_likely_word(store) -> None:
    for code in ("de", "fr", "nl"):
        store.ensure_seeded(code)
    de = own_material.Resolver(store, "de")
    assert de.resolve("einen")["word"] == "ein"
    assert de.resolve("leer")["word"] == "leer"
    assert de.resolve("Laden", noun=True)["word"] == "Laden"
    fr = own_material.Resolver(store, "fr")
    assert fr.resolve("as")["word"] == "avoir"
    assert fr.resolve("dans")["word"] == "dans" and fr.resolve("tu")["word"] == "tu"
    assert own_material.Resolver(store, "nl").resolve("huis")["word"] == "huis"


def test_old_subtitle_encodings_are_read() -> None:
    decode = own_material.decode_subtitles
    assert decode("Zażółć gęślą".encode("cp1250"), "pl") == "Zażółć gęślą"
    assert decode("Schöne Grüße".encode("cp1252"), "de") == "Schöne Grüße"
    assert decode("こんにちは".encode("cp932"), "ja") == "こんにちは"
    assert decode("こんにちは".encode("euc_jp"), "ja") == "こんにちは"
    assert decode("Grüße".encode("utf-16"), "de") == "Grüße"
    assert decode(b"\xef\xbb\xbfhallo", "de") == "hallo"


def test_a_vocabulary_file_with_other_columns_is_refused(store, tmp_path) -> None:
    path = tmp_path / "vocab.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE vocabulary (something TEXT)")
    conn.commit()
    conn.close()
    with pytest.raises(ValueError):
        own_material.read_vocabulary(path.read_bytes(), "de")
