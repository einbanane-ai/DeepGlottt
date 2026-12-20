"""English look-alikes first: a new language starts with words an English speaker can already read.

While a learner is a beginner (level A0 or A1, fewer than ``MAX_STARTED`` words started), new
words alternate between the usual frequency order and common words whose spelling and meaning
match English (Dutch *water*, German *Hand*, French *question*). Words the learner queued
themselves still come first.
"""

from __future__ import annotations

import re

from deepglottt.language_learning.false_friends import fold, similar

POOL_RANK = 2000  # look-alikes are pulled forward only from the common words
MIN_SIMILAR = 0.7
MIN_LENGTH = 3
MAX_STARTED = 300  # roughly the first weeks; after this the plain frequency order takes over
EASY_LEVELS = {"A0", "A1"}
# Etymological cognates that pass the spelling and gloss checks but don't help a beginner.
SKIP = {"fr:dan", "fr:louis", "de:Nazi", "de:Hast", "nl:jammeren"}


def first_gloss_words(word: dict) -> set[str]:
    glosses = word.get("glosses") or []
    if not glosses:
        return set()
    text = re.sub(r"\(.*?\)", "", glosses[0]["text"])
    return set(re.findall(r"[a-z]+", fold(text)))


def english_lookalike(word: dict) -> str | None:
    """The English word this one looks like and means, if any."""
    if f"{word.get('lang')}:{word['word']}" in SKIP or len(word["word"]) < MIN_LENGTH:
        return None
    links = word.get("links") or []
    if any(link.get("lang") == "en" and link.get("kind") == "false_friend" for link in links):
        return None
    meaning = first_gloss_words(word)
    for link in links:
        if link.get("lang") != "en" or link.get("kind") != "cognate":
            continue
        term = fold(link["term"])
        if (
            len(term) >= MIN_LENGTH
            and term in meaning
            and similar(word["word"], term) >= MIN_SIMILAR
        ):
            return link["term"]
    return None


def active(profile: dict, fluent: list[str], started: int) -> bool:
    return "en" in fluent and profile.get("level") in EASY_LEVELS and started < MAX_STARTED


def mix(fresh: list[dict], lookalikes: list[dict], limit: int) -> list[dict]:
    """Queued words first, then frequency order and look-alikes taking turns."""
    queued = [w for w in fresh if w.get("queued")]
    plain = [w for w in fresh if not w.get("queued")]
    taken = {w["id"] for w in queued}
    out = list(queued)
    sources = [plain, lookalikes]
    turn = 0
    while len(out) < limit and any(sources):
        source = sources[turn % 2] or sources[(turn + 1) % 2]
        word = source.pop(0)
        turn += 1
        if word["id"] not in taken:
            taken.add(word["id"])
            out.append(word)
    return out[:limit]
