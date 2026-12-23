from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from deepglottt.language_learning import service
from deepglottt.language_learning.badges import badges, runs
from deepglottt.language_learning.store import LanguageStore

TODAY = date(2026, 12, 22)


@pytest.fixture
def store(tmp_path):
    return LanguageStore(tmp_path / "languages.db")


def study(store, lang, days_ago):
    for n in days_ago:
        at = datetime(2026, 12, 22, 12, tzinfo=UTC) - timedelta(days=n)
        store.log_review(f"{lang}:x", lang, 3, at, None, False)


def test_runs():
    days = [TODAY - timedelta(days=n) for n in (1, 2, 5, 6, 7)]
    assert runs(days, TODAY) == (2, 3)  # today is still open
    assert runs(days, TODAY + timedelta(days=2)) == (0, 3)
    assert runs([], TODAY) == (0, 0)


def test_a_stripe_per_language_with_its_own_rank(store):
    study(store, "nl", [0])
    study(store, "de", range(20, 50))  # 30 in a row, long over
    earned = badges(store, TODAY, ZoneInfo("UTC"))
    assert [b["code"] for b in earned] == ["de", "nl"]
    assert earned[0] == {
        "code": "de", "streak": 0, "best": 30, "rank": "silver",
        "next": {"rank": "gold", "days": 100},
    }  # fmt: skip
    assert earned[1]["rank"] == "plain" and earned[1]["next"]["days"] == 7


@pytest.mark.parametrize(
    ("days", "rank"), [(6, "plain"), (7, "bronze"), (100, "gold"), (365, "diamond")]
)
def test_rank_thresholds(store, days, rank):
    study(store, "fr", range(days))
    (badge,) = badges(store, TODAY, ZoneInfo("UTC"))
    assert badge["rank"] == rank
    assert (badge["next"] is None) == (rank == "diamond")


def test_days_are_the_learners_own(store):
    # 23:30 and 00:30 in New York: two days there, one in UTC.
    for at in (
        datetime(2026, 12, 22, 4, 30, tzinfo=UTC),
        datetime(2026, 12, 22, 5, 30, tzinfo=UTC),
    ):
        store.log_review("pl:x", "pl", 3, at, None, False)
    assert badges(store, TODAY, ZoneInfo("America/New_York"))[0]["best"] == 2
    assert badges(store, TODAY, ZoneInfo("UTC"))[0]["best"] == 1


def test_overview_carries_the_badges(store):
    assert service.overview(store)["badges"] == []
