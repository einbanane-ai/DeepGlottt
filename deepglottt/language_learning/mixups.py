"""Mix-ups between the learner's languages.

Two sources:
- mistakes the tutor traced to another language (the `interference` column), grouped by
  that language, with recent examples;
- look-alike words: words in this deck that look like a word in one of the learner's other
  languages (or a language they speak) but mean something else, from the deck's
  cross-language links (`false_friend`, `look_alike`).

Either can become a drill that makes the learner tell the two languages apart.
"""

from __future__ import annotations

from datetime import timedelta
import json
import re

from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.onboarding import FLUENT_CHOICES
from deepglottt.language_learning.store import LanguageStore, now_utc

RECENT_DAYS = 30
EXAMPLES = 4
LOOKALIKES = 8
LOOKALIKE_KINDS = ("false_friend", "look_alike")
# Content words only: tiny grammar words ("a", "on", "do") look like something in every language.
CONTENT_POS = ("noun", "verb", "adj", "adv")
MIN_LETTERS = 4  # except Japanese, where short words are normal


def other_languages(store: LanguageStore, code: str) -> list[str]:
    """Codes of the languages that can interfere: ones spoken fluently and the other decks."""
    fluent = store.learner().get("fluent") or ["en"]
    studied = [p["lang"] for p in store.profiles() if p["active"]]
    return [c for c in dict.fromkeys([*fluent, *studied]) if c != code]


def name(code: str) -> str:
    return FLUENT_CHOICES.get(code, code)


def mistake_groups(store: LanguageStore, code: str) -> list[dict]:
    since = (now_utc() - timedelta(days=RECENT_DAYS)).isoformat()
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT interference, type, wrong, right, why, created_at FROM mistakes "
            "WHERE lang=? AND interference IS NOT NULL ORDER BY id DESC",
            (code,),
        ).fetchall()
    groups: dict[str, dict] = {}
    for row in rows:
        source = row["interference"]
        group = groups.setdefault(
            source.casefold(), {"source": source, "count": 0, "recent": 0, "examples": []}
        )
        group["count"] += 1
        group["recent"] += 1 if row["created_at"] >= since else 0
        if len(group["examples"]) < EXAMPLES:
            group["examples"].append({k: row[k] for k in ("type", "wrong", "right", "why")})
    return sorted(groups.values(), key=lambda g: (-g["recent"], -g["count"], g["source"]))


def lookalikes(store: LanguageStore, code: str, limit: int = LOOKALIKES) -> list[dict]:
    """Look-alike words, the learner's started words first, then the most frequent ones."""
    others = other_languages(store, code)
    if not others:
        return []
    marks = ",".join("?" for _ in others)
    kinds = ",".join("?" for _ in LOOKALIKE_KINDS)
    pos = ",".join("?" for _ in CONTENT_POS)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.id, l.word, l.data, c.status FROM shown_words l "
            "LEFT JOIN cards c ON c.lexeme_id=l.id, json_each(l.data, '$.links') k "
            f"WHERE l.lang=? AND json_extract(k.value, '$.kind') IN ({kinds}) "
            f"AND json_extract(k.value, '$.lang') IN ({marks}) AND l.rank < 5000 "
            f"AND l.pos IN ({pos}) AND (l.lang = 'ja' OR length(l.word) >= ?) "
            # Started words first; checked false friends before unchecked look-alikes.
            "ORDER BY (c.status IS NULL), (c.status = 'skipped'), "
            "(json_extract(k.value, '$.kind') != 'false_friend'), l.rank LIMIT ?",
            (code, *LOOKALIKE_KINDS, *others, *CONTENT_POS, MIN_LETTERS, limit * 3),
        ).fetchall()
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if row["id"] in seen:
            continue
        data = json.loads(row["data"])
        # One short meaning: "(colloquial) great (very good)" -> "great".
        glosses = [g["text"] for g in data.get("glosses", []) if g.get("text")]
        meaning = re.sub(r"\s*\([^)]*\)", "", glosses[0] if glosses else "").split(";")[0].strip()
        for link in data.get("links", []):
            if link.get("kind") not in LOOKALIKE_KINDS or link.get("lang") not in others:
                continue
            seen.add(row["id"])
            out.append(
                {
                    "lexeme_id": row["id"],
                    "word": row["word"],
                    "meaning": meaning[:80],
                    "started": row["status"] in {"learning", "known"},
                    "kind": link["kind"],
                    "other_lang": link["lang"],
                    "other_name": name(link["lang"]),
                    "term": link.get("term") or row["word"],
                    # false_friend: what the look-alike means in the other language is the
                    # other word itself (English "ten"); look_alike carries its gloss.
                    "other_meaning": (link.get("gloss") or "").strip()[:120] or None,
                }
            )
            break
        if len(out) >= limit:
            break
    return out


def mixups(store: LanguageStore, code: str) -> dict:
    require_language(code)
    store.ensure_seeded(code)
    return {
        "groups": mistake_groups(store, code),
        "lookalikes": lookalikes(store, code),
        "others": [{"code": c, "name": name(c)} for c in other_languages(store, code)],
    }


def drill_brief(store: LanguageStore, code: str, mixup: str) -> tuple[str, str]:
    """(drill topic, extra prompt lines) for a mix-up: a language name from the mistake
    groups, or "lookalikes"."""
    lang = require_language(code)
    if mixup == "lookalikes":
        pairs = lookalikes(store, code, limit=10)
        if not pairs:
            raise ValueError("No look-alike words were found for this language.")
        lines = [
            f"{p['word']} ({lang.name}: {p['meaning']}) looks like {p['other_name']} {p['term']}"
            + (f" ({p['other_meaning']})" if p["other_meaning"] else "")
            for p in pairs
        ]
        extra = (
            f"This drill is about look-alike words: {lang.name} words that resemble words in the "
            "learner's other languages but mean something else. Each exercise should make the "
            f"learner use the {lang.name} meaning correctly. Pairs:\n- " + "\n- ".join(lines) + "\n"
        )
        return f"look-alike words ({lang.name} vs. other languages)", extra
    group = next(
        (g for g in mistake_groups(store, code) if g["source"].casefold() == mixup.casefold()), None
    )
    if group is None:
        raise ValueError(f"No mix-ups with {mixup} were recorded.")
    examples = "; ".join(f"{e['wrong']} → {e['right']} ({e['why']})" for e in group["examples"])
    extra = (
        f"This drill is about interference from {group['source']}: the learner carries "
        f"{group['source']} habits into {lang.name}. Their own mistakes: {examples}.\n"
        f"Target exactly these patterns, and wherever {group['source']} and {lang.name} differ, "
        f"make the {group['source']}-style answer a tempting wrong choice.\n"
    )
    return f"mix-ups with {group['source']}", extra
