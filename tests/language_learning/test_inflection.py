from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import random

import pytest

from deepglottt.language_learning import analytics, inflection
from deepglottt.language_learning.store import LanguageStore, lexeme_id


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    return LanguageStore(tmp_path / "languages.db")  # the real starter decks


def test_every_language_has_tables_for_its_common_words() -> None:
    para = inflection.paradigm
    assert inflection.cells("de", "sein", para("de", "present"))["2s"] == ["bist"]
    assert inflection.cells("de", "gehen", para("de", "perfect"))["1s"] == ["bin gegangen"]
    assert inflection.cells("de", "Haus", para("de", "cases"))["dat.s"] == ["Haus", "Hause"]
    assert inflection.cells("fr", "aller", para("fr", "passe_compose"))["1p"][0] == "sommes allés"
    # The subject can be a woman, or one person addressed as "vous".
    assert inflection.cells("fr", "aller", para("fr", "passe_compose"))["2p"] == [
        "êtes allés",
        "êtes allées",
        "êtes allé",
        "êtes allée",
    ]
    assert inflection.cells("fr", "finir", para("fr", "passe_compose"))["1p"] == ["avons fini"]
    assert inflection.cells("fr", "finir", para("fr", "present"))["3p"] == ["finissent"]
    assert inflection.cells("pl", "kobieta", para("pl", "cases"))["gen.p"] == ["kobiet"]
    assert inflection.cells("pl", "robić", para("pl", "past"))["1s.f"] == ["robiłam"]
    assert inflection.cells("nl", "lopen", para("nl", "past"))["1p"] == ["liepen"]
    assert "voc.s" not in inflection.cells("pl", "kobieta", para("pl", "cases"))


def test_japanese_forms_follow_the_verb_classes() -> None:
    assert inflection.conjugate("かく", "godan", "masu") == "かきます"
    assert inflection.conjugate("かく", "godan", "te") == "かいて"
    assert inflection.conjugate("いく", "iku", "te") == "いって"
    assert inflection.conjugate("たべる", "ichidan", "nai") == "たべない"
    assert inflection.conjugate("くる", "kuru", "nai") == "こない"
    assert inflection.conjugate("べんきょうする", "suru", "ta") == "べんきょうした"
    assert inflection.conjugate("ある", "godan", "nai") == "ない"
    assert inflection.conjugate("いい", "i", "katta") == "よかった"
    cells = inflection.cells("ja", "書く", inflection.paradigm("ja", "te"))
    assert cells["te"] == ["書いて", "かいて"]
    polite = inflection.cells("ja", "食べる", inflection.paradigm("ja", "polite"))
    assert polite["masu"] == ["食べます", "たべます"]
    assert not inflection.cells("ja", "高い", inflection.paradigm("ja", "te"))


def test_prompts_frame_the_gap() -> None:
    para = inflection.paradigm
    assert inflection.prompt("de", para("de", "cases"), "dat.p", "Haus", "n")["before"] == "den"
    assert inflection.prompt("de", para("de", "weak"), "dat.m", "schön", None)["before"] == "dem"
    assert inflection.prompt("pl", para("pl", "cases"), "gen.s", "kot", None)["before"] == "nie ma"
    assert (
        inflection.prompt("fr", para("fr", "subjunctive"), "2s", "être", None)["before"] == "que tu"
    )
    assert (
        inflection.prompt("pl", para("pl", "present"), "1s", "zrobić", None)["label"]
        == "future (perfective verb)"
    )


def test_every_paradigm_has_a_lesson_whose_words_have_tables() -> None:
    for code, paradigms in inflection.PARADIGMS.items():
        for para in paradigms:
            tip, words = inflection.FORM_LESSONS[code][para.key]
            assert tip and words
            assert [w for w in words if not inflection.has(code, w, para)] == [], (code, para.key)


def test_a_new_paradigm_is_taught_before_it_is_asked(store) -> None:
    first = inflection.make_set(store, "pl", "present", rng=random.Random(1))
    taught = {w["word"]: {r["cell"] for r in w["rows"]} for w in first["lesson"]["words"]}
    assert list(taught) == ["być", "czytać", "mówić"]
    assert all(item["cell"] in taught[item["word"]] for item in first["items"])

    def answer(found: dict, right: bool) -> None:
        inflection.check(
            store,
            "pl",
            "present",
            [
                {"word": i["word"], "cell": i["cell"], "given": i["answers"][0] if right else "x"}
                for i in found["items"]
            ],
        )

    # A good score moves on to the next words, and after those the lessons stop.
    answer(first, True)
    second = inflection.make_set(store, "pl", "present")
    assert [w["word"] for w in second["lesson"]["words"]] == ["mieć", "pisać", "robić"]
    answer(second, False)
    again = inflection.make_set(store, "pl", "present")
    assert again["lesson"]["words"][0]["word"] == "być"
    answer(again, True)
    assert inflection.make_set(store, "pl", "present")["lesson"] is None


