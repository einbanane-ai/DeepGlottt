"""FSRS scheduling: a thin, pure wrapper over the ``fsrs`` package.

Card state is stored as plain columns; this module converts rows to
``fsrs.Card`` objects and back so the store never imports ``fsrs`` itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache

from fsrs import Card, Rating, Scheduler, State

DESIRED_RETENTION = 0.9
RATINGS = {1: Rating.Again, 2: Rating.Hard, 3: Rating.Good, 4: Rating.Easy}
STATE_NAMES = {State.Learning: "learning", State.Review: "review", State.Relearning: "relearning"}
STATES = {name: state for state, name in STATE_NAMES.items()}


@dataclass
class CardState:
    state: str
    step: int | None
    stability: float | None
    difficulty: float | None
    due: datetime
    last_review: datetime | None


Parameters = Sequence[float] | None  # the learner's fitted FSRS parameters; None = defaults


@lru_cache(maxsize=32)
def _scheduler(fuzz: bool, parameters: tuple[float, ...] | None) -> Scheduler:
    options = {"desired_retention": DESIRED_RETENTION, "enable_fuzzing": fuzz}
    return Scheduler(parameters=parameters, **options) if parameters else Scheduler(**options)


def scheduler(*, fuzz: bool = True, parameters: Parameters = None) -> Scheduler:
    """Shared: a scheduler only holds its settings, and building one per card is slow."""
    return _scheduler(fuzz, tuple(parameters) if parameters else None)


def _to_card(state: CardState | None) -> Card:
    # The id is ours to give: without one, fsrs sleeps a millisecond per card to make it unique.
    card = Card(card_id=0)
    if state is None:
        return card
    card.state = STATES[state.state]
    card.step = state.step
    card.stability = state.stability
    card.difficulty = state.difficulty
    card.due = state.due
    card.last_review = state.last_review
    return card


def _from_card(card: Card) -> CardState:
    return CardState(
        state=STATE_NAMES[card.state],
        step=card.step,
        stability=card.stability,
        difficulty=card.difficulty,
        due=card.due,
        last_review=card.last_review,
    )


def review(
    state: CardState | None,
    rating: int,
    now: datetime | None = None,
    *,
    fuzz: bool = True,
    parameters: Parameters = None,
) -> CardState:
    """Apply one review. ``state=None`` means the card is new."""

    if rating not in RATINGS:
        raise ValueError("Rating must be 1 (again), 2 (hard), 3 (good) or 4 (easy).")
    now = now or datetime.now(UTC)
    card, _log = scheduler(fuzz=fuzz, parameters=parameters).review_card(
        _to_card(state), RATINGS[rating], now
    )
    return _from_card(card)


def previews(
    state: CardState | None, now: datetime | None = None, parameters: Parameters = None
) -> dict[int, float]:
    """Seconds until the card would be due again for each rating (no fuzz)."""

    now = now or datetime.now(UTC)
    return {
        rating: max(
            0.0,
            (
                review(state, rating, now, fuzz=False, parameters=parameters).due - now
            ).total_seconds(),
        )
        for rating in RATINGS
    }


def retrievability(
    state: CardState | None, now: datetime | None = None, parameters: Parameters = None
) -> float | None:
    if state is None or state.stability is None:
        return None
    return float(
        scheduler(fuzz=False, parameters=parameters).get_card_retrievability(
            _to_card(state), now or datetime.now(UTC)
        )
    )
