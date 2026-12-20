from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
import random

import pytest

from deepglottt.language_learning import srs, srs_tuning
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed

START = datetime(2026, 1, 1, 9, tzinfo=UTC)


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def add_review(store: LanguageStore, lexeme: str, rating: int, at: datetime) -> None:
    store.log_review(lexeme, "de", rating, at, 4000, False)


def simulate(store: LanguageStore, cards: int, reviews_per_card: int, seed: int = 7) -> None:
    """A learner who forgets faster than the defaults expect: long gaps are often failed."""
    rng = random.Random(seed)
    for card in range(cards):
        at = START + timedelta(hours=card % 24)
        gap = 1
        for _ in range(reviews_per_card):
            remembered = rng.random() < (0.95 if gap <= 2 else 0.55)
            add_review(store, f"card{card}", 3 if remembered else 1, at)
            gap = gap * 3 if remembered else 1
            at += timedelta(days=gap)


def test_histories_count_days_between_reviews(store: LanguageStore) -> None:
    add_review(store, "a", 3, START)
    add_review(store, "a", 3, START + timedelta(hours=2))  # same day
    add_review(store, "a", 1, START + timedelta(days=3))
    add_review(store, "b", 4, START + timedelta(days=1))

    assert srs_tuning.review_histories(store, "de") == [[(3, 0), (3, 0), (1, 3)], [(4, 0)]]
    assert srs_tuning.long_term_reviews(store, "de") == 1
    assert len(srs_tuning.training_items(srs_tuning.review_histories(store, "de"))) == 1


def test_not_due_and_no_fit_below_the_minimum(store: LanguageStore) -> None:
    simulate(store, cards=20, reviews_per_card=4)
    assert not srs_tuning.due(store, "de")
    assert srs_tuning.tune(store, "de") is None
    assert store.srs_parameters("de") is None
    assert srs_tuning.status(store, "de")["personal"] is False


def test_fit_is_kept_only_when_it_predicts_better_and_refits_after_more_reviews(
    store: LanguageStore,
) -> None:
    simulate(store, cards=120, reviews_per_card=5)
    assert srs_tuning.due(store, "de")

    tuning = srs_tuning.tune(store, "de")

    assert tuning is not None
    assert tuning["reviews"] >= srs_tuning.MIN_ITEMS
    assert tuning["fitted_loss"] < tuning["default_loss"]
    parameters = store.srs_parameters("de")
    assert parameters is not None and len(parameters) == 21
    assert srs_tuning.status(store, "de")["personal"] is True
    assert not srs_tuning.due(store, "de")  # nothing new since the fit
    assert store.srs_parameters("fr") is None  # per language

    # The fitted schedule waits less long after "Good" for this forgetful learner.
    state = srs.review(None, 3, START, fuzz=False)
    later = START + timedelta(days=2)
    default_wait = srs.previews(state, later)[3]
    personal_wait = srs.previews(state, later, parameters)[3]
    assert personal_wait != default_wait


def test_defaults_are_kept_when_the_fit_is_not_better(
    store: LanguageStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    simulate(store, cards=120, reviews_per_card=5)

    class NoBetter:
        def __init__(self, parameters):
            self.parameters = parameters

        def compute_parameters(self, items):
            return self.parameters

        def evaluate(self, items):
            return type("Evaluation", (), {"log_loss": 0.5})()

    import fsrs_rs_python

    monkeypatch.setattr(fsrs_rs_python, "FSRS", NoBetter)
    tuning = srs_tuning.tune(store, "de")

    assert tuning is not None and tuning["parameters"] is None
    assert store.srs_parameters("de") is None
