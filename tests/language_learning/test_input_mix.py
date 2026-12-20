from __future__ import annotations

import pytest

from deepglottt.language_learning import instructor, study_plan
from tests.language_learning.test_study_plan import EVERY_DAY, add_course, no_ai, only, store  # noqa: F401


def day(kind: str, target: str = "") -> dict:
    return {"kind": kind, "title": kind, "detail": "", "target": target}


def test_tilt_to_input_reaches_two_thirds_and_keeps_lessons() -> None:
    days = [day("lesson", "l1"), day("talk", "food"), day("drill", "cases"), day("talk", "travel"),
            day("drill", "gender"), day("reading", "daily"), day("test", "l1"), day("talk", "work"),
            day("drill", "verbs"), day("mock", "goethe-b1:lesen")]  # fmt: skip
    out = instructor.tilt_to_input(days)
    free = [d for d in out if d["kind"] in ("talk", "drill", "reading", "listening")]
    assert (
        sum(d["kind"] in instructor.INPUT_KINDS for d in free) >= len(free) * instructor.INPUT_SHARE
    )
    assert [d["kind"] for d in out if d["kind"] in ("lesson", "test", "mock")] == [
        "lesson",
        "test",
        "mock",
    ]
    assert {"talk", "drill"} <= {d["kind"] for d in out}  # one of each stays
    kinds = [d["kind"] for d in out]
    assert "listening" in kinds and any(d["target"] == "series" for d in out)


def test_listening_sessions_link_and_tick_off() -> None:
    assert instructor.session_link("fr", "listening", "", "s1") == "/languages/fr?tab=listen"
    cleaned = instructor.clean_days(
        {"days": [{"kind": "listening", "title": "L", "target": "junk"}, {"kind": "reading", "title": "R", "target": "series"}]},
        2, [], "fr",
    )  # fmt: skip
    assert [(d["kind"], d["target"]) for d in cleaned] == [("listening", ""), ("reading", "series")]


@pytest.mark.asyncio
async def test_input_first_plan(store, no_ai) -> None:  # noqa: F811
    only(store, "fr", "de")
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 60, "tz": "UTC",
         "languages": [{"code": "fr", "priority": "focus", "input": "input"}, {"code": "de", "priority": "steady"}]},
    )  # fmt: skip
    langs = {x["code"]: x for x in view["plan"]["languages"]}
    assert langs["fr"]["input"] == "input" and langs["de"]["input"] == "balanced"
    fr = [s for s in view["sessions"] if s["lang"] == "fr" and s["kind"] != "review"]
    assert sum(s["kind"] in instructor.INPUT_KINDS for s in fr) >= len(fr) * instructor.INPUT_SHARE
    assert langs["fr"]["input_sessions"] == sum(s["kind"] in instructor.INPUT_KINDS for s in fr)
    assert (
        study_plan.clean_settings(store, {"languages": [{"code": "fr", "input": "nonsense"}]})[
            "languages"
        ][0]["input"]
        == "balanced"
    )
