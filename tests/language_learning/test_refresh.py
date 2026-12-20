from __future__ import annotations

import json

import pytest

from deepglottt.language_learning import instructor, refresh, service, study_plan
from deepglottt.language_learning.grammar_check import GRAMMAR
from tests.language_learning.test_study_plan import EVERY_DAY, no_ai, only, store  # noqa: F401


def right(code: str, levels: set[str]) -> list[dict]:
    """Grammar answers: right at these levels, wrong elsewhere."""
    return [
        {"index": i, "choice": answer if level in levels else "x"}
        for i, (level, _p, _c, answer) in enumerate(GRAMMAR[code])
        if level >= "B1"
    ]


def test_items_are_the_upper_bands_and_grammar_from_b1(store) -> None:  # noqa: F811
    test = refresh.items(store, "fr", seed=1)
    assert test["fast"] and [b["band"] for b in test["bands"]] == [3, 4, 5, 6]
    assert {g["level"] for g in test["grammar"]} == {"B1", "B2", "C1"}


def test_grammar_level_takes_a1_a2_as_known() -> None:
    assert refresh.grammar_level("fr", right("fr", {"B1", "B2"})) == "B2"
    assert refresh.grammar_level("fr", right("fr", {"B1", "B2", "C1"})) == "C1"
    assert refresh.grammar_level("fr", right("fr", set())) == "A2"
    assert (
        refresh.missed_points("fr", right("fr", {"B1", "B2"}))[0]
        == "Quoi qu'il dise, je ne changerai pas d'avis."
    )


def test_apply_puts_the_language_on_the_fast_track(store) -> None:  # noqa: F811
    store.update_profile("fr", {"active": True, "mode": "reactivation", "level": "A1"})
    answers = [{"band": b, "known": b < 6} for b in (3, 4, 5, 6) for _ in range(6)]
    result = refresh.apply(store, "fr", answers, right("fr", {"B1"}))
    assert result["fast_track"] and not result["full_test"]
    # The test seeds 40 words per language, all inside the first 600 ranks.
    assert result["marked_known"] == 40
    assert (
        result["vocabulary_level"] == "B2"
        and result["grammar_level"] == "B1"
        and result["level"] == "B1"
    )
    assert store.profile("fr")["level"] == "B1"
    assert refresh.track(store, "fr")["missed"]
    state = service.fast_track_state(store, "fr")
    assert state == {"offered": True, "on": True, "level": "B1", "at": state["at"]}
    refresh.leave(store, "fr")
    assert refresh.track(store, "fr") is None


def test_little_left_sends_back_to_the_full_test(store) -> None:  # noqa: F811
    store.update_profile("fr", {"active": True, "mode": "reactivation"})
    result = refresh.apply(store, "fr", [{"band": 3, "known": False}] * 6, [])
    assert result["full_test"] and not result["fast_track"] and result["marked_known"] == 0
    assert refresh.track(store, "fr") is None


@pytest.mark.asyncio
async def test_fast_track_plan_has_no_lessons(store, no_ai) -> None:  # noqa: F811
    from tests.language_learning.test_study_plan import add_course

    only(store, "fr", "de")
    store.update_profile("fr", {"mode": "reactivation"})
    add_course(store, "fr", "fra1", 10)
    add_course(store, "de", "dea1", 10)
    refresh.apply(store, "fr", [{"band": b, "known": True} for b in (3, 4) for _ in range(6)], [])
    view = await study_plan.create_plan(
        store,
        {"weeks": 2, "weekdays": EVERY_DAY, "minutes": 60, "tz": "UTC",
         "languages": [{"code": "fr", "priority": "focus"}, {"code": "de", "priority": "steady", "pace": 3}]},
    )  # fmt: skip
    langs = {x["code"]: x for x in view["plan"]["languages"]}
    assert langs["fr"]["fast_track"] and not langs["de"]["fast_track"]
    fr_kinds = {s["kind"] for s in view["sessions"] if s["lang"] == "fr"}
    assert fr_kinds == {"review", "talk", "reading", "listening", "drill"}
    assert any(s["target"] == refresh.HUNT for s in view["sessions"] if s["lang"] == "fr")
    assert any(s["kind"] == "lesson" for s in view["sessions"] if s["lang"] == "de")
    # A textbook pace of the learner's own wins over the fast track.
    settings = study_plan.clean_settings(
        store, {"languages": [{"code": "fr", "priority": "focus", "pace": 2}]}
    )
    assert settings["languages"][0]["fast_track"] is False


@pytest.mark.asyncio
async def test_error_hunt_drill(store, monkeypatch) -> None:  # noqa: F811
    store.update_profile("fr", {"active": True, "mode": "reactivation"})
    refresh.apply(store, "fr", [{"band": 3, "known": True}] * 6, right("fr", {"B1"}))
    prompts: list[str] = []
    exercises = [
        {"type": "choice", "prompt": "Which part is wrong? Je suis allé hier.", "choices": ["suis", "allé", "hier"], "answer": "hier"},
        {"type": "fill", "prompt": "Fix the part in [brackets]: Il faut que tu [fais] ça.", "answer": "fasses"},
        {"type": "fill", "prompt": "Fix the part in [brackets]: Elle [a allé] au cinéma.", "answer": "est allée"},
    ]  # fmt: skip

    async def claude(system: str, prompt: str, model: str = "haiku") -> str:
        prompts.append(system + prompt)
        return json.dumps({"exercises": exercises})

    monkeypatch.setattr(instructor, "claude_complete", claude)
    drill = await instructor.make_drill(store, "fr", topic=refresh.HUNT)
    assert drill["topic"] == "Error hunt" and len(drill["exercises"]) == 3
    assert "error hunt" in prompts[0] and "Grammar they missed in their placement" in prompts[0]


def test_routes(store, monkeypatch) -> None:  # noqa: F811
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from deepglottt.api.routers import languages as router_module

    store.update_profile("fr", {"active": True, "mode": "reactivation"})
    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)
    test = client.get("/api/languages/fr/placement?fast=true").json()
    assert test["fast"] and test["bands"][0]["band"] == 3
    done = client.post(
        "/api/languages/fr/placement",
        json={"fast": True, "answers": [{"band": 3, "known": True}] * 6},
    ).json()
    assert done["fast_track"]
    assert client.delete("/api/languages/fr/fast-track").json() == {"ok": True}
    assert refresh.track(store, "fr") is None


def test_offered_only_where_something_comes_back(store) -> None:  # noqa: F811
    for code in ("fr", "pl", "de"):
        store.update_profile(code, {"active": True, "mode": "reactivation"})
    store.update_learner({
        "placement": {"fr": {"vocabulary_level": "A2"}, "pl": {"vocabulary_level": "A0"}},
        "skills": {"pl": {"vocabulary": "weak", "grammar": "weak"}, "de": {"grammar": "strong"}},
    })  # fmt: skip
    assert refresh.offered(store, "fr") and refresh.offered(store, "de")
    assert not refresh.offered(store, "pl")
    store.update_profile("fr", {"mode": "foundation"})
    assert not refresh.offered(store, "fr")
    assert refresh.offered(store, "nl") is False  # not in refresher mode
