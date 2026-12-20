from __future__ import annotations

import gzip
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import tutor
from deepglottt.language_learning.store import LanguageStore

HAUS = {
    "rank": 1,
    "word": "Haus",
    "pos": "noun",
    "gender": "n",
    "parts_of_speech": ["noun"],
    "glosses": [{"text": "house", "tags": [], "pos": "noun"}],
    "forms": [{"form": "Häuser", "tags": ["plural"]}],
    "examples": [{"text": "Das Haus ist groß.", "en": "The house is big."}],
    "links": [{"kind": "cognate", "lang": "en", "term": "house", "same": True}],
}


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            row = HAUS if code == "de" else {**HAUS, "word": f"{code}word"}
            handle.write(json.dumps(row) + "\n")
    store = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
    store.ensure_seeded("de")
    return store


def test_parse_json_object_tolerates_fences_and_chatter() -> None:
    assert tutor.parse_json_object('Sure!\n```json\n{"a": {"b": "}"}}\n```') == {"a": {"b": "}"}}
    assert tutor.parse_json_object('{"x": 1} trailing') == {"x": 1}
    assert tutor.parse_json_object("no json here") is None
    assert tutor.parse_json_object('{"broken": ') is None


def test_clean_feedback_normalises_types_and_interference() -> None:
    data = {
        "correct": True,
        "corrected": "Das Haus ist groß.",
        "issues": [
            {
                "type": "Gender",
                "wrong": "der Haus",
                "right": "das Haus",
                "why": "Haus is neuter.",
                "interference": "French",
            },
            {"type": "made-up", "wrong": "x", "right": "y", "why": "z", "interference": "none"},
            "garbage",
        ],
        "note": "Nice.",
    }
    feedback = tutor.clean_feedback(data, "Der Haus ist groß.")
    assert feedback["correct"] is False  # issues override a careless "correct": true
    assert [i["type"] for i in feedback["issues"]] == ["gender", "other"]
    assert feedback["issues"][0]["interference"] == "French"
    assert feedback["issues"][1]["interference"] is None


def test_explain_prompt_is_lean_and_grounded(store: LanguageStore) -> None:
    word = store.lexeme("de:Haus")
    system, prompt = tutor.explain_prompt(store, word)
    assert "ground truth" in system
    assert "Gender: n" in prompt and "Häuser" in prompt and "Perfekt" in prompt
    assert "English (fluent)" in prompt and "German B1 (refreshing)" in prompt
    assert len(system) + len(prompt) < 2500  # a few hundred tokens, not thousands


@pytest.mark.asyncio
async def test_explain_stream_caches_the_result(store: LanguageStore, monkeypatch) -> None:
    async def fake_stream(**_kwargs):
        for chunk in ["- **das** Haus", " (neuter)"]:
            yield chunk

    monkeypatch.setattr("deepglottt.services.llm.stream", fake_stream)
    word = store.lexeme("de:Haus")
    chunks = [chunk async for chunk in tutor.explain_stream(store, word)]
    assert "".join(chunks) == "- **das** Haus (neuter)"
    assert store.note("de:Haus", "explain") == {
        "text": "- **das** Haus (neuter)",
        "source": "local",
    }


@pytest.mark.asyncio
async def test_check_sentence_logs_mistakes_and_retries_bad_json(
    store: LanguageStore, monkeypatch
) -> None:
    replies = iter(
        [
            "I think the sentence is fine",  # unreadable -> retry
            json.dumps(
                {
                    "correct": False,
                    "corrected": "Das Haus ist groß.",
                    "issues": [
                        {
                            "type": "gender",
                            "wrong": "Der",
                            "right": "Das",
                            "why": "Haus is neuter.",
                            "interference": "French",
                        }
                    ],
                    "note": "Watch the gender.",
                }
            ),
        ]
    )

    async def fake_complete(**_kwargs):
        return next(replies)

    monkeypatch.setattr("deepglottt.services.llm.complete", fake_complete)
    word = store.lexeme("de:Haus")
    feedback = await tutor.check_sentence(store, word, "Der Haus ist groß.")
    assert feedback["issues"][0]["right"] == "Das"
    counts = store.mistake_counts("de")
    assert counts["by_type"] == {"gender": 1}
    assert counts["by_interference"] == {"French": 1}
    assert counts["practice_total"] == 1 and counts["practice_correct"] == 0
    assert store.recent_practice("de", "de:Haus")[0]["sentence"] == "Der Haus ist groß."
    assert store.mistakes("de")[0]["word"] == "Haus"


