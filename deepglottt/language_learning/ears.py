"""Ears and mouth: shadowing and minimal-pair listening.

Shadowing: short sentences the learner can already mostly understand (examples on the words they
have started, sentences from their own material), heard with the device's voice and repeated
straight after; the recording is compared word by word (speech.compare, in the browser call to
/speech) and the score is kept here.

Minimal pairs: real word pairs that differ in one sound the ear blurs (Polish sz/ś/s, French
u/ou, German ü/u, Dutch ui/ou, Japanese long vowels and small っ), built by
``scripts/build_minimal_pairs.py`` into ``data/pairs/<code>.json.gz``. The browser says one word
of a pair, the learner picks which one they heard; each contrast keeps a score so the weakest
comes back first.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import cache
import gzip
import json
from pathlib import Path
import random
import re

from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.store import LanguageStore, lexeme_id

PAIRS_DIR = Path(__file__).parent / "data" / "pairs"
SHADOW_SIZE = 8
PAIR_SET = 12
PASS = 0.8  # a shadowed sentence or a pair set counts as good from here
# Words per shadowing sentence by level (characters for Japanese).
SHADOW_LENGTH = {
    "A0": (2, 6),
    "A1": (3, 8),
    "A2": (4, 10),
    "B1": (5, 13),
    "B2": (6, 16),
    "C1": (7, 20),
    "C2": (7, 22),
}
JA_LENGTH = {"A0": (3, 10), "A1": (4, 14), "A2": (5, 18), "B1": (6, 24)}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pair_scores (
    lang TEXT NOT NULL,
    contrast TEXT NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0,
    right INTEGER NOT NULL DEFAULT 0,
    recent TEXT NOT NULL DEFAULT '[]',   -- JSON: the last 20 answers, 1 right / 0 wrong
    updated_at TEXT NOT NULL,
    PRIMARY KEY (lang, contrast)
);
"""


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- shadowing ----------

_WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)


def _length(text: str, code: str) -> int:
    if code == "ja":
        return len(re.sub(r"[\s、。！？「」]", "", text))
    return len(_WORDS.findall(text))


def _recently_shadowed(store: LanguageStore, code: str) -> set[str]:
    since = (_now() - timedelta(days=7)).isoformat()
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT input FROM practice WHERE lang=? AND kind='shadowing' AND created_at>=?",
            (code, since),
        ).fetchall()
    return {r["input"] for r in rows}


