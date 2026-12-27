"""First-run setup and the intro (placement) test.

Setup asks three questions: languages you're fluent in (any), languages you've
started (with a deck), languages you'd like to learn (with a deck). Fluent
languages shape the tutor and which cognates a card shows; started ones get an
intro test; the rest start from zero.

The intro test is a vocabulary-size test, no AI needed: words sampled from
frequency bands, "know it?" with a reveal to keep answers honest. Bands you
clearly know are marked known, and the estimate sets your level.
"""

from __future__ import annotations

import os
import random

from deepglottt.language_learning.languages import LANGUAGES, require_language
from deepglottt.language_learning.store import LanguageStore, now_utc

# Languages a learner can say they speak fluently (codes match Wiktionary/kaikki).
FLUENT_CHOICES: dict[str, str] = {
    "en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
    "pt": "Portuguese", "nl": "Dutch", "pl": "Polish", "ru": "Russian", "uk": "Ukrainian",
    "cs": "Czech", "sv": "Swedish", "da": "Danish", "no": "Norwegian", "fi": "Finnish",
    "hu": "Hungarian", "ro": "Romanian", "el": "Greek", "tr": "Turkish", "ar": "Arabic",
    "he": "Hebrew", "hi": "Hindi", "ja": "Japanese", "zh": "Chinese", "ko": "Korean",
    "vi": "Vietnamese", "id": "Indonesian",
}  # fmt: skip

# Skills a learner rates for each language they've started (CEFR treats them separately).
SKILLS = ("vocabulary", "grammar", "reading", "listening", "speaking", "writing")
RATINGS = ("weak", "okay", "strong")

# Rank bands of the ~3,000-word decks: (first rank, last rank).
BANDS: tuple[tuple[int, int], ...] = (
    (1, 100), (101, 300), (301, 600), (601, 1000), (1001, 1600), (1601, 2300), (2301, 3000),
)  # fmt: skip
PER_BAND = 6
KNOWN_BAND = 0.8  # bands answered at least this well are marked known
LEVELS_BY_SIZE = ((150, "A0"), (500, "A1"), (1000, "A2"), (1800, "B1"), (2500, "B2"))
KANA_RANKS = 92  # the Japanese deck opens with hiragana + katakana


def desktop_pet_offered() -> bool:
    """Glotti on the desktop comes with the Mac companion app of a server; DeepGlottt for Mac
    (which runs everything itself, DEEPGLOTTT_DESKTOP=1) has no pet, so it doesn't offer one."""
    return os.environ.get("DEEPGLOTTT_DESKTOP") != "1"


def setup_state(store: LanguageStore) -> dict:
    learner = store.learner()
    return {
        **learner,
        "desktop_pet_offered": desktop_pet_offered(),
        "fluent_choices": FLUENT_CHOICES,
        "skill_names": list(SKILLS),
        "deck_languages": {code: lang.name for code, lang in LANGUAGES.items()},
        "profiles": store.profiles(),
    }


def save_setup(
    store: LanguageStore,
    fluent: list[str],
    started: list[str],
    want: list[str],
    pet_name: str | None,
    skills: dict | None = None,
    desktop_pet: bool | None = None,
) -> dict:
    fluent = [c for c in dict.fromkeys(fluent) if c in FLUENT_CHOICES] or ["en"]
    started = [c for c in dict.fromkeys(started) if c in LANGUAGES and c not in fluent]
    want = [
        c for c in dict.fromkeys(want) if c in LANGUAGES and c not in fluent and c not in started
    ]
    started_before = store.learner().get("started") or []
    for code in LANGUAGES:
        if code in started:
            store.update_profile(code, {"active": True, "mode": "reactivation"})
        elif code in want:
            # Setup can be opened again later: a language already under way keeps its level.
            fresh = code not in started_before and not store.started_count(code)
            start = {"mode": "foundation", "level": "A0"} if fresh else {}
            store.update_profile(code, {"active": True, **start})
        else:
            store.update_profile(code, {"active": False})
    store.update_learner(
        {
            "fluent": fluent,
            "started": started,
            "want": want,
            "onboarded": True,
            "skills": {
                code: {
                    k: v
                    for k, v in (skills or {}).get(code, {}).items()
                    if k in SKILLS and v in RATINGS
                }
                for code in started
                if (skills or {}).get(code)
            },
            **({"pet_name": pet_name.strip()[:24]} if pet_name and pet_name.strip() else {}),
            **({"desktop_pet": desktop_pet} if desktop_pet is not None else {}),
        }
    )
    return setup_state(store)


