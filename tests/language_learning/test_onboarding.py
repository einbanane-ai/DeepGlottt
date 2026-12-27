from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from deepglottt.language_learning import onboarding, service
from deepglottt.language_learning.store import LanguageStore


@pytest.fixture
def store(tmp_path: Path) -> LanguageStore:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for code in ("de", "fr", "pl", "ja"):
        with gzip.open(seeds / f"{code}.jsonl.gz", "wt", encoding="utf-8") as handle:
            for rank in range(1, 3001 + (92 if code == "ja" else 0)):
                pos = "kana" if code == "ja" and rank <= 92 else "noun"
                row = {
                    "rank": rank,
                    "word": f"{code}{rank}",
                    "pos": pos,
                    "glosses": [{"text": f"g{rank}"}],
                }
                handle.write(json.dumps(row) + "\n")
    return LanguageStore(tmp_path / "languages.db", seed_dir=seeds)


def test_setup_answers_shape_the_profiles(store: LanguageStore) -> None:
    state = onboarding.save_setup(
        store, ["en", "es", "xx"], ["de", "fr", "en"], ["pl", "de"], "  Bun "
    )
    assert state["fluent"] == ["en", "es"] and state["onboarded"] is True
    assert state["started"] == ["de", "fr"] and state["want"] == ["pl"]
    assert state["pet_name"] == "Bun"
    profiles = {p["lang"]: p for p in store.profiles()}
    assert profiles["de"]["active"] and profiles["de"]["mode"] == "reactivation"
    assert profiles["pl"]["active"] and profiles["pl"]["mode"] == "foundation"
    assert not profiles["ja"]["active"]
    assert service.overview(store)["learner"]["pet_name"] == "Bun"


def test_setup_asks_about_the_desktop_pet_and_it_can_change_later(store: LanguageStore) -> None:
    # Not asked yet: the Mac app keeps the pet off.
    assert service.overview(store)["learner"]["desktop_pet"] is None
    onboarding.save_setup(store, ["en"], [], ["pl"], "Bun", desktop_pet=True)
    assert service.overview(store)["learner"]["desktop_pet"] is True
    # Redoing setup without answering leaves the choice alone.
    onboarding.save_setup(store, ["en"], [], ["pl"], "Bun")
    assert store.learner()["desktop_pet"] is True
    assert onboarding.update_pet(store, desktop=False) == {"pet_name": "Bun", "desktop_pet": False}
    assert onboarding.update_pet(store, name="  Pip ")["pet_name"] == "Pip"
    assert onboarding.update_pet(store, name="   ") == {"pet_name": "Pip", "desktop_pet": False}


def test_mac_app_does_not_offer_the_desktop_pet(store: LanguageStore, monkeypatch) -> None:
    monkeypatch.delenv("DEEPGLOTTT_DESKTOP", raising=False)
    assert onboarding.setup_state(store)["desktop_pet_offered"] is True
    monkeypatch.setenv("DEEPGLOTTT_DESKTOP", "1")
    assert onboarding.setup_state(store)["desktop_pet_offered"] is False
    assert service.overview(store)["learner"]["desktop_pet_offered"] is False