def shadowing(store: LanguageStore, code: str, size: int = SHADOW_SIZE) -> dict:
    """Sentences to shadow: examples on started words and lines from the learner's material."""
    require_language(code)
    store.ensure_seeded(code)
    level = store.profile(code).get("level") or "A1"
    low, high = JA_LENGTH.get(level, (6, 26)) if code == "ja" else SHADOW_LENGTH.get(level, (4, 12))
    done = _recently_shadowed(store, code)
    found: dict[str, dict] = {}
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word, l.data FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
            "WHERE c.lang=? AND c.status IN ('learning', 'known') AND l.pos != 'kana' "
            "ORDER BY l.rank LIMIT 400",
            (code,),
        ).fetchall()
        has_contexts = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='word_contexts'"
        ).fetchone()
        contexts = (
            conn.execute(
                "SELECT text, source FROM word_contexts WHERE lexeme_id LIKE ? "
                "ORDER BY created_at DESC LIMIT 200",
                (f"{code}:%",),
            ).fetchall()
            if has_contexts
            else []
        )
    for row in rows:
        for example in (json.loads(row["data"]).get("examples") or [])[:3]:
            text = (example.get("text") or "").strip()
            if text and text not in done and low <= _length(text, code) <= high:
                found.setdefault(
                    text,
                    {
                        "text": text,
                        "translation": example.get("en") or "",
                        "ruby": example.get("ruby"),
                        "source": "examples",
                        "word": row["word"],
                    },
                )
    for row in contexts:
        text = row["text"].strip()
        if text and text not in done and low <= _length(text, code) <= high:
            found.setdefault(
                text,
                {
                    "text": text,
                    "translation": "",
                    "ruby": None,
                    "source": row["source"],
                    "word": "",
                },
            )
    pool = list(found.values())
    own = [p for p in pool if p["source"] != "examples"]
    random.shuffle(own)
    examples = [p for p in pool if p["source"] == "examples"]
    random.shuffle(examples)
    # Up to a third from the learner's own material, the rest from card examples.
    items = own[: size // 3]
    items += examples[: size - len(items)]
    items += own[size // 3 : size // 3 + size - len(items)]
    return {"items": items[:size], "level": level, "pass": PASS}


def record_shadowing(store: LanguageStore, code: str, text: str, score: float) -> dict:
    require_language(code)
    text = text.strip()[:500]
    if not text:
        raise ValueError("Which sentence?")
    score = max(0.0, min(1.0, float(score)))
    store.log_practice(
        code, None, "shadowing", text, {"score": round(score, 3), "correct": score >= PASS}
    )
    return {"ok": True}


# ---------- minimal pairs ----------


@cache
def pair_data(code: str) -> dict:
    path = PAIRS_DIR / f"{code}.json.gz"
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def _scores(store: LanguageStore, code: str) -> dict[str, dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM pair_scores WHERE lang=?", (code,)).fetchall()
    return {
        r["contrast"]: {"seen": r["seen"], "right": r["right"], "recent": json.loads(r["recent"])}
        for r in rows
    }


def _recent_share(score: dict | None) -> float | None:
    recent = (score or {}).get("recent") or []
    return sum(recent) / len(recent) if recent else None


def contrasts(store: LanguageStore, code: str) -> list[dict]:
    """The contrasts for a language with the learner's recent accuracy, weakest first."""
    require_language(code)
    scores = _scores(store, code)
    out = []
    for cid, contrast in pair_data(code).items():
        score = scores.get(cid)
        out.append(
            {
                "id": cid,
                "label": contrast["label"],
                "sounds": contrast["sounds"],
                "pairs": len(contrast["pairs"]),
                "seen": (score or {}).get("seen", 0),
                "accuracy": _recent_share(score),
            }
        )
    # Never tried first (in the file's order), then the least accurate.
    out.sort(key=lambda c: (c["accuracy"] is not None, c["accuracy"] or 0))
    return out


def pair_set(
    store: LanguageStore, code: str, contrast: str | None = None, size: int = PAIR_SET
) -> dict:
    """Pairs to tell apart; the browser says ``say`` of the ``answer`` side."""
    listing = contrasts(store, code)
    if not listing:
        raise ValueError("There are no sound pairs for this language yet.")
    chosen = contrast if contrast in pair_data(code) else listing[0]["id"]
    data = pair_data(code)[chosen]
    # Mostly common pairs: the first half of the list twice as likely.
    hidden = store.hidden([lexeme_id(code, p[i]) for p in data["pairs"] for i in (0, 3)])
    pool = [
        p for p in data["pairs"] if not {lexeme_id(code, p[0]), lexeme_id(code, p[3])} & hidden
    ]
    weights = [2 if i < len(pool) // 2 else 1 for i in range(len(pool))]
    picked: list[list] = []
    seen: set[int] = set()
    while len(picked) < min(size, len(pool)):
        index = random.choices(range(len(pool)), weights=weights)[0]
        if index in seen:
            continue
        seen.add(index)
        picked.append(pool[index])
    items = []
    for pair in picked:
        word_a, meaning_a, sound_a, word_b, meaning_b, sound_b, _rank, say_a, say_b = pair
        sides = [
            {"word": word_a, "meaning": meaning_a, "sound": data["sounds"][sound_a], "say": say_a},
            {"word": word_b, "meaning": meaning_b, "sound": data["sounds"][sound_b], "say": say_b},
        ]
        random.shuffle(sides)
        items.append({"options": sides, "answer": random.randrange(2)})
    return {"contrast": chosen, "label": data["label"], "sounds": data["sounds"], "items": items}


def record_pairs(store: LanguageStore, code: str, contrast: str, answers: list[dict]) -> dict:
    """Keep a set's answers: [{"heard": word, "picked": word}], one per pair."""
    require_language(code)
    if contrast not in pair_data(code):
        raise ValueError("Unknown sound contrast.")
    answers = [
        {"heard": str(a.get("heard", ""))[:60], "picked": str(a.get("picked", ""))[:60]}
        for a in answers[:50]
        if a.get("heard")
    ]
    if not answers:
        raise ValueError("No answers.")
    marks = [1 if a["heard"] == a["picked"] else 0 for a in answers]
    scores = _scores(store, code).get(contrast, {"seen": 0, "right": 0, "recent": []})
    recent = (scores["recent"] + marks)[-20:]
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO pair_scores(lang, contrast, seen, right, recent, updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(lang, contrast) DO UPDATE SET "
            "seen=excluded.seen, right=excluded.right, recent=excluded.recent, "
            "updated_at=excluded.updated_at",
            (
                code,
                contrast,
                scores["seen"] + len(marks),
                scores["right"] + sum(marks),
                json.dumps(recent),
                _now().isoformat(),
            ),
        )
    share = sum(marks) / len(marks)
    confused = [[a["heard"], a["picked"]] for a in answers if a["heard"] != a["picked"]]
    store.log_practice(
        code,
        None,
        "pairs",
        contrast,
        {
            "contrast": contrast,
            "right": sum(marks),
            "total": len(marks),
            "confused": confused,
            "correct": share >= PASS,
        },
    )
    return {"right": sum(marks), "total": len(marks), "accuracy": _recent_share({"recent": recent})}