def test_a_set_prefers_the_learners_own_words(store, monkeypatch) -> None:
    monkeypatch.setattr(inflection, "lesson_words", lambda *_: [])  # already learned
    store.ensure_seeded("de")
    now = datetime.now(UTC)
    store.set_status(lexeme_id("de", "schlafen"), "de", "known", now)
    found = inflection.make_set(store, "de", "present", rng=random.Random(1))
    words = [item["word"] for item in found["items"]]
    assert "schlafen" in words and len(found["items"]) == inflection.SET_SIZE
    assert all(item["label"] == "present" for item in found["items"])
    one = inflection.make_set(store, "de", "present", word="sein")
    assert {item["word"] for item in one["items"]} == {"sein"} and len(one["items"]) == 6
    with pytest.raises(ValueError):
        inflection.make_set(store, "de", "nothing")


def test_check_logs_mistakes_and_keeps_the_best_score(store) -> None:
    store.ensure_seeded("de")
    answers = [
        {"word": "sein", "cell": "1s", "given": "bin"},
        {"word": "sein", "cell": "2s", "given": "bisst"},
        {"word": "haben", "cell": "3s", "given": " HAT "},
    ]
    result = inflection.check(store, "de", "present", answers)
    assert (result["right"], result["total"]) == (2, 3) and result["new_best"]
    assert [m["right"] for m in store.mistakes("de")] == ["bist"]
    assert store.mistakes("de")[0]["type"] == "verb_form"
    worse = inflection.check(store, "de", "present", answers[1:2])
    assert worse["best"] == pytest.approx(2 / 3) and not worse["new_best"]
    progress = analytics.progress(store, "de")
    point = next(p for p in progress["grammar"]["points"] if p["point"] == "Present tense")
    assert point["score"] == pytest.approx(2 / 3) and point["seen_in"] == ["forms"]
    overview = {p["key"]: p for p in inflection.overview(store, "de")["paradigms"]}
    assert overview["present"]["sets"] == 2 and overview["present"]["suggested"]


def test_accents_count_but_are_named(store) -> None:
    store.ensure_seeded("fr")
    result = inflection.check(
        store, "fr", "passe_compose", [{"word": "aller", "cell": "3s", "given": "est alle"}]
    )
    assert result["results"][0]["close"] and not result["results"][0]["correct"]
    assert "accents" in store.mistakes("fr")[0]["why"]


def test_whole_table_for_a_word() -> None:
    tables = inflection.table("pl", "kobieta")
    assert tables[0]["paradigm"] == "cases"
    assert [r["cell"] for r in tables[0]["rows"]][:2] == ["nom.s", "nom.p"]


def test_plans_schedule_forms_and_tick_them_off(store) -> None:
    from deepglottt.language_learning import instructor

    store.ensure_seeded("de")
    store.update_profile("de", {"level": "A1"})
    plan = instructor.rules_plan(store, "de", {"weeks": 2}, 12, [])
    forms = [d for d in plan["days"] if d["kind"] == "forms"]
    keys = {p.key for p in inflection.PARADIGMS["de"]}
    assert forms and all(d["target"] in keys for d in forms)
    assert instructor.clean_days(
        {"days": [{"kind": "forms", "target": "nonsense", "title": "x"}]}, 1, [], "de"
    ) == [{"kind": "forms", "title": "x", "detail": "", "target": "present"}]
    assert (
        instructor.session_link("de", "forms", "cases", "s1")
        == "/languages/de?tab=forms&paradigm=cases"
    )

    instructor.ensure_schema(store)
    today = datetime.now(UTC).date().isoformat()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plan_sessions(id, lang, day, position, week, kind, title, detail, minutes, target) "
            "VALUES ('f1','de',?,1,1,'forms','Forms','',20,'present')",
            (today,),
        )
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='f1'").fetchone()[0] is None
    inflection.check(store, "de", "present", [{"word": "sein", "cell": "1s", "given": "bin"}])
    instructor.refresh_done(store, "de", "UTC")
    with store.connect() as conn:
        assert conn.execute("SELECT done_at FROM plan_sessions WHERE id='f1'").fetchone()[0]


def test_a_set_goes_on_when_a_word_has_no_forms_left(store, monkeypatch) -> None:
    store.ensure_seeded("de")
    monkeypatch.setattr(inflection, "lesson_words", lambda *_: [])
    monkeypatch.setattr(
        inflection,
        "cells",
        lambda code, word, para: (
            {"1s": [word]} if word in ("sein", "haben") else {f"c{i}": [word] for i in range(20)}
        ),
    )
    found = inflection.make_set(store, "de", "present", rng=random.Random(3))
    assert len(found["items"]) == inflection.SET_SIZE
