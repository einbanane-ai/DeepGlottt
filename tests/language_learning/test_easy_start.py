from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import easy_start, service
from deepglottt.language_learning.store import LanguageStore


def row(rank: int, word: str, gloss: str, links: list[dict] | None = None) -> dict:
    return {
        "rank": rank,
        "word": word,
        "pos": "noun",
        "glosses": [{"text": gloss, "pos": "noun"}],
        "links": links or [],
    }


def cognate(term: str) -> dict:
    return {"kind": "cognate", "lang": "en", "term": term, "same": True}


NL = [
    row(1, "de", "the"),
    row(2, "met", "with, along with", [cognate("meat")]),  # cognate, different meaning
    row(3, "en", "and"),
    row(4, "het", "it"),
    row(5, "zijn", "to be"),
    row(6, "naar", "to, towards", [cognate("narrow"),
                                    {"kind": "false_friend", "lang": "en", "term": "near"}]),
    row(7, "hebben", "to have"),
    row(400, "hand", "hand (of a human)", [cognate("hand")]),
    row(900, "water", "water", [cognate("water")]),
    {**row(1400, "straat", "street", [cognate("straight")]),  # only a later sense
     "glosses": [{"text": "street", "pos": "noun"}, {"text": "straight", "pos": "adj"}]},
    row(2500, "museum", "museum", [cognate("museum")]),  # past the pool
]  # fmt: skip


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    with gzip.open(seeds / "nl.jsonl.gz", "wt", encoding="utf-8") as handle:
        for r in NL:
            handle.write(json.dumps(r) + "\n")
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def test_english_lookalike_needs_spelling_and_meaning() -> None:
    by_word = {r["word"]: {**r, "lang": "nl"} for r in NL}
    assert easy_start.english_lookalike(by_word["water"]) == "water"
    assert easy_start.english_lookalike(by_word["hand"]) == "hand"
    assert easy_start.english_lookalike(by_word["met"]) is None  # means "with"
    assert easy_start.english_lookalike(by_word["naar"]) is None  # English false friend
    assert easy_start.english_lookalike(by_word["straat"]) is None  # first meaning is "street"
    assert easy_start.english_lookalike({**by_word["water"], "lang": "fr", "word": "dan"}) is None


def test_active_only_for_english_speaking_beginners() -> None:
    assert easy_start.active({"level": "A0"}, ["en"], 0)
    assert easy_start.active({"level": "A1"}, ["en", "de"], 299)
    assert not easy_start.active({"level": "A2"}, ["en"], 0)
    assert not easy_start.active({"level": "A0"}, ["de"], 0)
    assert not easy_start.active({"level": "A0"}, ["en"], easy_start.MAX_STARTED)


def test_mix_keeps_queued_first_and_takes_turns() -> None:
    fresh = [{"id": "q", "queued": True}, {"id": "a"}, {"id": "b"}, {"id": "c"}]
    easy = [{"id": "x"}, {"id": "b"}, {"id": "y"}]
    assert [w["id"] for w in easy_start.mix(fresh, easy, 6)] == ["q", "a", "x", "b", "c", "y"]
    assert [w["id"] for w in easy_start.mix(fresh, [], 3)] == ["q", "a", "b"]


def test_beginner_queue_pulls_english_lookalikes_forward(store: LanguageStore) -> None:
    store.update_profile("nl", {"level": "A0", "daily_new": 6, "active": True})
    cards = service.queue(store, "nl")["cards"]
    assert [c["word"] for c in cards] == ["de", "hand", "met", "water", "en", "het"]
    assert [c["word"] for c in cards if c.get("looks_english")] == ["hand", "water"]
    assert all("queued" not in c for c in cards)
    assert service.language_summary(store, "nl", service.now_utc(), service.zone(None))[
        "easy_start"
    ]


def test_queued_words_still_come_first(store: LanguageStore) -> None:
    store.update_profile("nl", {"level": "A0", "daily_new": 3, "active": True})
    store.ensure_seeded("nl")
    museum = store.find_word("nl", "museum")
    store.queue([museum])
    assert [c["word"] for c in service.queue(store, "nl")["cards"]] == ["museum", "de", "hand"]


def test_plain_frequency_order_past_a1(store: LanguageStore) -> None:
    store.update_profile("nl", {"level": "B1", "daily_new": 4, "active": True})
    assert [c["word"] for c in service.queue(store, "nl")["cards"]] == ["de", "met", "en", "het"]


def test_shipped_decks_have_lookalikes_for_beginners() -> None:
    from deepglottt.language_learning.store import SEED_DIR

    found = {}
    for code in ("de", "fr", "nl", "pl"):
        with gzip.open(SEED_DIR / f"{code}.jsonl.gz", "rt", encoding="utf-8") as handle:
            rows = [{**json.loads(line), "lang": code} for line in handle]
        found[code] = {
            r["word"]
            for r in rows
            if r["rank"] <= easy_start.POOL_RANK and easy_start.english_lookalike(r)
        }
    assert {"water", "hand", "museum"} <= found["nl"]
    assert {"Hand", "Problem", "Winter"} <= found["de"]
    assert {"question", "moment"} <= found["fr"]
    assert {"problem", "hotel"} <= found["pl"]
    assert "met" not in found["nl"] and "sondern" not in found["de"]
