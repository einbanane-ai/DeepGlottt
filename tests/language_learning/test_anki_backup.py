from __future__ import annotations

from datetime import UTC, datetime
import io
from pathlib import Path
import sqlite3
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import anki, backup
from deepglottt.language_learning.store import LanguageStore, lexeme_id


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    return LanguageStore(tmp_path / "a" / "languages.db")


def _status(store: LanguageStore, ident: str) -> str | None:
    with store.connect() as conn:
        row = conn.execute("SELECT status FROM cards WHERE lexeme_id=?", (ident,)).fetchone()
    return row["status"] if row else None


def test_fields_are_cleaned() -> None:
    assert anki._clean("<b>der&nbsp;Hund</b>[sound:hund.mp3]") == "der Hund"
    assert anki._clean("{{c1::Haus::building}} ist alt<br>") == "Haus ist alt"
    assert anki._clean("漢字[かんじ]を 読[よ]む") == "漢字を読む"
    assert anki._candidate("der Hund", "de") == "Hund"
    assert anki._candidate("l'école", "fr") == "école"
    assert anki._candidate("Das ist ein langer Satz hier.", "de") is None


def test_export_then_import_round_trip(store, tmp_path) -> None:
    store.ensure_seeded("de")
    now = datetime.now(UTC)
    for word, status in (("Haus", "known"), ("gehen", "learning"), ("Stadt", "learning")):
        store.set_status(lexeme_id("de", word), "de", status, now)
    blob, count = anki.export(store, "de", "DeepGlottt::German")
    assert count == 3
    archive = zipfile.ZipFile(io.BytesIO(blob))
    assert set(archive.namelist()) == {"collection.anki2", "media"}
    package = anki.read_package(blob)
    assert package["decks"] == ["DeepGlottt::German"]
    assert {n["fields"][0] for n in package["notes"]} == {"Haus", "gehen", "Stadt"}

    other = LanguageStore(tmp_path / "b" / "languages.db")
    preview = anki.preview(other, "de", blob, "deepglottt-de.apkg")
    assert preview["matched"] == 3 and preview["fields"] == ["Word"]
    assert preview["counts"] == {"known": 0, "learning": 0, "new": 3}  # exported as new cards
    result = anki.apply(other, "de", preview["token"])
    assert result["queued"] == 3
    with pytest.raises(ValueError):
        anki.apply(other, "de", preview["token"])  # used up


def _modern_package(rows: list[tuple[str, str, int, int, int]]) -> bytes:
    """A deck as Anki 2.1.50+ writes it: collection.anki21b, zstd, notetypes/fields tables."""
    import zstandard

    conn = sqlite3.connect(":memory:")
    conn.executescript(
        "CREATE TABLE notetypes (id INTEGER PRIMARY KEY, name TEXT);"
        "CREATE TABLE fields (ntid INTEGER, ord INTEGER, name TEXT);"
        "CREATE TABLE decks (id INTEGER PRIMARY KEY, name TEXT);"
        "CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER, mod INTEGER, usn INTEGER,"
        " tags TEXT, flds TEXT, sfld TEXT, csum INTEGER, flags INTEGER, data TEXT);"
        "CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER, did INTEGER, ord INTEGER, mod INTEGER,"
        " usn INTEGER, type INTEGER, queue INTEGER, due INTEGER, ivl INTEGER, factor INTEGER, reps INTEGER,"
        " lapses INTEGER, left INTEGER, odue INTEGER, odid INTEGER, flags INTEGER, data TEXT);"
        "INSERT INTO notetypes VALUES (7, 'Basic (and reversed)');"
        "INSERT INTO fields VALUES (7, 0, 'English'), (7, 1, 'Français'), (7, 2, 'Phrase');"
        "INSERT INTO decks VALUES (1, 'Default'), (2, 'Français\x1fVocabulaire');"
    )
    for i, (english, french, card_type, queue, ivl) in enumerate(rows, start=1):
        sentence = f"Je vois {french} là-bas." if i == 1 else ""
        conn.execute(
            "INSERT INTO notes VALUES (?,?,7,0,0,'',?,?,0,0,'')",
            (i, f"g{i}", "\x1f".join([english, french, sentence]), english),
        )
        conn.execute(
            "INSERT INTO cards VALUES (?,?,2,0,0,0,?,?,0,?,2500,0,0,0,0,0,0,'')",
            (i, i, card_type, queue, ivl),
        )
    data = conn.serialize()
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        archive.writestr("collection.anki21b", zstandard.ZstdCompressor().compress(data))
        archive.writestr("collection.anki2", b"please update Anki")
    return raw.getvalue()


