"""SQLite persistence for language profiles, words, FSRS cards and reviews.

One database per workspace: ``<workspace>/languages/languages.db``. Seed words
are imported lazily from ``data/seed/<code>.jsonl.gz`` the first time a
language is used, and re-imported when the bundled seed version changes.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading

from deepglottt.language_learning.languages import DEFAULT_PROFILES, LANGUAGES, require_language
from deepglottt.language_learning.srs import CardState

SEED_DIR = Path(__file__).with_name("data") / "seed"
PLACEMENT_INTRODUCED = "2000-01-01T00:00:00+00:00"

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    lang TEXT PRIMARY KEY,
    active INTEGER NOT NULL DEFAULT 1,
    level TEXT NOT NULL,
    mode TEXT NOT NULL,
    daily_new INTEGER NOT NULL,
    goal TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS seed_versions (
    lang TEXT PRIMARY KEY,
    digest TEXT NOT NULL,
    imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lexemes (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    word TEXT NOT NULL,
    rank INTEGER NOT NULL,
    pos TEXT NOT NULL,
    data TEXT NOT NULL,
    nsfw INTEGER NOT NULL DEFAULT 0,  -- a crude or explicit word
    clean TEXT                        -- data without crude side meanings, when it has any
);
CREATE INDEX IF NOT EXISTS lexemes_lang_rank ON lexemes(lang, rank);
CREATE TABLE IF NOT EXISTS cards (
    lexeme_id TEXT PRIMARY KEY REFERENCES lexemes(id),
    lang TEXT NOT NULL,
    status TEXT NOT NULL,          -- learning | known | skipped
    state TEXT,                    -- FSRS: learning | review | relearning
    step INTEGER,
    stability REAL,
    difficulty REAL,
    due TEXT,
    last_review TEXT,
    introduced_at TEXT NOT NULL,
    reps INTEGER NOT NULL DEFAULT 0,
    lapses INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS cards_lang_due ON cards(lang, status, due);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lexeme_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    rating INTEGER NOT NULL,
    reviewed_at TEXT NOT NULL,
    duration_ms INTEGER,
    was_new INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS reviews_lang_time ON reviews(lang, reviewed_at);
CREATE TABLE IF NOT EXISTS concepts (
    concept TEXT PRIMARY KEY,
    rank INTEGER NOT NULL,
    words TEXT NOT NULL              -- JSON {lang: lexeme_id}
);
CREATE TABLE IF NOT EXISTS srs_tuning (
    lang TEXT PRIMARY KEY,
    parameters TEXT,                 -- JSON list of FSRS parameters; NULL = the defaults predict better
    reviews INTEGER NOT NULL,        -- long-term reviews the fit used
    default_loss REAL NOT NULL,
    fitted_loss REAL NOT NULL,
    fitted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS queued (
    lexeme_id TEXT PRIMARY KEY,     -- introduced before the frequency order ("study together")
    queued_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY,
    lang TEXT NOT NULL,
    title TEXT NOT NULL,
    path TEXT NOT NULL,             -- the uploaded PDF
    status TEXT NOT NULL,           -- parsing | extracting | ready | error
    error TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lessons (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,           -- pending | ready | error
    data TEXT,                      -- JSON: summary, objectives, grammar, vocabulary, exercises
    source TEXT,                    -- claude | local
    error TEXT,
    progress TEXT                   -- JSON: best score, completed_at
);
CREATE INDEX IF NOT EXISTS lessons_course ON lessons(course_id, position);
CREATE TABLE IF NOT EXISTS learner (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL             -- JSON
);
CREATE TABLE IF NOT EXISTS notes (
    lexeme_id TEXT NOT NULL,
    kind TEXT NOT NULL,             -- explain
    text TEXT NOT NULL,
    source TEXT,                    -- claude | local
    created_at TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, kind)
);
CREATE TABLE IF NOT EXISTS practice (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lang TEXT NOT NULL,
    lexeme_id TEXT,
    kind TEXT NOT NULL,             -- sentence | conversation
    input TEXT NOT NULL,
    result TEXT NOT NULL,           -- JSON feedback
    correct INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS practice_lang_time ON practice(lang, created_at);
CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    practice_id INTEGER NOT NULL REFERENCES practice(id) ON DELETE CASCADE,
    lang TEXT NOT NULL,
    lexeme_id TEXT,
    type TEXT NOT NULL,
    wrong TEXT NOT NULL,
    right TEXT NOT NULL,
    why TEXT NOT NULL,
    interference TEXT,              -- the other language the mistake came from, if any
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mistakes_lang_time ON mistakes(lang, created_at);
"""