def update_pet(store: LanguageStore, name: str | None = None, desktop: bool | None = None) -> dict:
    """Rename the pet or turn the desktop pet on or off (from Settings or the pet itself)."""
    changes: dict = {}
    if name is not None and name.strip():
        changes["pet_name"] = name.strip()[:24]
    if desktop is not None:
        changes["desktop_pet"] = desktop
    learner = store.update_learner(changes) if changes else store.learner()
    return {"pet_name": learner["pet_name"], "desktop_pet": learner["desktop_pet"]}


def band_of(rank: int, offset: int = 0) -> int | None:
    for index, (first, last) in enumerate(BANDS):
        if first + offset <= rank <= last + offset:
            return index
    return None


def placement_items(store: LanguageStore, code: str, seed: int | None = None) -> dict:
    require_language(code)
    store.ensure_seeded(code)
    offset = KANA_RANKS if code == "ja" else 0
    rng = random.Random(seed)
    bands = []
    for index, (first, last) in enumerate(BANDS):
        candidates = [
            w
            for w in store.words_in_rank_range(code, first + offset, last + offset)
            if w.get("pos") in {"noun", "verb", "adj", "adv"} and w.get("glosses")
        ]
        picks = rng.sample(candidates, min(PER_BAND, len(candidates)))
        bands.append(
            {
                "band": index,
                "ranks": [first, last],
                "items": [
                    {
                        "id": w["id"],
                        "word": w["word"],
                        "reading": w.get("reading"),
                        "gender": w.get("gender"),
                        "pos": w.get("pos"),
                        "meaning": "; ".join(g["text"] for g in w["glosses"][:2]),
                    }
                    for w in picks
                ],
            }
        )
    from deepglottt.language_learning.grammar_check import grammar_items

    return {
        "lang": code,
        "bands": bands,
        "kana_check": code == "ja",
        "grammar": grammar_items(code),
    }


def level_for(size: float) -> str:
    for limit, level in LEVELS_BY_SIZE:
        if size < limit:
            return level
    return "C1"


def apply_placement(
    store: LanguageStore,
    code: str,
    answers: list[dict],
    knows_kana: dict | None = None,
    grammar_answers: list[dict] | None = None,
) -> dict:
    """answers: [{"band": i, "known": bool}]. Unanswered bands count as unknown."""
    require_language(code)
    store.ensure_seeded(code)
    offset = KANA_RANKS if code == "ja" else 0
    scores = []
    for index, (first, last) in enumerate(BANDS):
        rows = [a for a in answers if a.get("band") == index]
        share = sum(1 for a in rows if a.get("known")) / len(rows) if rows else 0.0
        scores.append(
            {"band": index, "ranks": [first, last], "answered": len(rows), "known": share}
        )
    estimate = sum(s["known"] * (s["ranks"][1] - s["ranks"][0] + 1) for s in scores)
    from deepglottt.language_learning.grammar_check import grammar_level, lower_level

    vocabulary_level = level_for(estimate)
    grammar = grammar_level(code, grammar_answers or [])
    # Recognising words isn't the same as using them: the overall level is the lower of the two.
    level = lower_level(vocabulary_level, grammar) if grammar else vocabulary_level
    marked = 0
    now = now_utc()
    # Mark the leading run of bands the learner clearly knows; stop at the first gap.
    for score in scores:
        if score["answered"] == 0 or score["known"] < KNOWN_BAND:
            break
        first, last = score["ranks"]
        marked += store.mark_known_range(code, first + offset, last + offset, now)
    if code == "ja" and knows_kana:
        if knows_kana.get("hiragana"):
            marked += store.mark_known_range(code, 1, 46, now)
        if knows_kana.get("katakana"):
            marked += store.mark_known_range(code, 47, KANA_RANKS, now)
    store.update_profile(code, {"level": level, "mode": "reactivation", "active": True})
    results = dict(store.learner().get("placement") or {})
    results[code] = {
        "estimate": round(estimate),
        "level": level,
        "vocabulary_level": vocabulary_level,
        "grammar_level": grammar,
        "marked_known": marked,
        "at": now.isoformat(),
    }
    store.update_learner({"placement": results})
    return {
        "lang": code,
        "estimate": round(estimate),
        "level": level,
        "vocabulary_level": vocabulary_level,
        "grammar_level": grammar,
        "marked_known": marked,
        "bands": scores,
    }
