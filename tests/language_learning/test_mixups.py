from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import instructor, mixups
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed

EXERCISES = {
    "exercises": [
        {
            "type": "choice",
            "prompt": "Ich ___ nach Hause.",
            "choices": ["gehe", "geht"],
            "answer": "gehe",
        },
        {"type": "choice", "prompt": "Er ___ müde.", "choices": ["ist", "bin"], "answer": "ist"},
        {"type": "fill", "prompt": "Wir ___ Kaffee.", "answer": "trinken"},
        {"type": "fill", "prompt": "Du ___ Deutsch.", "answer": "lernst"},
        {"type": "translate", "prompt": "I go home.", "answer": "Ich gehe nach Hause."},
        {"type": "translate", "prompt": "She is tired.", "answer": "Sie ist müde."},
    ]
}


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def mistake(
    store: LanguageStore, lang: str, source: str | None, wrong: str, right: str, days_ago: int = 0
):
    at = (datetime.now(UTC) - timedelta(days=days_ago)).isoformat()
    with store.connect() as conn:
        practice = conn.execute(
            "INSERT INTO practice(lang, kind, input, result, correct, created_at) VALUES (?, 'sentence', 'x', '{}', 0, ?)",
            (lang, at),
        ).lastrowid
        conn.execute(
            "INSERT INTO mistakes(practice_id, lang, type, wrong, right, why, interference, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (practice, lang, "word_order", wrong, right, "verb second", source, at),
        )


def test_mistakes_grouped_by_source_language(store: LanguageStore) -> None:
    mistake(store, "de", "English", "Heute ich gehe", "Heute gehe ich")
    mistake(store, "de", "English", "Dann wir essen", "Dann essen wir", days_ago=45)
    mistake(store, "de", "Polish", "ich mam", "ich habe")
    mistake(store, "de", None, "der Tisch", "den Tisch")
    groups = mixups.mixups(store, "de")["groups"]
    assert [(g["source"], g["count"], g["recent"]) for g in groups] == [
        ("English", 2, 1),
        ("Polish", 1, 1),
    ]
    assert groups[0]["examples"][0] == {
        "type": "word_order",
        "wrong": "Dann wir essen",
        "right": "Dann essen wir",
        "why": "verb second",
    }


def test_lookalikes_from_deck_links(store: LanguageStore, monkeypatch) -> None:
    monkeypatch.setattr(mixups, "MIN_LETTERS", 3)  # the test deck's words are "pl0", "pl1", ...
    store.ensure_seeded("pl")
    found = mixups.lookalikes(store, "pl")
    # pl0 has an English false friend; its "shared" German link is not a look-alike.
    assert [(f["word"], f["other_lang"], f["kind"]) for f in found] == [
        ("pl0", "en", "false_friend")
    ]
    assert found[0]["started"] is False


def test_other_languages(store: LanguageStore) -> None:
    others = mixups.other_languages(store, "pl")
    assert "pl" not in others and "en" in others and "de" in others


def test_drill_briefs(store: LanguageStore, monkeypatch) -> None:
    monkeypatch.setattr(mixups, "MIN_LETTERS", 3)
    mistake(store, "de", "English", "Heute ich gehe", "Heute gehe ich")
    topic, extra = mixups.drill_brief(store, "de", "english")
    assert topic == "mix-ups with English"
    assert "Heute ich gehe → Heute gehe ich" in extra and "tempting wrong choice" in extra
    with pytest.raises(ValueError):
        mixups.drill_brief(store, "de", "Japanese")

    store.ensure_seeded("pl")
    topic, extra = mixups.drill_brief(store, "pl", "lookalikes")
    assert topic.startswith("look-alike words") and "looks like English pl0" in extra
    with pytest.raises(ValueError):
        mixups.drill_brief(store, "ja", "lookalikes")


def test_mixup_drill_route(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    seen = {}

    async def fake_claude(system, prompt, model="haiku"):
        seen["prompt"] = prompt
        return json.dumps(EXERCISES)

    monkeypatch.setattr(instructor, "claude_complete", fake_claude)
    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    mistake(store, "de", "English", "Heute ich gehe", "Heute gehe ich")
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    listed = client.get("/api/languages/de/mixups").json()
    assert listed["groups"][0]["source"] == "English"
    drill = client.post("/api/languages/de/drills", json={"mixup": "English"}).json()
    assert drill["topic"] == "mix-ups with English"
    assert "interference from English" in seen["prompt"]
    assert client.post("/api/languages/de/drills", json={"mixup": "Klingon"}).status_code == 400


def test_plain_drill_prompt_unchanged(store: LanguageStore) -> None:
    system, prompt = instructor.drill_prompt(store, "de", "dative")
    assert "Grammar point: dative" in prompt and "interference" not in prompt
