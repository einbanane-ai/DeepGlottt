"""Fit the FSRS review schedule to the learner's own memory, per language.

The scheduler starts from FSRS's default parameters, which are fitted on many
people. Once a language has enough review history, the optimizer (fsrs-rs, no
PyTorch needed) fits parameters to this learner. They are only kept when they
predict this learner's recall better than the defaults (lower log loss on the
same history), and they are refitted as more reviews come in.

A training item is one card's review history up to a review that came on a later
day than the one before it (a "long-term" review): FSRS learns from how well the
card was remembered after each gap. Days are UTC calendar days.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging
import threading

from deepglottt.language_learning.store import LanguageStore

logger = logging.getLogger(__name__)

# Long-term reviews needed before a first fit, and new ones before a refit.
MIN_ITEMS = 400
REFIT_AFTER = 200

_running: set[tuple[str, str]] = set()  # (database, language): accounts tune separately
_running_lock = threading.Lock()


def _day(stamp: str) -> int:
    return datetime.fromisoformat(stamp).astimezone(UTC).date().toordinal()


def review_histories(store: LanguageStore, code: str) -> list[list[tuple[int, int]]]:
    """Each card's reviews as (rating, days since the previous review), oldest first."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT lexeme_id, rating, reviewed_at FROM reviews WHERE lang=? "
            "ORDER BY lexeme_id, reviewed_at",
            (code,),
        ).fetchall()
    histories: list[list[tuple[int, int]]] = []
    card, previous_day, history = None, 0, []
    for row in rows:
        if row["lexeme_id"] != card:
            if history:
                histories.append(history)
            card, history, previous_day = row["lexeme_id"], [], _day(row["reviewed_at"])
        day = _day(row["reviewed_at"])
        history.append((int(row["rating"]), day - previous_day if history else 0))
        previous_day = day
    if history:
        histories.append(history)
    return histories


def training_items(histories: list[list[tuple[int, int]]]) -> list:
    """One item per long-term review: the card's history up to and including it."""
    from fsrs_rs_python import FSRSItem, FSRSReview

    items = []
    for history in histories:
        for end in range(1, len(history)):
            if history[end][1] > 0:
                items.append(
                    FSRSItem([FSRSReview(rating, delta) for rating, delta in history[: end + 1]])
                )
    return items


def long_term_reviews(store: LanguageStore, code: str) -> int:
    """Counted in the database: this runs after every review. Stamps are stored in UTC."""
    with store.connect() as conn:
        # Per card, each day after the first one with a review holds one long-term review.
        return conn.execute(
            "SELECT COALESCE(SUM(days - 1), 0) FROM (SELECT COUNT(DISTINCT substr(reviewed_at, 1, 10)) "
            "AS days FROM reviews WHERE lang=? GROUP BY lexeme_id)",
            (code,),
        ).fetchone()[0]


def due(store: LanguageStore, code: str) -> bool:
    """Whether a (re)fit is worth running now. Cheap enough to call after every review."""
    tuning = store.srs_tuning(code)
    have = long_term_reviews(store, code)
    if have < MIN_ITEMS:
        return False
    return tuning is None or have - tuning["reviews"] >= REFIT_AFTER


def tune(store: LanguageStore, code: str) -> dict | None:
    """Fit and store parameters for one language; returns what was recorded."""
    from fsrs_rs_python import DEFAULT_PARAMETERS, FSRS

    items = training_items(review_histories(store, code))
    if len(items) < MIN_ITEMS:
        return None
    default_loss = FSRS(list(DEFAULT_PARAMETERS)).evaluate(items).log_loss
    fitted = list(FSRS(list(DEFAULT_PARAMETERS)).compute_parameters(items))
    fitted_loss = FSRS(fitted).evaluate(items).log_loss
    better = fitted_loss < default_loss
    store.save_srs_tuning(
        code,
        parameters=fitted if better else None,
        reviews=len(items),
        default_loss=default_loss,
        fitted_loss=fitted_loss,
    )
    logger.info(
        "FSRS tuning %s: %d reviews, log loss %.4f -> %.4f (%s)",
        code,
        len(items),
        default_loss,
        fitted_loss,
        "kept" if better else "defaults kept",
    )
    return store.srs_tuning(code)


def tune_in_background(store: LanguageStore, code: str) -> bool:
    """Start a fit on a worker thread unless one is already running for this language."""
    with _running_lock:
        key = (str(store.db_path), code)
        if key in _running:
            return False
        _running.add(key)

    def run() -> None:
        try:
            tune(store, code)
        except Exception:
            logger.warning("FSRS tuning failed for %s", code, exc_info=True)
        finally:
            with _running_lock:
                _running.discard(key)

    threading.Thread(target=run, name=f"fsrs-tune-{code}", daemon=True).start()
    return True


def maybe_tune(store: LanguageStore, code: str) -> None:
    try:
        if due(store, code):
            tune_in_background(store, code)
    except Exception:
        logger.debug("FSRS tuning check failed for %s", code, exc_info=True)


def status(store: LanguageStore, code: str) -> dict:
    """For the Progress tab: is the schedule personal yet, and from how many reviews."""
    tuning = store.srs_tuning(code)
    return {
        "personal": bool(tuning and tuning["parameters"]),
        "reviews": long_term_reviews(store, code),
        "needed": MIN_ITEMS,
        "fitted_reviews": tuning["reviews"] if tuning else 0,
        "fitted_at": tuning["fitted_at"] if tuning else None,
    }