def test_pet_route(store: LanguageStore, monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from deepglottt.api.routers import languages as router_module

    monkeypatch.setattr(router_module, "get_language_store", lambda: store)
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/languages")
    client = TestClient(app)
    response = client.put("/api/languages/pet", json={"desktop": True})
    assert response.json() == {"pet_name": "Glotti", "desktop_pet": True}
    assert client.get("/api/languages/setup").json()["desktop_pet"] is True


def test_placement_samples_every_band_and_skips_kana(store: LanguageStore) -> None:
    items = onboarding.placement_items(store, "ja", seed=1)
    assert items["kana_check"] is True
    assert len(items["bands"]) == len(onboarding.BANDS)
    assert all(len(b["items"]) == onboarding.PER_BAND for b in items["bands"])
    assert all(not item["id"].startswith("ja:kana") for b in items["bands"] for item in b["items"])


def test_placement_marks_the_known_bands_and_sets_the_level(store: LanguageStore) -> None:
    answers = [{"band": b, "known": True} for b in range(3) for _ in range(6)]
    answers += [{"band": 3, "known": i < 3} for i in range(6)]  # 50%: not marked
    answers += [{"band": 4, "known": True} for _ in range(6)]  # after a gap: not marked
    result = onboarding.apply_placement(store, "de", answers)
    assert result["marked_known"] == 600  # bands 0-2 = ranks 1-600
    assert result["estimate"] == 600 + 200 + 600
    assert result["level"] == "B1"
    assert store.profile("de")["level"] == "B1"
    # Known-from-the-test words don't use up today's new-word budget.
    summary = service.overview(store)["languages"][0]
    assert summary["counts"]["known"] == 600 and summary["counts"]["new_today"] == 0
    assert store.learner()["placement"]["de"]["level"] == "B1"


def test_placement_can_mark_kana_known(store: LanguageStore) -> None:
    result = onboarding.apply_placement(store, "ja", [], {"hiragana": True, "katakana": False})
    assert result["marked_known"] == 46 and result["level"] == "A0"


def test_concepts_list_progress_and_study_together(store: LanguageStore, tmp_path: Path) -> None:
    concepts = [
        {
            "concept": "water",
            "rank": 1,
            "words": {"de": "de:de50", "fr": "fr:fr60", "pl": "pl:pl70", "ja": "ja:ja200"},
        },
        {"concept": "house", "rank": 2, "words": {"de": "de:de9", "fr": "fr:fr8", "pl": "pl:pl7"}},
    ]
    with gzip.open(store.seed_dir / "concepts.json.gz", "wt", encoding="utf-8") as handle:
        json.dump(concepts, handle)
    onboarding.save_setup(store, ["en"], ["de"], ["pl"], None)  # fr and ja inactive
    listing = service.concepts(store)
    assert listing["languages"] == ["de", "pl"]
    water = listing["concepts"][0]
    assert water["concept"] == "water" and set(water["words"]) == {"de", "pl"}
    assert water["words"]["de"]["status"] == "new"

    assert service.study_concept(store, "water")["queued"] == 2
    store.update_profile("de", {"daily_new": 3})
    words = [c["word"] for c in service.queue(store, "de")["cards"]]
    assert words[0] == "de50"  # the queued concept word comes first
    assert service.concepts(store, query="wat")["concepts"][0]["words"]["pl"]["status"] == "queued"
    with pytest.raises(KeyError):
        service.study_concept(store, "nothing")


def test_grammar_items_are_well_formed() -> None:
    from deepglottt.language_learning.grammar_check import GRAMMAR, LEVEL_ORDER

    for code, items in GRAMMAR.items():
        assert items, code
        levels = [LEVEL_ORDER.index(level) for level, *_ in items]
        assert levels == sorted(levels), f"{code} items must go from easy to hard"
        for level, prompt, choices, answer in items:
            assert "___" in prompt and answer in choices and len(set(choices)) == 4, (code, prompt)


def test_grammar_level_stops_at_the_first_weak_level() -> None:
    from deepglottt.language_learning.grammar_check import GRAMMAR, grammar_level

    items = GRAMMAR["fr"]
    right = lambda indexes: [{"index": i, "choice": items[i][3]} for i in indexes]  # noqa: E731
    assert grammar_level("fr", right(range(len(items)))) == "C1"
    assert grammar_level("fr", right([0, 1, 2, 3])) == "A2"  # A2 half right, B1 none
    assert grammar_level("fr", right([5, 6, 7, 8, 9])) == "A0"  # can't skip A1
    assert grammar_level("fr", []) is None


def test_overall_level_is_the_lower_of_vocabulary_and_grammar(store: LanguageStore) -> None:
    from deepglottt.language_learning.grammar_check import GRAMMAR
    from deepglottt.language_learning.tutor import learner_summary

    # Strong vocabulary (cognates!) but grammar only to A2: the French case.
    vocab = [{"band": b, "known": True} for b in range(7) for _ in range(6)]
    items = GRAMMAR["fr"]
    grammar = [{"index": i, "choice": items[i][3]} for i in range(5)]
    result = onboarding.apply_placement(store, "fr", vocab, grammar_answers=grammar)
    assert result["vocabulary_level"] == "C1" and result["grammar_level"] == "A2"
    assert result["level"] == "A2" and store.profile("fr")["level"] == "A2"
    assert "French A2 (refreshing, vocabulary C1, grammar A2)" in learner_summary(store)


def test_skill_ratings_are_saved_and_reach_the_tutor(store: LanguageStore) -> None:
    from deepglottt.language_learning.tutor import learner_summary

    skills = {
        "fr": {
            "reading": "strong",
            "vocabulary": "strong",
            "speaking": "weak",
            "bogus": "strong",
            "writing": "meh",
        }
    }
    state = onboarding.save_setup(store, ["en"], ["fr"], [], None, skills)
    assert state["skills"] == {
        "fr": {"reading": "strong", "vocabulary": "strong", "speaking": "weak"}
    }
    assert "strong: reading, vocabulary; weak: speaking" in learner_summary(store)


def test_opening_setup_again_keeps_a_language_under_way(store: LanguageStore) -> None:
    onboarding.save_setup(store, ["en"], [], ["pl"], "Bun")
    store.ensure_seeded("pl")
    store.set_status("pl:pl1", "pl", "known", service.now_utc())
    store.update_profile("pl", {"level": "A2"})
    onboarding.save_setup(store, ["en"], [], ["pl", "nl"], "Bun")
    profiles = {p["lang"]: p for p in store.profiles()}
    assert profiles["pl"]["level"] == "A2" and profiles["nl"]["level"] == "A0"
