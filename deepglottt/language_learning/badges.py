"""Glotti's stripes: one flag per language studied, with a border for the best streak in it.

A stripe is earned with the first day of reviews in a language. Its border follows the best run
of days in a row *in that language* and is never taken away, like a medal: a missed day ends the
streak, not the rank.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from deepglottt.language_learning.languages import LANGUAGES
from deepglottt.language_learning.store import LanguageStore

# (days in a row, border), lowest first. The web and Mac pets draw a border for each name.
RANKS = ((1, "plain"), (7, "bronze"), (30, "silver"), (100, "gold"), (365, "diamond"))


def runs(days: Iterable[date], today: date) -> tuple[int, int]:
    """(current streak, best streak). Today still open doesn't break the current one."""
    studied = set(days)
    streak = 0
    cursor = today if today in studied else today - timedelta(days=1)
    while cursor in studied:
        streak += 1
        cursor -= timedelta(days=1)
    best = run = 0
    previous: date | None = None
    for day in sorted(studied):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return streak, best


def badges(store: LanguageStore, today: date, tz: ZoneInfo) -> list[dict]:
    """The stripes earned so far, in the languages' usual order."""
    days: dict[str, set[date]] = {}
    for lang, at in store.review_minutes():
        days.setdefault(lang, set()).add(at.astimezone(tz).date())
    result = []
    for code in LANGUAGES:
        if code not in days:
            continue
        streak, best = runs(days[code], today)
        rank = [name for need, name in RANKS if best >= need][-1]
        ahead = next(((need, name) for need, name in RANKS if best < need), None)
        result.append(
            {
                "code": code,
                "streak": streak,
                "best": best,
                "rank": rank,
                "next": {"rank": ahead[1], "days": ahead[0]} if ahead else None,
            }
        )
    return result
