"""Glotti on the desk: one quick card and a word of the day, small enough for the Mac pet.

The desktop pet has no room (and no need) for a full card with all its links and forms,
so these two answers carry only what fits in a small window or a speech bubble.

- quick card: the most overdue card of the language with the most cards due. Only
  cards already being learned: a new word needs the full introduction in the app.
- word of the day: the same word all day, on every device. Languages take turns day
  by day; the word comes from the ones you've started (nouns, verbs, adjectives…, not
  "der" or "zu"), with an example sentence when there is one. Before any word is
  started it is one of the next new words, to look forward to.
"""

from __future__ import annotations

from datetime import date
import json
import random
import re

from deepglottt.language_learning import service
from deepglottt.language_learning.languages import LANGUAGES, article_for
from deepglottt.language_learning.store import LanguageStore, now_utc

# Words that carry no picture of their own: never the word of the day.
FUNCTION_POS = (
    "article",
    "det",
    "pron",
    "prep",
    "postp",
    "conj",
    "particle",
    "contraction",
    "kana",
    "num",
    "intj",
)

WORD_KEY = "word_of_the_day"  # learner setting: {date: lexeme id}


def _short(text: str, room: int = 40) -> str:
    """Whole comma-separated parts up to about ``room`` letters: "toil, regularly performed work"."""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    kept = parts[:1]
    for part in parts[1:]:
        if len(", ".join([*kept, part])) > room:
            break
        kept.append(part)
    return ", ".join(kept)[:80]


def meaning(word: dict, senses: int = 2) -> str:
    """The first meanings, without the usage notes in brackets ("(copulative) to become")."""
    out: list[str] = []
    glosses = word.get("glosses") or []
    pos = (word.get("pos") or (glosses[0].get("pos") if glosses else None)) or None
    for gloss in glosses:
        if out and gloss.get("pos") and pos and gloss["pos"] != pos:
            continue  # "sein" the verb, not also "his"
        text = re.sub(r"\s*\([^)]*\)", "", str(gloss.get("text", ""))).strip(" ;,")
        text = text.split(";")[0].strip()
        if not text:
            continue
        if out:
            # A second sense only when it's short and adds something: not "in; in, inside",
            # not "to be; Used to indicate dates, times of day…", same part of speech.
            seen = set(re.findall(r"\w+", out[0].lower()))
            if len(text) > 40 or text[0].isupper() or seen & set(re.findall(r"\w+", text.lower())):
                continue
        out.append(_short(text))
        if len(out) >= senses:
            break
    if not out and word.get("romanization"):
        out.append(str(word["romanization"]))
    return "; ".join(out)


def face(word: dict) -> dict:
    """Everything a small card shows, front and back."""
    code = word["lang"]
    gender = word.get("gender") if word.get("pos") == "noun" else None
    example = next((e for e in word.get("examples") or [] if e.get("text")), None)
    reading = word.get("reading")
    contexts = word.get("contexts") or []
    out = {
        "id": word["id"],
        "lang": code,
        "language": LANGUAGES[code].name,
        "word": word["word"],
        "article": article_for(code, word["word"], gender) if gender else None,
        "reading": reading if reading and reading != word["word"] else None,
        "romanization": word.get("romanization"),
        "ipa": word.get("ipa"),
        "audio": word.get("audio"),
        "pos": word.get("pos"),
        "meaning": meaning(word),
        "example": example.get("text") if example else None,
        "translation": example.get("en") if example else None,
        "context": contexts[0].get("text") if contexts else None,
        "is_new": word.get("card") is None,
    }
    if word.get("previews"):
        out["previews"] = word["previews"]
    return out


def _active(store: LanguageStore) -> list[str]:
    on = {p["lang"] for p in store.profiles() if p.get("active")}
    return [code for code in LANGUAGES if code in on]


def quick_card(store: LanguageStore, tz_name: str | None = None) -> dict:
    """The next card to review from the desk, and how many are due in all."""
    now = now_utc()
    best: tuple[int, str] | None = None
    total = 0
    for code in _active(store):
        due = store.due_count(code, now)
        total += due
        if due and (best is None or due > best[0]):
            best = (due, code)
    if best is None:
        return {"card": None, "due": 0}
    code = best[1]
    cards = store.due_cards(code, now, 1)
    if not cards:
        return {"card": None, "due": 0}
    word = service._contexts(store, cards)[0]
    word = service.with_previews(word, now, store.srs_parameters(code))
    return {"card": face(word), "due": total}


def _started(store: LanguageStore, code: str) -> list[dict]:
    marks = ",".join("?" * len(FUNCTION_POS))
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.id, l.lang, l.data, c.status FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
            f"WHERE c.lang=? AND c.status IN ('learning', 'known') AND l.pos NOT IN ({marks}) "
            "ORDER BY l.rank",
            (code, *FUNCTION_POS),
        ).fetchall()
    words = []
    for row in rows:
        data = json.loads(row["data"])
        words.append(
            {"id": row["id"], "lang": row["lang"], **data, "card": {"status": row["status"]}}
        )
    return words


# Crude or insulting words stay in the decks, but are no greeting for the day.
CRUDE = {"vulgar", "offensive", "derogatory", "pejorative", "slur"}


def _crude(word: dict) -> bool:
    lead = (word.get("glosses") or [{}])[0]
    label = re.match(r"^\(([^)]*)\)", str(lead.get("text", "")))
    words = set(re.findall(r"[a-z]+", label.group(1).lower())) if label else set()
    return bool(CRUDE & (words | {str(t).lower() for t in lead.get("tags") or []}))


def _upcoming(store: LanguageStore, code: str) -> list[dict]:
    store.ensure_seeded(code)
    return [w for w in store.new_words(code, 40) if w.get("pos") not in FUNCTION_POS]


def word_of_the_day(
    store: LanguageStore, tz_name: str | None = None, day: date | None = None
) -> dict:
    """Today's word: the same answer all day; the languages take turns."""
    tz = service.zone(tz_name)
    today = day or now_utc().astimezone(tz).date()
    active = _active(store)
    if not active:
        return {"date": today.isoformat(), "word": None}
    # Kept once picked: the pool changes as words are started, the word of the day must not.
    # Two dates, because devices in different time zones can be on different days.
    key = today.isoformat()
    picks = store.learner().get(WORD_KEY) or {}
    if picks.get(key):
        word = store.lexeme(picks[key])
        if word and word["lang"] in active:
            return {"date": key, "word": face(service._contexts(store, [word])[0])}
    order = [active[(today.toordinal() + i) % len(active)] for i in range(len(active))]
    pick = random.Random(today.isoformat())
    for pool in (_started, _upcoming):
        for code in order:
            words = [w for w in pool(store, code) if not _crude(w)]
            with_example = [w for w in words if w.get("examples")]
            choices = with_example or words
            if choices:
                word = service._contexts(store, [pick.choice(choices)])[0]
                kept = dict(sorted({**picks, key: word["id"]}.items())[-2:])
                store.update_learner({WORD_KEY: kept})
                return {"date": today.isoformat(), "word": face(word)}
    return {"date": today.isoformat(), "word": None}
