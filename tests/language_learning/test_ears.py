from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.language_learning import ears, speech
from deepglottt.language_learning.store import LanguageStore


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    return LanguageStore(tmp_path / "languages.db")  # the real starter decks


def test_every_language_has_sound_pairs() -> None:
    for code in ("de", "fr", "pl", "nl", "ja"):
        data = ears.pair_data(code)
        assert len(data) >= 2, code
        for contrast in data.values():
            assert len(contrast["pairs"]) >= 4
            for pair in contrast["pairs"]:
                assert pair[0] != pair[3] and pair[2] != pair[5]
    pl = {(p[0], p[3]) for p in ears.pair_data("pl")["y-i"]["pairs"]}
    assert ("być", "bić") in pl
    ja = next(p for p in ears.pair_data("ja")["tsu"]["pairs"] if p[0] == "事件")
    assert ja[7:] == ["じけん", "じっけん"]  # spoken from the reading


def test_pair_sets_and_scores_bring_the_weakest_back(store) -> None:
    first = ears.contrasts(store, "fr")
    assert all(c["accuracy"] is None for c in first)
    chosen = ears.pair_set(store, "fr", "u-ou")
    assert chosen["contrast"] == "u-ou" and len(chosen["items"]) == ears.PAIR_SET
    item = chosen["items"][0]
    assert len(item["options"]) == 2 and item["answer"] in (0, 1)
    words = [
        (i["options"][i["answer"]]["word"], i["options"][1 - i["answer"]]["word"])
        for i in chosen["items"]
    ]
    answers = [
        {"heard": heard, "picked": other if n < 6 else heard}
        for n, (heard, other) in enumerate(words)
    ]
    result = ears.record_pairs(store, "fr", "u-ou", answers)
    assert result == {"right": 6, "total": 12, "accuracy": 0.5}
    listing = ears.contrasts(store, "fr")
    assert listing[-1]["id"] == "u-ou" and listing[-1]["seen"] == 12
    for other in listing[:-1]:  # the untried ones first
        assert other["accuracy"] is None
    with pytest.raises(ValueError):
        ears.record_pairs(store, "fr", "nope", answers)


def test_shadowing_takes_examples_of_started_words(store) -> None:
    store.ensure_seeded("de")
    with store.connect() as conn:
        ids = [
            r["id"]
            for r in conn.execute("SELECT id FROM lexemes WHERE lang='de' ORDER BY rank LIMIT 60")
        ]
    now = datetime.now(UTC)
    for word_id in ids:
        store.set_status(word_id, "de", "learning", now)
    from deepglottt.language_learning import own_material

    own_material.add_words(
        store,
        "de",
        [{"word": "Schublade", "sentence": "Die Schublade klemmt schon wieder."}],
        "Mein Buch",
    )
    result = ears.shadowing(store, "de")
    assert 1 <= len(result["items"]) <= ears.SHADOW_SIZE
    assert any(i["source"] == "Mein Buch" for i in result["items"])
    first = result["items"][0]["text"]
    ears.record_shadowing(store, "de", first, 0.9)
    assert first not in {i["text"] for i in ears.shadowing(store, "de")["items"]}
    with store.connect() as conn:
        row = conn.execute("SELECT result, correct FROM practice WHERE kind='shadowing'").fetchone()
    assert json.loads(row["result"])["score"] == 0.9 and row["correct"] == 1


def test_spoken_commands_are_matched() -> None:
    words = {
        "again": ["again"],
        "hard": ["hard"],
        "good": ["good", "okay"],
        "easy": ["easy"],
        "repeat": ["repeat"],
        "stop": ["stop"],
    }
    assert speech.match_command("Good.", words, "en") == "good"
    assert speech.match_command("Okay, good", words, "en") == "good"
    assert speech.match_command("again please", words, "en") == "again"
    assert speech.match_command("Agan", words, "en") == "again"  # a near spelling
    assert speech.match_command("Hat", words, "en") is None
    assert speech.match_command("I don't know", words, "en") is None
    assert speech.match_command("Repeats", words, "en") == "repeat"
    de = {"again": ["nochmal"], "good": ["gut"], "stop": ["stopp"]}
    assert speech.match_command("Nochmal!", de, "de") == "again"
    assert speech.match_command("Gut.", de, "de") == "good"
    ja = {"again": ["もう一回"], "good": ["いい"]}
    assert speech.match_command("もう一回", ja, "ja") == "again"


def test_routes(store, monkeypatch) -> None:
    from deepglottt.api.routers import languages

    monkeypatch.setattr(languages, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    listing = client.get("/api/languages/pl/pairs").json()["contrasts"]
    assert {c["id"] for c in listing} >= {"sz-si-s", "y-i"}
    chosen = client.get("/api/languages/pl/pairs/set", params={"contrast": "y-i"}).json()
    assert chosen["contrast"] == "y-i"
    item = chosen["items"][0]
    heard = item["options"][item["answer"]]["word"]
    saved = client.post(
        "/api/languages/pl/pairs",
        json={"contrast": "y-i", "answers": [{"heard": heard, "picked": heard}]},
    )
    assert saved.json()["right"] == 1
    assert client.get("/api/languages/de/shadowing").status_code == 200
    assert (
        client.post("/api/languages/de/shadowing", json={"text": "Hallo.", "score": 1}).status_code
        == 200
    )

    monkeypatch.setattr(speech, "available", lambda: True)
    monkeypatch.setattr(speech, "_samples", lambda audio: ([0.0], 1.0))
    monkeypatch.setattr(
        speech._worker, "submit", lambda fn, *a: type("F", (), {"result": lambda self: ["Good."]})()
    )
    said = client.post(
        "/api/languages/speech/command",
        files={"audio": ("a.webm", b"x", "audio/webm")},
        data={"language": "en-US", "words": json.dumps({"good": ["good"], "again": ["again"]})},
    )
    assert said.json() == {"text": "Good.", "command": "good"}
    bad = client.post(
        "/api/languages/speech/command",
        files={"audio": ("a.webm", b"x", "audio/webm")},
        data={"language": "xx", "words": "{}"},
    )
    assert bad.status_code == 400