# NSFW words stay out of sight until the learner turns them on ("show_nsfw"). Whatever picks or
# shows words reads these views instead of the tables: deck_words has every word, without its
# crude side meanings; shown_words and shown_cards leave NSFW words out as well. A word the
# learner added (from a text, a concept, Anki) is their choice and stays.
VIEWS = """
CREATE INDEX IF NOT EXISTS lexemes_nsfw ON lexemes(id) WHERE nsfw=1;
DROP VIEW IF EXISTS shown_cards;
DROP VIEW IF EXISTS shown_words;
DROP VIEW IF EXISTS deck_words;
CREATE VIEW deck_words AS
    SELECT id, lang, word, rank, pos, nsfw, CASE
        WHEN clean IS NULL
            OR EXISTS (SELECT 1 FROM learner WHERE key='show_nsfw' AND value='true') THEN data
        ELSE clean END AS data
    FROM lexemes;
CREATE VIEW shown_words AS
    SELECT * FROM deck_words w WHERE nsfw=0
        OR EXISTS (SELECT 1 FROM learner WHERE key='show_nsfw' AND value='true')
        OR EXISTS (SELECT 1 FROM queued WHERE lexeme_id=w.id);
CREATE VIEW shown_cards AS
    SELECT * FROM cards c
    WHERE NOT EXISTS (SELECT 1 FROM lexemes WHERE id=c.lexeme_id AND nsfw=1)
        OR EXISTS (SELECT 1 FROM learner WHERE key='show_nsfw' AND value='true')
        OR EXISTS (SELECT 1 FROM queued WHERE lexeme_id=c.lexeme_id);
"""


def without_nsfw(row: dict) -> dict | None:
    """A deck row without its crude side meanings and examples; None when it has none."""
    parts = {k: [x for x in row.get(k) or [] if not x.get("nsfw")] for k in ("glosses", "examples")}
    if all(len(kept) == len(row.get(k) or []) for k, kept in parts.items()):
        return None
    return {**row, **parts}


def now_utc() -> datetime:
    return datetime.now(UTC)


def iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


def parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _casefold(value: object) -> object:
    return value.casefold() if isinstance(value, str) else value


def _like(text: str) -> str:
    """Text for a LIKE pattern, its own % and _ taken literally (with ESCAPE '\\')."""
    return re.sub(r"([\\%_])", r"\\\1", text)


def seed_path(code: str) -> Path:
    return SEED_DIR / f"{code}.jsonl.gz"


def _default_profiles(conn: sqlite3.Connection) -> None:
    """A profile row for every language that has none yet."""
    for code, defaults in DEFAULT_PROFILES.items():
        conn.execute(
            "INSERT OR IGNORE INTO profiles(lang, level, mode, daily_new, updated_at) VALUES (?,?,?,?,?)",
            (code, defaults["level"], defaults["mode"], defaults["daily_new"], iso(now_utc())),
        )


