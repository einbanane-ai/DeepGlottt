"""Supported target languages and the learner's default profile."""

from __future__ import annotations

from dataclasses import dataclass
import re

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


# Articles written in front of a noun in textbooks and flashcards, taken off to find its word.
NOUN_ARTICLES: dict[str, tuple[str, ...]] = {
    "de": ("der", "die", "das", "ein", "eine", "einen", "dem", "den", "des"),
    "fr": ("le", "la", "les", "l'", "l’", "un", "une", "des", "du"),
    "nl": ("de", "het", "een", "'t", "’t"),
}


# French nouns with an "h aspiré" keep le/la: "le héros", never "l'héros".
_H_ASPIRE = re.compile(
    r"(hache|hachis|haie|haillon|haine|hall(?!u)|halo(?!g)|halte|hamac|hamburger|hameau|hamster|"
    r"hanche|hand|hangar|hanneton|hantise|haras|harcèlement|hardiesse|harem|hareng|haricot|"
    r"harnais|harpe|hasard|hâte|hausse|haut|havre|hérisson|hernie|héron|héros|hêtre|heurt|hibou|"
    r"hiérarchie|hippie|hobby|hochet|hockey|hollandais|homard|hongrois|honte|hoquet|horde|hors|"
    r"hot-dog|hotte|houblon|houle|housse|houx|hublot|huée|huit|hurlement|hutte|onze|oui)",
    re.I,
)


def article_for(code: str, word: str, gender: str) -> str | None:
    """The definite article a noun is learned with ("l'" before a French vowel sound)."""
    article = (LANGUAGES[code].articles or {}).get(gender)
    if code == "fr" and article in ("le", "la"):
        if re.match(r"[aeiouhàâæéèêëîïôœûù]", word, re.I) and not _H_ASPIRE.match(word):
            return "l'"
    return article


def without_article(text: str, code: str) -> str:
    """ "der Hund" -> "Hund", "l'école" -> "école"; anything else unchanged."""
    text = text.strip()
    lowered = text.lower()
    for article in NOUN_ARTICLES.get(code, ()):
        elided = article in ("l'", "l’")
        if lowered.startswith(article if elided else article + " "):
            return text[len(article) :].strip() or text
    return text


def require_language(code: str) -> Language:
    try:
        return LANGUAGES[code]
    except KeyError as exc:
        raise KeyError(f"Unsupported language: {code}") from exc
