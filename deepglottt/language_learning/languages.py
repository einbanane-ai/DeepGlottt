"""Supported target languages and the learner's default profile."""

from __future__ import annotations

from dataclasses import dataclass

LEVELS = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")
MODES = ("foundation", "reactivation")


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    native_name: str
    # Nouns carry grammatical gender that the card should show with the word.
    has_gender: bool
    # Script needs a reading aid (furigana / romanization).
    needs_reading: bool
    articles: dict[str, str]


LANGUAGES: dict[str, Language] = {
    "de": Language("de", "German", "Deutsch", True, False, {"m": "der", "f": "die", "n": "das"}),
    "fr": Language("fr", "French", "Français", True, False, {"m": "le", "f": "la"}),
    "pl": Language("pl", "Polish", "Polski", True, False, {}),
    "ja": Language("ja", "Japanese", "日本語", False, True, {}),
    # Dutch nouns are "de" (common: masculine or feminine) or "het" (neuter).
    "nl": Language(
        "nl", "Dutch", "Nederlands", True, False, {"m": "de", "f": "de", "c": "de", "n": "het"}
    ),
}

# Defaults reflect the first learner (English native): rusty German, dormant
# French, beginner Polish and Japanese. Everything is editable from the UI.
DEFAULT_PROFILES: dict[str, dict] = {
    "de": {"level": "B1", "mode": "reactivation", "daily_new": 15},
    "fr": {"level": "B1", "mode": "reactivation", "daily_new": 15},
    "pl": {"level": "A0", "mode": "foundation", "daily_new": 10},
    "ja": {"level": "A0", "mode": "foundation", "daily_new": 10},
    "nl": {"level": "A0", "mode": "foundation", "daily_new": 10},
}


def require_language(code: str) -> Language:
    try:
        return LANGUAGES[code]
    except KeyError as exc:
        raise KeyError(f"Unsupported language: {code}") from exc
