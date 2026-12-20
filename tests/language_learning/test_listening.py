from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import graded_reading, listening
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed

SENTENCES = {
    "items": [
        {"text": "Ich trinke gern Kaffee.", "translation": "I like drinking coffee."},
        {"text": "Wo ist der Bahnhof?", "translation": "Where is the station?"},
        {"text": "Wir gehen heute ins Kino.", "translation": "We are going to the cinema today."},
        {"text": "Das Wetter ist schön.", "translation": "The weather is nice."},
        {"text": "Er hat 3 Hunde.", "translation": "He has 3 dogs."},  # digits: dropped
        {"text": "Wo ist der Bahnhof?", "translation": "duplicate"},  # duplicate: dropped
    ]
}


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def fake_models(monkeypatch, claude: str | None, local: str | Exception = "{}"):
    async def fake_claude(system, prompt, model="haiku"):
        return claude

    async def fake_local(**kwargs):
        if isinstance(local, Exception):
            raise local
        return local

    monkeypatch.setattr(listening, "claude_complete", fake_claude)
    monkeypatch.setattr("deepglottt.services.llm.complete", fake_local)


def test_clean_items_drops_digits_duplicates_and_junk() -> None:
    items = listening.clean_items(SENTENCES, "de")
    assert [i["text"] for i in items] == [
        "Ich trinke gern Kaffee.",
        "Wo ist der Bahnhof?",
        "Wir gehen heute ins Kino.",
        "Das Wetter ist schön.",
    ]
    assert listening.clean_items({"items": "nope"}, "de") == []
    assert listening.clean_items(None, "de") == []


def test_prompt_uses_level_and_focus(store: LanguageStore) -> None:
    store.update_profile("ja", {"level": "A1"})
    system, prompt, level = listening.listening_prompt(store, "ja", "past tense")
    assert level == "A1" and "4 to 7" in prompt and "Focus: past tense" in prompt
    assert '"reading"' in prompt


def test_make_set_with_claude_then_check(store: LanguageStore, monkeypatch) -> None:
    fake_models(monkeypatch, json.dumps(SENTENCES))
    made = asyncio.run(listening.make_set(store, "de"))
    assert made["source"] == "claude" and len(made["items"]) == 4
    assert made["results"] == [None, None, None, None]

    perfect = listening.check(store, made["id"], 0, "ich trinke gern kaffee")
    assert perfect["passed"] and perfect["score"] == 1.0
    assert perfect["translation"] == "I like drinking coffee."

    partial = listening.check(store, made["id"], 1, "Wo ist Bahnhof")
    assert not partial["passed"]
    assert [w["mark"] for w in partial["words"]] == ["ok", "ok", "missed", "ok"]
    # A worse retry keeps the best score.
    listening.check(store, made["id"], 0, "")
    assert listening.get_set(store, made["id"])["results"][:2] == [1.0, 0.75]
    assert listening.get_set(store, made["id"])["best"] is None  # not every sentence tried yet

    listening.check(store, made["id"], 2, "Wir gehen heute ins Kino")
    done = listening.check(store, made["id"], 3, "Das Wetter ist schon")  # missing umlaut: close
    assert done["words"][-1]["mark"] == "close"
    assert done["set_best"] == pytest.approx((1 + 0.75 + 1 + 0.875) / 4, abs=0.001)
    recent = listening.recent_sets(store, "de")
    assert recent[0]["done"] == 4 and recent[0]["count"] == 4

    stats = listening.stats(store, "de", "2000-01-01")
    assert stats["sentences"] == 4 and stats["caught"] == 2

    with pytest.raises(ValueError):
        listening.check(store, made["id"], 9, "x")
    assert listening.check(store, "missing", 0, "x") is None


def test_falls_back_to_local_then_to_readings(store: LanguageStore, monkeypatch) -> None:
    fake_models(monkeypatch, None, json.dumps(SENTENCES))
    assert asyncio.run(listening.make_set(store, "de"))["source"] == "local"

    graded_reading.ensure_schema(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO readings(id, lang, topic, level, data, source, created_at) VALUES "
            "('r','de','daily','A1',?, 'claude', '2026-01-01')",
            (
                json.dumps(
                    {
                        "text": "Ich wohne in Berlin. Mein Haus ist klein. Ja. Ich habe eine Katze und einen Hund."
                    }
                ),
            ),
        )
    fake_models(monkeypatch, None, RuntimeError("no model"))
    made = asyncio.run(listening.make_set(store, "de"))
    assert made["source"] == "readings"
    assert [i["text"] for i in made["items"]] == [
        "Ich wohne in Berlin.",
        "Mein Haus ist klein.",
        "Ich habe eine Katze und einen Hund.",
    ]

    with store.connect() as conn:
        conn.execute("DELETE FROM readings")
    with pytest.raises(ValueError):
        asyncio.run(listening.make_set(store, "de"))


def test_japanese_answer_in_kana_counts(store: LanguageStore, monkeypatch) -> None:
    data = {
        "items": [
            {
                "text": "私は学生です。",
                "translation": "I am a student.",
                "reading": "わたしはがくせいです。",
            },
            {
                "text": "水を飲みます。",
                "translation": "I drink water.",
                "reading": "みずをのみます。",
            },
            {
                "text": "駅はどこですか。",
                "translation": "Where is the station?",
                "reading": "えきはどこですか。",
            },
            {
                "text": "今日は暑いです。",
                "translation": "It is hot today.",
                "reading": "きょうはあついです。",
            },
        ]
    }
    fake_models(monkeypatch, json.dumps(data))
    made = asyncio.run(listening.make_set(store, "ja"))
    assert made["items"][0]["reading"] == "わたしはがくせいです。"
    result = listening.check(store, made["id"], 0, "わたしはがくせいです")
    assert result["passed"]


def test_routes(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    fake_models(monkeypatch, json.dumps(SENTENCES))
    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    made = client.post("/api/languages/de/listening", json={"focus": "questions"}).json()
    assert made["focus"] == "questions"
    assert client.get(f"/api/languages/de/listening/{made['id']}").status_code == 200
    assert client.get(f"/api/languages/fr/listening/{made['id']}").status_code == 404
    checked = client.post(
        f"/api/languages/de/listening/{made['id']}/check",
        json={"index": 1, "answer": "Wo ist der Bahnhof"},
    ).json()
    assert checked["passed"]
    assert (
        client.post(
            f"/api/languages/de/listening/{made['id']}/check", json={"index": 7, "answer": "x"}
        ).status_code
        == 400
    )
    assert client.get("/api/languages/de/listening").json()["sets"][0]["id"] == made["id"]