def test_tutor_routes(store: LanguageStore, monkeypatch) -> None:
    from deepglottt.api.routers import languages as router_module

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)

    async def fake_stream(**_kwargs):
        yield "- neuter noun"

    async def fake_complete(**_kwargs):
        return (
            '{"correct": true, "corrected": "Das Haus ist groß.", "issues": [], "note": "Perfect."}'
        )

    monkeypatch.setattr("deepglottt.services.llm.stream", fake_stream)
    monkeypatch.setattr("deepglottt.services.llm.complete", fake_complete)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)

    first = client.post("/api/languages/de/explain", json={"lexeme_id": "de:Haus"})
    assert first.text == "- neuter noun" and "x-deepglottt-cached" not in first.headers
    second = client.post("/api/languages/de/explain", json={"lexeme_id": "de:Haus"})
    assert second.headers["x-deepglottt-cached"] == "1"
    assert (
        client.post("/api/languages/de/explain", json={"lexeme_id": "de:Nope"}).status_code == 404
    )

    feedback = client.post(
        "/api/languages/de/practice/sentence",
        json={"lexeme_id": "de:Haus", "sentence": "Das Haus ist groß."},
    ).json()
    assert feedback["correct"] is True
    assert client.get("/api/languages/de/practice", params={"lexeme_id": "de:Haus"}).json()["items"]
    assert client.get("/api/languages/mistakes").json()["counts"]["practice_total"] == 1


@pytest.mark.asyncio
async def test_claude_answers_first_and_local_models_are_the_fallback(
    store: LanguageStore, monkeypatch
) -> None:
    word = store.lexeme("de:Haus")
    calls = {"local": 0}

    async def claude_up(system, prompt, model="haiku"):
        if "JSON" in prompt:
            return '{"correct": true, "corrected": "Das Haus.", "issues": [], "note": "Good."}'
        return "- **das** Haus (from Claude)"

    async def local_stream(**_kwargs):
        calls["local"] += 1
        yield "- local answer"

    async def local_complete(**_kwargs):
        calls["local"] += 1
        return '{"correct": true, "corrected": "x", "issues": [], "note": ""}'

    monkeypatch.setattr(tutor, "claude_complete", claude_up)
    monkeypatch.setattr(tutor, "_bridge_complete", claude_up)  # explain asks the bridge itself
    monkeypatch.setattr("deepglottt.services.llm.stream", local_stream)
    monkeypatch.setattr("deepglottt.services.llm.complete", local_complete)
    text = "".join([c async for c in tutor.explain_stream(store, word)])
    assert text == "- **das** Haus (from Claude)"
    assert store.note("de:Haus", "explain")["source"] == "claude"
    assert (await tutor.check_sentence(store, word, "Das Haus."))["note"] == "Good."
    assert calls["local"] == 0

    async def claude_down(*_args, **_kwargs):
        return None

    monkeypatch.setattr(tutor, "claude_complete", claude_down)
    monkeypatch.setattr(tutor, "_bridge_complete", claude_down)
    text = "".join([c async for c in tutor.explain_stream(store, word)])
    assert text == "- local answer"
    assert store.note("de:Haus", "explain")["source"] == "local"


@pytest.mark.asyncio
async def test_claude_complete_returns_none_without_a_bridge(monkeypatch) -> None:
    monkeypatch.delenv("DEEPGLOTTT_CLAUDE_BRIDGE", raising=False)
    assert await tutor.claude_complete("s", "p") is None
    monkeypatch.setenv("DEEPGLOTTT_CLAUDE_BRIDGE", "http://127.0.0.1:9")  # nothing listens
    assert await tutor.claude_complete("s", "p") is None