class LanguageStore:
    def __init__(self, db_path: Path, seed_dir: Path | None = None) -> None:
        self.db_path = db_path
        self.seed_dir = seed_dir or SEED_DIR
        self._lock = threading.RLock()
        self._seen_seeds: dict[str, tuple[int, int]] = {}
        self._link_counts: dict[str, dict[str, int]] = {}  # per language, until its deck changes
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            # Columns added after a table first shipped.
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(notes)")}
            if "source" not in columns:
                conn.execute("ALTER TABLE notes ADD COLUMN source TEXT")
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(courses)")}
            if "note" not in columns:  # progress while a book is read, e.g. "page 40 of 164"
                conn.execute("ALTER TABLE courses ADD COLUMN note TEXT")
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(lexemes)")}
            if "nsfw" not in columns:
                conn.execute("ALTER TABLE lexemes ADD COLUMN nsfw INTEGER NOT NULL DEFAULT 0")
                conn.execute("ALTER TABLE lexemes ADD COLUMN clean TEXT")
            conn.executescript(VIEWS)
            _default_profiles(conn)
            # Words an earlier Anki import marked as started without a due date never came up.
            conn.execute(
                "UPDATE cards SET state='learning', step=0, due=introduced_at "
                "WHERE status='learning' AND state IS NULL"
            )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            # SQLite's own lower() only knows ASCII: "Übung" must be found as "übung" too.
            conn.create_function("casefold", 1, _casefold, deterministic=True)
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    # ── seed ────────────────────────────────────────────────────────────
    def ensure_seeded(self, code: str) -> None:
        require_language(code)
        path = self.seed_dir / f"{code}.jsonl.gz"
        if not path.exists():
            return
        stat = path.stat()
        if self._seen_seeds.get(code) == (stat.st_mtime_ns, stat.st_size):
            return
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.connect() as conn:
            row = conn.execute("SELECT digest FROM seed_versions WHERE lang=?", (code,)).fetchone()
            if row and row["digest"] == digest:
                self._seen_seeds[code] = (stat.st_mtime_ns, stat.st_size)
                return
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                rows = [json.loads(line) for line in handle]
            # Upsert keeps ids stable, so existing cards survive a seed refresh.
            conn.executemany(
                """INSERT INTO lexemes(id, lang, word, rank, pos, data, nsfw, clean)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET word=excluded.word, rank=excluded.rank,
                     pos=excluded.pos, data=excluded.data, nsfw=excluded.nsfw,
                     clean=excluded.clean""",
                [
                    (
                        lexeme_id(code, r.get("key") or r["word"]),
                        code,
                        r["word"],
                        r["rank"],
                        r["pos"],
                        json.dumps(r, ensure_ascii=False),
                        int(bool(r.get("nsfw"))),
                        json.dumps(clean, ensure_ascii=False) if (clean := without_nsfw(r)) else None,
                    )
                    for r in rows
                ],
            )
            # Words that left the deck go too, unless the learner already studied them or they
            # came from a textbook or the learner's own material.
            conn.execute("CREATE TEMP TABLE IF NOT EXISTS seed_ids(id TEXT PRIMARY KEY)")
            conn.execute("DELETE FROM seed_ids")
            conn.executemany(
                "INSERT OR IGNORE INTO seed_ids(id) VALUES (?)",
                [(lexeme_id(code, r.get("key") or r["word"]),) for r in rows],
            )
            conn.execute(
                "DELETE FROM lexemes WHERE lang=? AND id NOT IN (SELECT id FROM seed_ids) "
                "AND id NOT IN (SELECT lexeme_id FROM cards) "
                "AND id NOT LIKE '%:course:%' AND id NOT LIKE '%:own:%'",
                (code,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO seed_versions(lang, digest, imported_at) VALUES (?,?,?)",
                (code, digest, iso(now_utc())),
            )
            self._link_counts.pop(code, None)
        self._seen_seeds[code] = (stat.st_mtime_ns, stat.st_size)

    # ── profiles ────────────────────────────────────────────────────────
    def profiles(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM profiles").fetchall()
            if len(rows) < len(DEFAULT_PROFILES):  # e.g. after a reset: start from the defaults
                _default_profiles(conn)
                rows = conn.execute("SELECT * FROM profiles").fetchall()
        order = list(LANGUAGES)
        return sorted((profile_dict(r) for r in rows), key=lambda p: order.index(p["lang"]))

    def profile(self, code: str) -> dict:
        require_language(code)
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE lang=?", (code,)).fetchone()
            if row is None:  # e.g. after a reset: start from the defaults
                _default_profiles(conn)
                row = conn.execute("SELECT * FROM profiles WHERE lang=?", (code,)).fetchone()
        return profile_dict(row)

    def update_profile(self, code: str, changes: dict) -> dict:
        require_language(code)
        allowed = {"active", "level", "mode", "daily_new", "goal"}
        fields = {k: v for k, v in changes.items() if k in allowed and v is not None}
        if fields:
            if "active" in fields:
                fields["active"] = int(bool(fields["active"]))
            assignments = ", ".join(f"{k}=?" for k in fields)
            with self.connect() as conn:
                conn.execute(
                    f"UPDATE profiles SET {assignments}, updated_at=? WHERE lang=?",
                    (*fields.values(), iso(now_utc()), code),
                )
        return self.profile(code)

    # ── words and cards ─────────────────────────────────────────────────
    def lexemes(self, ids: list[str]) -> dict[str, dict]:
        """Words with their cards, by id (missing ones left out)."""
        out: dict[str, dict] = {}
        with self.connect() as conn:
            for start in range(0, len(ids), 500):
                part = ids[start : start + 500]
                rows = conn.execute(
                    "SELECT l.*, c.status, c.state, c.step, c.stability, c.difficulty, c.due, "
                    "c.last_review, c.introduced_at, c.reps, c.lapses FROM deck_words l "
                    "LEFT JOIN cards c ON c.lexeme_id=l.id "
                    f"WHERE l.id IN ({','.join('?' * len(part))})",
                    part,
                ).fetchall()
                out.update((r["id"], word_dict(r)) for r in rows)
        return out

    def lexeme(self, lexeme_id_: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT l.*, c.status, c.state, c.step, c.stability, c.difficulty, c.due, c.last_review, "
                "c.introduced_at, c.reps, c.lapses FROM deck_words l LEFT JOIN cards c ON c.lexeme_id=l.id WHERE l.id=?",
                (lexeme_id_,),
            ).fetchone()
        return word_dict(row) if row else None

    def hidden(self, ids: list[str]) -> set[str]:
        """Which of these are NSFW words the learner doesn't see."""
        if not ids:
            return set()
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id FROM lexemes WHERE nsfw=1 AND id IN (SELECT value FROM json_each(?)) "
                "AND id NOT IN (SELECT id FROM shown_words WHERE nsfw=1)",
                (json.dumps(ids),),
            ).fetchall()
        return {r["id"] for r in rows}

    def due_cards(self, code: str, now: datetime, limit: int) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT l.*, c.status, c.state, c.step, c.stability, c.difficulty, c.due, c.last_review, "
                "c.introduced_at, c.reps, c.lapses FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
                "WHERE c.lang=? AND c.status='learning' AND c.due<=? ORDER BY c.due LIMIT ?",
                (code, iso(now), limit),
            ).fetchall()
        return [word_dict(r) for r in rows]

    def new_words(self, code: str, limit: int) -> list[dict]:
        if limit <= 0:
            return []
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT l.*, q.lexeme_id IS NOT NULL AS queued FROM shown_words l "
                "LEFT JOIN cards c ON c.lexeme_id=l.id "
                "LEFT JOIN queued q ON q.lexeme_id=l.id "
                "WHERE l.lang=? AND c.lexeme_id IS NULL "
                "ORDER BY q.lexeme_id IS NULL, q.queued_at, l.rank LIMIT ?",
                (code, limit),
            ).fetchall()
        return [{**word_dict(r), **({"queued": True} if r["queued"] else {})} for r in rows]

    def unseen_with_english_cognate(self, code: str, max_rank: int) -> list[dict]:
        """Unstarted common words that carry an English cognate link, by rank."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT l.* FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id "
                "WHERE l.lang=? AND c.lexeme_id IS NULL AND l.rank<=? AND EXISTS ("
                "SELECT 1 FROM json_each(l.data, '$.links') k "
                "WHERE json_extract(k.value,'$.lang')='en' "
                "AND json_extract(k.value,'$.kind')='cognate') ORDER BY l.rank",
                (code, max_rank),
            ).fetchall()
        return [word_dict(r) for r in rows]

    def words(
        self,
        code: str,
        *,
        query: str = "",
        status: str = "",
        link: str = "",
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict], int]:
        where = ["l.lang=?"]
        params: list = [code]
        if link:
            # "cognate_same" = cognates with the same meaning in English ("free" words).
            kind, same = ("cognate", True) if link == "cognate_same" else (link, False)
            where.append(
                "EXISTS (SELECT 1 FROM json_each(l.data, '$.links') k WHERE json_extract(k.value, '$.kind')=?"
                + (" AND json_extract(k.value, '$.same')=1" if same else "")
                + ")"
            )
            params.append(kind)
        order = "l.rank"
        order_params: list = []
        if query:
            where.append(
                "(casefold(l.word) LIKE ? ESCAPE '\\' "
                "OR json_extract(l.data, '$.reading') LIKE ? ESCAPE '\\' OR EXISTS ("
                "SELECT 1 FROM json_each(l.data, '$.glosses') g "
                "WHERE json_extract(g.value, '$.text') LIKE ? ESCAPE '\\'))"
            )
            folded, text = _like(query.casefold()), _like(query)
            params += [f"%{folded}%", f"{text}%", f"%{text}%"]
            order = (
                "CASE WHEN casefold(l.word)=? THEN 0 WHEN casefold(l.word) LIKE ? ESCAPE '\\' THEN 1 "
                "WHEN casefold(l.word) LIKE ? ESCAPE '\\' THEN 2 ELSE 3 END, l.rank"
            )
            order_params = [query.casefold(), f"{folded}%", f"%{folded}%"]
        if status == "new":
            where.append("c.lexeme_id IS NULL")
        elif status:
            where.append("c.status=?")
            params.append(status)
        clause = " AND ".join(where)
        with self.connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id WHERE {clause}",
                params,
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT l.*, c.status, c.state, c.step, c.stability, c.difficulty, c.due, c.last_review, "
                "c.introduced_at, c.reps, c.lapses FROM shown_words l LEFT JOIN cards c ON c.lexeme_id=l.id "
                f"WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?",
                (*params, *order_params, limit, offset),
            ).fetchall()
        return [word_dict(r) for r in rows], total

    # ── courses (textbook → lessons) ────────────────────────────────────
    def create_course(self, course_id: str, code: str, title: str, path: str) -> dict:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO courses(id, lang, title, path, status, created_at) VALUES (?,?,?,?,?,?)",
                (course_id, code, title, path, "parsing", iso(now_utc())),
            )
        return self.course(course_id)

    def course(self, course_id: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
        return dict(row) if row else None

    def unfinished_courses(self) -> list[str]:
        """Ids of courses still being read or turned into lessons, oldest upload first."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id FROM courses WHERE status IN ('parsing', 'extracting') "
                "ORDER BY created_at"
            ).fetchall()
        return [r["id"] for r in rows]

    def courses(self, code: str) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT c.*, COUNT(l.id) AS lessons, "
                "SUM(CASE WHEN l.status='ready' THEN 1 ELSE 0 END) AS ready, "
                "SUM(CASE WHEN json_extract(l.progress, '$.passed') THEN 1 ELSE 0 END) AS passed "
                "FROM courses c LEFT JOIN lessons l ON l.course_id=c.id WHERE c.lang=? "
                "GROUP BY c.id ORDER BY c.created_at DESC",
                (code,),
            ).fetchall()
        return [{k: r[k] for k in r.keys() if k != "path"} for r in rows]

    def update_course(self, course_id: str, **fields) -> None:
        if not fields:
            return
        with self.connect() as conn:
            conn.execute(
                f"UPDATE courses SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?",
                (*fields.values(), course_id),
            )

    def delete_course(self, course_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM lessons WHERE course_id=?", (course_id,))
            conn.execute("DELETE FROM courses WHERE id=?", (course_id,))
            conn.execute(
                "DELETE FROM lexemes WHERE id LIKE ? AND id NOT IN (SELECT lexeme_id FROM cards)",
                (f"%:course:{course_id}:%",),
            )

    def add_lessons(self, course_id: str, lessons: list[dict]) -> None:
        with self.connect() as conn:
            # Reading a book again after an interruption starts its lessons over.
            conn.execute("DELETE FROM lessons WHERE course_id=?", (course_id,))
            conn.executemany(
                "INSERT INTO lessons(id, course_id, position, title, page_start, page_end, text, status) "
                "VALUES (?,?,?,?,?,?,?, 'pending')",
                [
                    (
                        f"{course_id}-{i + 1}",
                        course_id,
                        i + 1,
                        x["title"],
                        x["page_start"],
                        x["page_end"],
                        x["text"],
                    )
                    for i, x in enumerate(lessons)
                ],
            )

    def lessons(self, course_id: str, with_text: bool = False) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM lessons WHERE course_id=? ORDER BY position", (course_id,)
            ).fetchall()
        return [lesson_dict(r, with_text) for r in rows]

    def lesson(self, lesson_id: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM lessons WHERE id=?", (lesson_id,)).fetchone()
        return lesson_dict(row, False) if row else None

    def update_lesson(self, lesson_id: str, **fields) -> None:
        for key in ("data", "progress"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key], ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE lessons SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?",
                (*fields.values(), lesson_id),
            )

    def find_word(self, code: str, word: str) -> str | None:
        return self.find_words(code, [word]).get(word)

    def find_words(self, code: str, words: list[str]) -> dict[str, str]:
        """Deck ids by word: the exact spelling first, then any case or a reading, commonest first."""
        wanted = list(dict.fromkeys(words))
        found: dict[str, str] = {}
        with self.connect() as conn:
            for start in range(0, len(wanted), 200):
                part = wanted[start : start + 200]
                folded = [w.casefold() for w in part]
                marks = ",".join("?" for _ in part)
                rows = conn.execute(
                    "SELECT id, word, casefold(word) AS folded, "
                    "json_extract(data, '$.reading') AS reading FROM lexemes WHERE lang=? AND "
                    f"(word IN ({marks}) OR casefold(word) IN ({marks}) "
                    f"OR json_extract(data, '$.reading') IN ({marks})) ORDER BY rank",
                    (code, *part, *folded, *part),
                ).fetchall()
                exact: dict[str, str] = {}
                other: dict[str, str] = {}
                for row in rows:
                    exact.setdefault(row["word"], row["id"])
                    other.setdefault("f" + row["folded"], row["id"])
                    if row["reading"]:
                        other.setdefault("r" + row["reading"], row["id"])
                rank = {row["id"]: n for n, row in enumerate(rows)}
                for word, fold in zip(part, folded):
                    ids = [i for i in (other.get("f" + fold), other.get("r" + word)) if i]
                    hit = exact.get(word) or (min(ids, key=rank.__getitem__) if ids else None)
                    if hit:
                        found[word] = hit
        return found

    def add_course_word(
        self, lexeme_id_: str, code: str, word: str, meaning: str, display: str
    ) -> None:
        data = {
            "word": word,
            "pos": "other",
            "glosses": [{"text": meaning or "—", "tags": ["textbook"], "pos": "other"}],
            "display": display,
            "source": "textbook",
        }
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO lexemes(id, lang, word, rank, pos, data) VALUES (?,?,?,?,?,?)",
                (lexeme_id_, code, word, 100000, "other", json.dumps(data, ensure_ascii=False)),
            )

    # ── concepts (one idea across languages) ────────────────────────────
    def ensure_concepts(self) -> None:
        path = self.seed_dir / "concepts.json.gz"
        if not path.exists():
            return
        stat = path.stat()
        if self._seen_seeds.get("concepts") == (stat.st_mtime_ns, stat.st_size):
            return
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.connect() as conn:
            row = conn.execute("SELECT digest FROM seed_versions WHERE lang='concepts'").fetchone()
            if not row or row["digest"] != digest:
                with gzip.open(path, "rt", encoding="utf-8") as handle:
                    concepts = json.load(handle)
                conn.execute("DELETE FROM concepts")
                conn.executemany(
                    "INSERT INTO concepts(concept, rank, words) VALUES (?,?,?)",
                    [(c["concept"], c["rank"], json.dumps(c["words"])) for c in concepts],
                )
                conn.execute(
                    "INSERT OR REPLACE INTO seed_versions(lang, digest, imported_at) VALUES ('concepts',?,?)",
                    (digest, iso(now_utc())),
                )
        self._seen_seeds["concepts"] = (stat.st_mtime_ns, stat.st_size)

    def concept(self, name: str) -> dict | None:
        with self.connect() as conn:
            r = conn.execute("SELECT * FROM concepts WHERE concept=?", (name,)).fetchone()
        return {"concept": name, "rank": r["rank"], "words": json.loads(r["words"])} if r else None

    def concepts(self, query: str = "", offset: int = 0, limit: int = 40) -> tuple[list[dict], int]:
        where, params = (
            ("WHERE concept LIKE ? ESCAPE '\\'", [f"%{_like(query.lower())}%"])
            if query
            else ("", [])
        )
        with self.connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM concepts {where}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM concepts {where} ORDER BY rank LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
        return [
            {"concept": r["concept"], "rank": r["rank"], "words": json.loads(r["words"])}
            for r in rows
        ], total

    def queue(self, lexeme_ids: list[str]) -> int:
        now = iso(now_utc())
        with self.connect() as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO queued(lexeme_id, queued_at) SELECT ?, ? "
                "WHERE NOT EXISTS (SELECT 1 FROM cards WHERE lexeme_id=?)",
                [(i, now, i) for i in lexeme_ids],
            )
            return cursor.rowcount

    def is_queued(self, lexeme_ids: list[str]) -> set[str]:
        if not lexeme_ids:
            return set()
        marks = ",".join("?" for _ in lexeme_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT lexeme_id FROM queued WHERE lexeme_id IN ({marks})", lexeme_ids
            ).fetchall()
        return {r["lexeme_id"] for r in rows}

    # ── learner settings (setup answers, pet, placement results) ────────
    def learner(self) -> dict:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM learner").fetchall()
        data = {r["key"]: json.loads(r["value"]) for r in rows}
        data.setdefault("fluent", ["en"])
        data.setdefault("onboarded", False)
        data.setdefault("pet_name", "Glotti")
        # The desktop pet in the Mac app: None until setup has asked, then True / False.
        data.setdefault("desktop_pet", None)
        data.setdefault("show_nsfw", False)
        return data

    def update_learner(self, changes: dict) -> dict:
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO learner(key, value) VALUES (?, ?)",
                [(k, json.dumps(v, ensure_ascii=False)) for k, v in changes.items()],
            )
        if "show_nsfw" in changes:
            with self._lock:
                self._link_counts.clear()
        return self.learner()

    def words_in_rank_range(self, code: str, first: int, last: int) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT l.* FROM shown_words l WHERE l.lang=? AND l.rank BETWEEN ? AND ? ORDER BY l.rank",
                (code, first, last),
            ).fetchall()
        return [word_dict(r) for r in rows]

    def mark_known_range(self, code: str, first: int, last: int, now: datetime) -> int:
        """Mark unstarted words in a rank range as known; returns how many."""
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO cards(lexeme_id, lang, status, introduced_at) "
                "SELECT l.id, l.lang, 'known', ? FROM shown_words l "
                "LEFT JOIN cards c ON c.lexeme_id=l.id "
                "WHERE l.lang=? AND l.rank BETWEEN ? AND ? AND c.lexeme_id IS NULL",
                # A fixed old date: words known from the intro test must not use up
                # today's new-word budget (which counts cards introduced today).
                (PLACEMENT_INTRODUCED, code, first, last),
            )
            return cursor.rowcount

    # ── tutor ───────────────────────────────────────────────────────────
    def note(self, lexeme_id_: str, kind: str) -> dict | None:
        """A cached tutor text and who wrote it ("claude" or "local")."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT text, source FROM notes WHERE lexeme_id=? AND kind=?", (lexeme_id_, kind)
            ).fetchone()
        return {"text": row["text"], "source": row["source"] or "local"} if row else None

    def save_note(self, lexeme_id_: str, kind: str, text: str, source: str = "local") -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO notes(lexeme_id, kind, text, source, created_at) "
                "VALUES (?,?,?,?,?)",
                (lexeme_id_, kind, text, source, iso(now_utc())),
            )

    def log_practice(
        self, code: str, lexeme_id_: str | None, kind: str, text: str, feedback: dict
    ) -> int:
        now = iso(now_utc())
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO practice(lang, lexeme_id, kind, input, result, correct, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    code,
                    lexeme_id_,
                    kind,
                    text,
                    json.dumps(feedback, ensure_ascii=False),
                    int(bool(feedback.get("correct"))),
                    now,
                ),
            )
            practice_id = cursor.lastrowid
            conn.executemany(
                "INSERT INTO mistakes(practice_id, lang, lexeme_id, type, wrong, right, why, "
                "interference, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                [
                    (
                        practice_id,
                        code,
                        lexeme_id_,
                        issue["type"],
                        issue["wrong"],
                        issue["right"],
                        issue["why"],
                        issue.get("interference"),
                        now,
                    )
                    for issue in feedback.get("issues", [])
                ],
            )
        return practice_id

    def recent_practice(self, code: str, lexeme_id_: str, limit: int = 5) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT input, result, created_at FROM practice WHERE lang=? AND lexeme_id=? "
                "ORDER BY id DESC LIMIT ?",
                (code, lexeme_id_, limit),
            ).fetchall()
        return [
            {"sentence": r["input"], "feedback": json.loads(r["result"]), "at": r["created_at"]}
            for r in rows
        ]

    def mistakes(self, code: str | None = None, limit: int = 50) -> list[dict]:
        where, params = ("WHERE m.lang=?", [code]) if code else ("", [])
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT m.*, l.word FROM mistakes m LEFT JOIN lexemes l ON l.id=m.lexeme_id "
                f"{where} ORDER BY m.id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def mistake_counts(self, code: str | None = None) -> dict:
        where, params = ("WHERE lang=?", [code]) if code else ("", [])
        with self.connect() as conn:
            by_type = conn.execute(
                f"SELECT type, COUNT(*) n FROM mistakes {where} GROUP BY type ORDER BY n DESC",
                params,
            ).fetchall()
            by_source = conn.execute(
                "SELECT interference, COUNT(*) n FROM mistakes "
                + (where + " AND " if where else "WHERE ")
                + "interference IS NOT NULL GROUP BY interference ORDER BY n DESC",
                params,
            ).fetchall()
            practice = conn.execute(  # talks without corrections say nothing about accuracy
                "SELECT COUNT(*) total, COALESCE(SUM(correct), 0) correct FROM practice "
                + (where + " AND " if where else "WHERE ")
                + "kind != 'conversation_free'",
                params,
            ).fetchone()
        return {
            "by_type": {r["type"]: r["n"] for r in by_type},
            "by_interference": {r["interference"]: r["n"] for r in by_source},
            "practice_total": practice["total"],
            "practice_correct": practice["correct"],
        }

    def link_counts(self, code: str) -> dict[str, int]:
        """How many words in a deck carry each kind of cross-language link. Only the bundled
        deck has links, so the counts hold until it is imported again."""
        with self._lock:
            if code not in self._link_counts:
                with self.connect() as conn:
                    rows = conn.execute(
                        "SELECT json_extract(k.value, '$.kind') AS kind, "
                        "COUNT(DISTINCT l.id) AS n, COUNT(DISTINCT CASE WHEN "
                        "json_extract(k.value, '$.same')=1 THEN l.id END) AS same "
                        "FROM shown_words l, json_each(l.data, '$.links') k "
                        "WHERE l.lang=? GROUP BY kind",
                        (code,),
                    ).fetchall()
                self._link_counts[code] = {
                    **{r["kind"]: r["n"] for r in rows},
                    "cognate_same": sum(r["same"] for r in rows if r["kind"] == "cognate"),
                }
            return dict(self._link_counts[code])

    def statuses(self, ids: list[str]) -> dict[str, str]:
        """Card status for each id that has a card (missing = not started)."""
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT lexeme_id, status, stability FROM cards WHERE lexeme_id IN ({marks})", ids
            ).fetchall()
        return {
            r["lexeme_id"]: "mature"
            if r["status"] == "learning" and (r["stability"] or 0) >= 21
            else r["status"]
            for r in rows
        }

    def learning_dues(self, ids: list[str]) -> dict[str, str]:
        """When each id's card is due, for cards being learned (missing = not learning)."""
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT lexeme_id, due FROM shown_cards WHERE status='learning' AND lexeme_id IN ({marks})",
                ids,
            ).fetchall()
        return {r["lexeme_id"]: r["due"] for r in rows}

    def import_cards(self, code: str, rows: list[tuple[str, str, CardState | None]]) -> None:
        """(lexeme id, "learning" | "known", schedule) from another app, in one go. They don't
        use up today's new-word budget; a word already here keeps its own history."""
        blank = CardState("learning", 0, None, None, now_utc(), None)
        with self.connect() as conn:
            conn.executemany(
                """INSERT INTO cards(lexeme_id, lang, status, state, step, stability, difficulty,
                                     due, last_review, introduced_at) VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(lexeme_id) DO UPDATE SET status=excluded.status,
                     state=COALESCE(cards.state, excluded.state),
                     step=CASE WHEN cards.state IS NULL THEN excluded.step ELSE cards.step END,
                     stability=COALESCE(cards.stability, excluded.stability),
                     difficulty=COALESCE(cards.difficulty, excluded.difficulty),
                     due=COALESCE(cards.due, excluded.due),
                     last_review=COALESCE(cards.last_review, excluded.last_review)""",
                [
                    (
                        ident,
                        code,
                        status,
                        *(
                            (
                                s.state,
                                s.step,
                                s.stability,
                                s.difficulty,
                                iso(s.due),
                                iso(s.last_review),
                            )
                            if (s := state or (blank if status == "learning" else None))
                            else (None,) * 6
                        ),
                        PLACEMENT_INTRODUCED,
                    )
                    for ident, status, state in rows
                ],  # fmt: skip
            )
            # Words the learner brought along are their choice: NSFW ones stay visible.
            conn.executemany(
                "INSERT OR IGNORE INTO queued(lexeme_id, queued_at) "
                "SELECT id, ? FROM lexemes WHERE id=? AND nsfw=1",
                [(iso(now_utc()), ident) for ident, _, _ in rows],
            )

    def started_count(self, code: str) -> int:
        with self.connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM cards WHERE lang=? AND status IN ('learning', 'known')",
                (code,),
            ).fetchone()[0]

    def due_count(self, code: str, now: datetime) -> int:
        with self.connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='learning' AND due<=?",
                (code, iso(now)),
            ).fetchone()[0]

    def save_card(
        self, lexeme_id_: str, code: str, state: CardState, *, lapsed: bool, now: datetime
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO cards(lexeme_id, lang, status, state, step, stability, difficulty, due, last_review,
                                     introduced_at, reps, lapses)
                   VALUES (?,?,'learning',?,?,?,?,?,?,?,1,?)
                   ON CONFLICT(lexeme_id) DO UPDATE SET status='learning', state=excluded.state, step=excluded.step,
                     stability=excluded.stability, difficulty=excluded.difficulty, due=excluded.due,
                     last_review=excluded.last_review, reps=cards.reps+1, lapses=cards.lapses+excluded.lapses""",
                (
                    lexeme_id_,
                    code,
                    state.state,
                    state.step,
                    state.stability,
                    state.difficulty,
                    iso(state.due),
                    iso(state.last_review),
                    iso(now),
                    int(lapsed),
                ),
            )

    def set_status(self, lexeme_id_: str, code: str, status: str, now: datetime) -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO cards(lexeme_id, lang, status, introduced_at) VALUES (?,?,?,?)
                   ON CONFLICT(lexeme_id) DO UPDATE SET status=excluded.status""",
                (lexeme_id_, code, status, iso(now)),
            )

    def reset_card(self, lexeme_id_: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM cards WHERE lexeme_id=?", (lexeme_id_,))

    def log_review(
        self,
        lexeme_id_: str,
        code: str,
        rating: int,
        now: datetime,
        duration_ms: int | None,
        was_new: bool,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO reviews(lexeme_id, lang, rating, reviewed_at, duration_ms, was_new) VALUES (?,?,?,?,?,?)",
                (lexeme_id_, code, rating, iso(now), duration_ms, int(was_new)),
            )

    # ── personal FSRS parameters (srs_tuning.py) ──────────────────────
    def srs_tuning(self, code: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM srs_tuning WHERE lang=?", (code,)).fetchone()
        if row is None:
            return None
        return {
            **dict(row),
            "parameters": json.loads(row["parameters"]) if row["parameters"] else None,
        }

    def srs_parameters(self, code: str) -> list[float] | None:
        """The learner's fitted parameters for this language, or None for the defaults."""
        tuning = self.srs_tuning(code)
        return tuning["parameters"] if tuning else None

    def save_srs_tuning(
        self,
        code: str,
        *,
        parameters: list[float] | None,
        reviews: int,
        default_loss: float,
        fitted_loss: float,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO srs_tuning(lang, parameters, reviews, default_loss, "
                "fitted_loss, fitted_at) VALUES (?,?,?,?,?,?)",
                (
                    code,
                    json.dumps(parameters) if parameters else None,
                    reviews,
                    default_loss,
                    fitted_loss,
                    iso(now_utc()),
                ),
            )

    # ── stats ───────────────────────────────────────────────────────────
    def counts(self, code: str, now: datetime, day_start: datetime) -> dict:
        with self.connect() as conn:
            q = lambda sql, *p: conn.execute(sql, p).fetchone()[0]  # noqa: E731
            return {
                "total_words": q("SELECT COUNT(*) FROM shown_words WHERE lang=?", code),
                "due": q(
                    "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='learning' AND due<=?",
                    code,
                    iso(now),
                ),
                "learning": q(
                    "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='learning'", code
                ),
                "mature": q(
                    "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='learning' AND stability>=21",
                    code,
                ),
                "known": q("SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='known'", code),
                "skipped": q("SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status='skipped'", code),
                "new_today": q(
                    "SELECT COUNT(*) FROM shown_cards WHERE lang=? AND status!='skipped' AND introduced_at>=?",
                    code,
                    iso(day_start),
                ),
                "reviews_today": q(
                    "SELECT COUNT(*) FROM reviews WHERE lang=? AND reviewed_at>=?",
                    code,
                    iso(day_start),
                ),
                "correct_today": q(
                    "SELECT COUNT(*) FROM reviews WHERE lang=? AND reviewed_at>=? AND rating>1",
                    code,
                    iso(day_start),
                ),
            }

    def review_times(self, since: datetime) -> list[tuple[str, datetime]]:
        """(lang, reviewed_at) since a moment, for local-day bucketing by the caller."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT lang, reviewed_at FROM reviews WHERE reviewed_at>=? ORDER BY reviewed_at",
                (iso(since),),
            ).fetchall()
        return [(r["lang"], parse(r["reviewed_at"])) for r in rows]

    def review_minutes(self) -> list[tuple[str, datetime]]:
        """Every (lang, minute) with a review, ever: small enough to bucket into local days."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT lang, substr(reviewed_at, 1, 16) AS minute FROM reviews"
            ).fetchall()
        return [(r["lang"], datetime.fromisoformat(r["minute"]).replace(tzinfo=UTC)) for r in rows]

    def upcoming(self, code: str, now: datetime, until: datetime) -> list[datetime]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT due FROM shown_cards WHERE lang=? AND status='learning' AND due>? AND due<=?",
                (code, iso(now), iso(until)),
            ).fetchall()
        return [parse(r["due"]) for r in rows]


def lesson_dict(row: sqlite3.Row, with_text: bool) -> dict:
    out = {k: row[k] for k in row.keys() if k != "text" or with_text}
    out["data"] = json.loads(row["data"]) if row["data"] else None
    out["progress"] = json.loads(row["progress"]) if row["progress"] else None
    return out


def lexeme_id(code: str, word: str) -> str:
    return f"{code}:{word}"


def profile_dict(row: sqlite3.Row) -> dict:
    return {
        "lang": row["lang"],
        "active": bool(row["active"]),
        "level": row["level"],
        "mode": row["mode"],
        "daily_new": row["daily_new"],
        "goal": row["goal"],
    }


def card_state(row: dict) -> CardState | None:
    card = row.get("card")
    if not card or card["status"] != "learning" or not card.get("state"):
        return None
    return CardState(
        state=card["state"],
        step=card["step"],
        stability=card["stability"],
        difficulty=card["difficulty"],
        due=parse(card["due"]),
        last_review=parse(card["last_review"]),
    )


def word_dict(row: sqlite3.Row) -> dict:
    keys = row.keys()
    data = json.loads(row["data"])
    card = None
    if "status" in keys and row["status"]:
        card = {
            k: row[k]
            for k in (
                "status",
                "state",
                "step",
                "stability",
                "difficulty",
                "due",
                "last_review",
                "reps",
                "lapses",
            )
        }
    return {"id": row["id"], "lang": row["lang"], **data, "card": card}


_stores: dict[Path, LanguageStore] = {}
_stores_lock = threading.Lock()


def get_language_store() -> LanguageStore:
    from deepglottt.services.path_service import get_path_service

    path = (get_path_service().get_workspace_dir() / "languages" / "languages.db").resolve()
    with _stores_lock:
        if path not in _stores:
            _stores[path] = LanguageStore(path)
        return _stores[path]
