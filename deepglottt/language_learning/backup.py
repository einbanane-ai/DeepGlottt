"""Backups of the learner's data: one file with every word, review, plan, reading, journal entry
and score (the language database). Textbook PDFs are not in it; they can be added again.

A backup is a consistent copy made with SQLite's backup API while the app runs. Restoring checks
that the file is a DeepGlottt language database, keeps the current one next to it
(``languages.db.before-restore-<time>``), then copies the backup in place, again with the backup
API, so open connections stay valid.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import sqlite3
import tempfile

from deepglottt.language_learning.store import LanguageStore

REQUIRED = {"lexemes", "cards", "reviews", "practice"}
MAX_RESTORE = 500 * 1024 * 1024


def snapshot(store: LanguageStore) -> Path:
    """A consistent copy of the language database in a temporary file (the caller deletes it)."""
    target = Path(tempfile.mkdtemp(prefix="deepglottt-backup-")) / "languages.db"
    with store.connect() as conn:
        destination = sqlite3.connect(target)
        try:
            conn.backup(destination)
        finally:
            destination.close()
    return target


def backup_name() -> str:
    return f"deepglottt-backup-{datetime.now(UTC).strftime('%Y-%m-%d')}.db"


def _check(path: Path) -> dict:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tables = {
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if not REQUIRED <= tables:
                raise ValueError("That file isn't a DeepGlottt backup.")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("That backup is damaged.")
            words = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
            reviews = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            langs = [r[0] for r in conn.execute("SELECT DISTINCT lang FROM cards ORDER BY lang")]
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise ValueError("That file isn't a DeepGlottt backup.") from exc
    return {"words": words, "reviews": reviews, "languages": langs}


def restore(store: LanguageStore, blob: bytes) -> dict:
    """Replace the language data with a backup; the current data is kept beside it first."""
    if not blob:
        raise ValueError("The file is empty.")
    if len(blob) > MAX_RESTORE:
        raise ValueError("That file is too large.")
    folder = Path(tempfile.mkdtemp(prefix="deepglottt-restore-"))
    incoming = folder / "languages.db"
    try:
        incoming.write_bytes(blob)
        summary = _check(incoming)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        kept = store.db_path.with_name(f"{store.db_path.name}.before-restore-{stamp}")
        with store.connect() as live:
            safety = sqlite3.connect(kept)
            try:
                live.backup(safety)
            finally:
                safety.close()
            source = sqlite3.connect(incoming)
            try:
                source.backup(live)
            finally:
                source.close()
        # A backup from an older version gets today's tables and columns, and the starter decks
        # are checked again on next use.
        store.__init__(store.db_path, store.seed_dir)
        return {**summary, "kept": kept.name}
    finally:
        for item in folder.iterdir():
            item.unlink()
        folder.rmdir()