def test_modern_deck_picks_the_word_field_and_keeps_progress(store) -> None:
    blob = _modern_package(
        [
            ("house", "la maison", 2, 2, 60),  # mature review -> known
            ("cat", "le chat", 2, 2, 5),  # young review -> learning
            ("key", "la clé", 0, 0, 0),  # new -> queued
            ("dog", "le chien", 0, -1, 0),  # suspended -> left out
            ("hmm", "zzqx", 0, 0, 0),  # not a word -> unmatched
        ]
    )
    preview = anki.preview(store, "fr", blob)
    assert preview["decks"] == ["Français::Vocabulaire"]
    assert preview["fields"] == ["Français"]
    assert preview["counts"] == {"known": 1, "learning": 1, "new": 1}
    assert preview["unmatched"] == 1
    result = anki.apply(store, "fr", preview["token"])
    assert result == {"known": 1, "learning": 1, "queued": 1, "kept": 0}
    assert _status(store, lexeme_id("fr", "maison")) == "known"
    assert _status(store, lexeme_id("fr", "chat")) == "learning"
    from deepglottt.language_learning import own_material

    contexts = own_material.contexts(store, [lexeme_id("fr", "maison")])
    assert contexts[lexeme_id("fr", "maison")][0]["text"] == "Je vois la maison là-bas."


def test_bad_packages_are_refused(store) -> None:
    with pytest.raises(ValueError):
        anki.preview(store, "de", b"not a zip")
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("media", "{}")
    with pytest.raises(ValueError):
        anki.preview(store, "de", empty.getvalue())
    with pytest.raises(ValueError):
        anki.export(store, "de", "x")  # nothing started yet


def test_backup_and_restore(store) -> None:
    store.ensure_seeded("de")
    store.set_status(lexeme_id("de", "Haus"), "de", "known", datetime.now(UTC))
    copy = backup.snapshot(store)
    blob = copy.read_bytes()
    copy.unlink()
    copy.parent.rmdir()
    with store.connect() as conn:
        conn.execute("DELETE FROM cards")
    assert _status(store, lexeme_id("de", "Haus")) is None
    result = backup.restore(store, blob)
    assert result["words"] == 1 and result["languages"] == ["de"]
    assert _status(store, lexeme_id("de", "Haus")) == "known"
    kept = store.db_path.with_name(result["kept"])
    assert kept.exists()
    with sqlite3.connect(kept) as conn:
        assert conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 0
    with pytest.raises(ValueError):
        backup.restore(store, b"SQLite format 3\x00 but not really")
    with pytest.raises(ValueError):
        backup.restore(store, b"")


def test_routes(store, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    store.ensure_seeded("de")
    store.set_status(lexeme_id("de", "Haus"), "de", "learning", datetime.now(UTC))
    exported = client.get("/api/languages/de/anki/export")
    assert (
        exported.status_code == 200
        and "deepglottt-de.apkg" in exported.headers["content-disposition"]
    )
    preview = client.post(
        "/api/languages/de/anki/preview",
        files={"file": ("d.apkg", exported.content, "application/octet-stream")},
    ).json()
    assert preview["matched"] == 1
    assert (
        client.post("/api/languages/de/anki/import", json={"token": preview["token"]}).json()[
            "kept"
        ]
        == 1
    )
    downloaded = client.get("/api/languages/backup")
    assert downloaded.status_code == 200 and downloaded.content.startswith(b"SQLite format 3")
    assert "deepglottt-backup-" in downloaded.headers["content-disposition"]
    restored = client.post(
        "/api/languages/backup/restore", files={"file": ("b.db", downloaded.content)}
    )
    assert restored.status_code == 200 and restored.json()["words"] == 1
    assert (
        client.post("/api/languages/backup/restore", files={"file": ("b.db", b"nope")}).status_code
        == 400
    )


def test_words_in_review_keep_their_schedule(store) -> None:
    """They used to be marked as started without a due date, so they never came up again."""
    result = anki.apply(
        store,
        "fr",
        anki.preview(store, "fr", _modern_package([("cat", "le chat", 2, 2, 5)]))["token"],
    )
    assert result["learning"] == 1
    card = store.lexeme(lexeme_id("fr", "chat"))["card"]
    assert card["state"] == "review" and card["due"] and card["stability"] == 5
    assert store.due_count("fr", datetime.now(UTC)) == 1


def test_started_words_without_a_due_date_are_repaired(store) -> None:
    store.ensure_seeded("fr")
    ident = lexeme_id("fr", "chat")
    store.set_status(ident, "fr", "learning", datetime.now(UTC))
    with store.connect() as conn:
        conn.execute("UPDATE cards SET state=NULL, due=NULL")
    assert store.due_count("fr", datetime.now(UTC)) == 0
    assert LanguageStore(store.db_path).due_count("fr", datetime.now(UTC)) == 1


def test_a_huge_collection_is_refused_and_leaves_nothing_behind(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(anki, "MAX_COLLECTION", 1000)
    monkeypatch.setattr(anki.tempfile, "tempdir", str(tmp_path))
    with pytest.raises(ValueError, match="too large"):
        anki.read_package(_modern_package([("cat", "le chat", 2, 2, 5)]))
    assert not list(tmp_path.glob("deepglottt-anki-*"))
