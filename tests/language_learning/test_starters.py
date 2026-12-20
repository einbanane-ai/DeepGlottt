from __future__ import annotations

from pathlib import Path

import pytest

from deepglottt.language_learning.starters import MAX_TRACES, starter_traces
from deepglottt.language_learning.store import LanguageStore
from tests.language_learning.test_language_learning import write_seed


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    for code in ("de", "fr", "pl", "ja"):
        write_seed(seeds, code, [f"{code}{i}" for i in range(30)])
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def activate(store: LanguageStore, code: str, **changes) -> None:
    store.update_profile(code, {"active": True, **changes})


def test_no_active_language_gives_no_traces(store: LanguageStore) -> None:
    for profile in store.profiles():
        store.update_profile(profile["lang"], {"active": False})
    assert starter_traces(store) == []


def test_mistakes_and_slipping_words_become_traces(store: LanguageStore) -> None:
    for profile in store.profiles():
        store.update_profile(profile["lang"], {"active": profile["lang"] == "de"})
    activate(store, "de", level="A2")
    store.log_practice(
        "de",
        None,
        "sentence",
        "Ich fahre mit die Mutter.",
        {
            "correct": False,
            "issues": [
                {
                    "type": "case",
                    "wrong": "mit die Mutter",
                    "right": "mit der Mutter",
                    "why": "dative",
                }
            ],
        },
    )
    store.ensure_seeded("de")
    with store.connect() as conn:
        lexeme = conn.execute("SELECT id FROM lexemes WHERE lang='de' LIMIT 1").fetchone()["id"]
    with store.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO cards(lexeme_id, lang, status, lapses, last_review, "
            "introduced_at) VALUES (?, 'de', 'learning', 4, ?, ?)",
            (lexeme, "2026-11-20T00:00:00+00:00", "2026-11-01T00:00:00+00:00"),
        )
        word = conn.execute("SELECT word FROM lexemes WHERE id=?", (lexeme,)).fetchone()["word"]

    traces = starter_traces(store)

    assert "German mistake (case): mit die Mutter → mit der Mutter" in traces
    assert f"German word I keep forgetting: {word}" in traces


@pytest.mark.parametrize(
    ("level", "mode", "expected"),
    [
        ("A1", "new", "Learning Polish at level A1"),
        ("B1", "reactivation", "Reactivating rusty Polish at level B1"),
        ("A0", "reactivation", "Learning Polish from scratch"),
    ],
)
def test_a_language_with_nothing_yet_still_says_what_is_learned(
    store: LanguageStore, level: str, mode: str, expected: str
) -> None:
    for profile in store.profiles():
        store.update_profile(profile["lang"], {"active": profile["lang"] == "pl"})
    activate(store, "pl", level=level, mode=mode)
    assert starter_traces(store) == [expected]


def test_traces_take_turns_between_languages_and_are_capped(store: LanguageStore) -> None:
    for code in ("de", "fr"):
        activate(store, code)
        for i in range(6):
            store.log_practice(
                code,
                None,
                "sentence",
                "x",
                {
                    "issues": [
                        {
                            "type": "spelling",
                            "wrong": f"{code}w{i}",
                            "right": f"{code}r{i}",
                            "why": "",
                        }
                    ]
                },
            )
    traces = starter_traces(store)
    assert len(traces) <= MAX_TRACES
    assert traces[0].startswith("German") and traces[1].startswith("French")