def test_conversation_prompt_is_lean_and_uses_practice_words(store: LanguageStore) -> None:
    from deepglottt.language_learning.service import review

    review(store, "de", "de:Haus", 3)  # now a learning card
    history = [{"role": "user" if i % 2 else "tutor", "content": f"turn {i}"} for i in range(30)]
    system, prompt = tutor.conversation_prompt(store, "de", "food", history)
    assert "Haus" in prompt and "food, cooking" in prompt
    assert "turn 29" in prompt and "turn 10" not in prompt  # only the recent turns
    assert "romaji" not in prompt
    assert len(system) + len(prompt) < 4000


@pytest.mark.asyncio
async def test_converse_logs_corrections_of_the_last_message(
    store: LanguageStore, monkeypatch
) -> None:
    async def claude(system, prompt, model="haiku"):
        return json.dumps(
            {
                "reply": "Schön! Was kochst du gern?",
                "translation": "Nice! What do you like to cook?",
                "corrections": [
                    {
                        "type": "word_order",
                        "wrong": "ich habe",
                        "right": "habe ich",
                        "why": "Verb second.",
                        "interference": "English",
                    }
                ],
                "corrected": "Gestern habe ich Pasta gekocht.",
            }
        )

    monkeypatch.setattr(tutor, "claude_complete", claude)
    turn = await tutor.converse(
        store,
        "de",
        "food",
        [
            {"role": "tutor", "content": "Hallo!"},
            {"role": "user", "content": "Gestern ich habe Pasta gekocht."},
        ],
    )
    assert turn["source"] == "claude" and turn["reply"].startswith("Schön")
    assert turn["corrected"] == "Gestern habe ich Pasta gekocht."
    assert store.mistake_counts("de")["by_interference"] == {"English": 1}


@pytest.mark.asyncio
async def test_converse_opens_without_logging_and_falls_back_locally(
    store: LanguageStore, monkeypatch
) -> None:
    async def claude_down(*_args, **_kwargs):
        return None

    async def local(**_kwargs):
        return '{"reply": "Hallo! Wie geht es dir?", "translation": "Hi! How are you?", "corrections": [], "corrected": ""}'

    monkeypatch.setattr(tutor, "claude_complete", claude_down)
    monkeypatch.setattr("deepglottt.services.llm.complete", local)
    turn = await tutor.converse(store, "de", "free", [])
    assert turn["source"] == "local" and turn["corrected"] is None
    assert store.mistake_counts("de")["practice_total"] == 0


def test_interference_keeps_only_the_language_name() -> None:
    issue = {
        "type": "article",
        "wrong": "ein",
        "right": "eine",
        "why": "x",
        "interference": "English (no grammatical gender)",
    }
    assert tutor.clean_feedback({"issues": [issue]}, "s")["issues"][0]["interference"] == "English"


@pytest.mark.asyncio
async def test_converse_without_corrections_logs_no_mistakes(
    store: LanguageStore, monkeypatch
) -> None:
    prompts: list[str] = []

    async def claude(system, prompt, model="haiku"):
        prompts.append(system + prompt)
        # Even if the model sends corrections anyway, none are shown or logged.
        return json.dumps({"reply": "Lecker! Und dann?", "translation": "Tasty! And then?",
                           "corrections": [{"type": "word_order", "wrong": "ich habe", "right": "habe ich"}]})  # fmt: skip

    monkeypatch.setattr(tutor, "claude_complete", claude)
    turn = await tutor.converse(
        store, "de", "food",
        [{"role": "tutor", "content": "Hallo!"}, {"role": "user", "content": "Gestern ich habe Pasta gekocht."}],
        corrections=False,
    )  # fmt: skip
    assert turn["corrections"] == [] and turn["corrected"] is None
    assert "never correct the learner" in prompts[0] and '"corrections"' not in prompts[0]
    counts = store.mistake_counts("de")
    assert counts["by_type"] == {} and counts["practice_total"] == 0  # not counted as wrong either
    with store.connect() as conn:
        assert conn.execute("SELECT kind FROM practice").fetchone()[0] == tutor.FREE_TALK
