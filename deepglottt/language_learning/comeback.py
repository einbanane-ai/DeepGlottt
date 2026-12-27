"""Coming back after a break (v2.3).

A week or more away leaves a pile of due cards, and new words keep arriving on top of it: the
pile is what makes people give up. While the pile is bigger than a couple of days' usual
reviews, a language is *catching up*:

- new words pause (the learner can keep them coming, per language);
- the cards most likely still remembered come first: they're the cheapest to keep, while a word
  already forgotten costs the same relearning now or tomorrow, so the fewest words are lost;
- the review tab says welcome back, how many cards waited and about how long they take, timed
  from the learner's own reviews.
"""

from __future__ import annotations

from datetime import datetime
import math
from statistics import median

from deepglottt.language_learning import srs
from deepglottt.language_learning.store import LanguageStore, iso, parse

AWAY_DAYS = 7  # this long since the last review: "welcome back"
MIN_BACKLOG = 50  # never catching up below this many due cards
LOAD_DAYS = 2  # catching up: more due than this many days of the learner's usual reviews
REVIEWS_PER_NEW_WORD = 7  # a usual day's reviews per daily new word, before there's history
HISTORY_DAYS = 30  # studied days the usual load and review time come from
DEFAULT_SECONDS = 8.0  # one review, before there's history
KEY = "comeback"  # learner setting: {code: "keep"} keeps new words coming while catching up


def _history(store: LanguageStore, code: str) -> tuple[datetime | None, float | None, float]:
    """(last review, reviews per studied day, seconds per review) for one language."""
    with store.connect() as conn:
        last = conn.execute(
            "SELECT MAX(reviewed_at) AS at FROM reviews WHERE lang=?", (code,)
        ).fetchone()["at"]
        days = conn.execute(
            "SELECT substr(reviewed_at, 1, 10) AS day, COUNT(*) AS n FROM reviews WHERE lang=? "
            "GROUP BY day ORDER BY day DESC LIMIT ?",
            (code, HISTORY_DAYS),
        ).fetchall()
        times = [
            r["duration_ms"]
            for r in conn.execute(
                "SELECT duration_ms FROM reviews WHERE lang=? AND duration_ms > 0 "
                "ORDER BY reviewed_at DESC LIMIT 200",
                (code,),
            )
        ]
    per_day = sum(r["n"] for r in days) / len(days) if days else None
    # Long pauses on a card (the learner walked away) would skew a mean: the median, capped.
    seconds = min(60.0, median(times) / 1000) if times else DEFAULT_SECONDS
    return (parse(last) if last else None), per_day, seconds


def keeps_new_words(store: LanguageStore, code: str) -> bool:
    return (store.learner().get(KEY) or {}).get(code) == "keep"


def set_new_words(store: LanguageStore, code: str, keep: bool) -> None:
    choices = dict(store.learner().get(KEY) or {})
    if keep:
        choices[code] = "keep"
    else:
        choices.pop(code, None)
    store.update_learner({KEY: choices})


def state(store: LanguageStore, code: str, due: int, daily_new: int, now: datetime) -> dict:
    """Where a language stands after a break. `due`: cards due now."""
    last, per_day, seconds = _history(store, code)
    usual = per_day if per_day else REVIEWS_PER_NEW_WORD * max(1, daily_new)
    limit = max(MIN_BACKLOG, math.ceil(LOAD_DAYS * usual))
    catching_up = due > limit
    keep = keeps_new_words(store, code)
    away = (now - last).days if last else None
    return {
        "away_days": away if away is not None and away >= AWAY_DAYS else None,
        "last_review": iso(last) if last else None,
        "due": due,
        "minutes": math.ceil(due * seconds / 60) if due else 0,
        "backlog_limit": limit,
        "catching_up": catching_up,
        # The usual day's reviews come on top of the pile, so ~one usual day clears less.
        "days_to_clear": max(1, math.ceil((due - limit) / usual) + 1) if catching_up else 0,
        "keep_new_words": keep,
        "new_paused": catching_up and not keep,
    }


def order(
    cards: list[dict], now: datetime, card_state, parameters: srs.Parameters = None
) -> list[dict]:
    """Due cards, the most likely still remembered first."""

    def recall(card: dict) -> float:
        value = srs.retrievability(card_state(card), now, parameters)
        return value if value is not None else 0.0

    return sorted(cards, key=recall, reverse=True)
