from __future__ import annotations

from datetime import timedelta
import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import service, srs
from deepglottt.language_learning.store import LanguageStore, now_utc

WORDS = {
    "de": ["Haus", "Wasser", "Hund"],
    "fr": ["maison", "eau", "chien"],
    "nl": ["huis", "water", "hond"],
}
CONCEPTS = [
    {"rank": 1, "concept": "house", "words": {"de": "de:Haus", "fr": "fr:maison", "nl": "nl:huis"}},
    {"rank": 2, "concept": "water", "words": {"de": "de:Wasser", "fr": "fr:eau", "nl": "nl:water"}},
    {"rank": 3, "concept": "dog", "words": {"de": "de:Hund", "fr": "fr:chien", "nl": "nl:hond"}},
]


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code, words in WORDS.items():
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            for rank, word in enumerate(words, 1):
                row = {"rank": rank, "word": word, "pos": "noun",
                       "glosses": [{"text": word, "pos": "noun"}]}  # fmt: skip
                handle.write(json.dumps(row) + "\n")
    with gzip.open(seeds / "concepts.json.gz", "wt", encoding="utf-8") as handle:
        json.dump(CONCEPTS, handle)
    s = LanguageStore(tmp_path / "languages.db", seed_dir=seeds)
    for code in ("de", "fr", "pl", "ja", "nl"):
        s.update_profile(code, {"active": code in WORDS})
    return s


def start(store: LanguageStore, code: str, word: str, due_in_days: float) -> None:
    store.ensure_seeded(code)
    lexeme_id = store.find_word(code, word)
    now = now_utc()
    state = srs.review(None, 3, now - timedelta(days=1))
    state.due = now + timedelta(days=due_in_days)
    store.save_card(lexeme_id, code, state, lapsed=False, now=now - timedelta(days=1))


def test_only_concepts_started_in_two_languages(store: LanguageStore) -> None:
    start(store, "de", "Haus", 3)
    start(store, "fr", "maison", 3)
    start(store, "de", "Wasser", 3)  # one language only
    data = service.concept_review(store)
    assert [c["concept"] for c in data["concepts"]] == ["house"]
    assert data["available"] == 1
    assert [card["lang"] for card in data["concepts"][0]["cards"]] == ["de", "fr"]
    card = data["concepts"][0]["cards"][0]
    assert (
        card["word"] == "Haus"
        and not card["is_new"]
        and set(card["previews"]) == {"1", "2", "3", "4"}
    )


def test_due_concepts_come_first_then_most_languages(store: LanguageStore) -> None:
    for code, word in (("de", "Haus"), ("fr", "maison"), ("nl", "huis")):
        start(store, code, word, 5)
    for code, word in (("de", "Hund"), ("nl", "hond")):
        start(store, code, word, -0.1)  # due now
    for code, word in (("de", "Wasser"), ("fr", "eau")):
        start(store, code, word, 2)
    order = [c["concept"] for c in service.concept_review(store)["concepts"]]
    assert order == ["dog", "house", "water"]
    assert [c["concept"] for c in service.concept_review(store, limit=1)["concepts"]] == ["dog"]


def test_inactive_languages_and_new_words_stay_out(store: LanguageStore) -> None:
    start(store, "de", "Haus", 1)
    start(store, "nl", "huis", 1)
    store.update_profile("nl", {"active": False})
    assert service.concept_review(store)["concepts"] == []


def test_answer_rates_the_card_as_usual(store: LanguageStore) -> None:
    start(store, "de", "Haus", -0.1)
    start(store, "fr", "maison", -0.1)
    card = service.concept_review(store)["concepts"][0]["cards"][1]
    result = service.review(store, card["lang"], card["id"], 3)
    assert result["word"]["card"]["reps"] == 2
