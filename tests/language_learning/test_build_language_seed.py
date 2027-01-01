from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "build_language_seed", ROOT / "scripts/build_language_seed.py"
)
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


def entry(word, pos="noun", glosses=("house",), **extra):
    return {
        "word": word,
        "pos": pos,
        "lang": "German",
        "senses": [{"glosses": [g]} for g in glosses],
        **extra,
    }


def test_gender_comes_from_the_headword_line() -> None:
    assert (
        seed.gender_of(
            entry("Haus", head_templates=[{"expansion": "Haus n (strong, genitive Hauses)"}])
        )
        == "n"
    )
    assert (
        seed.gender_of(entry("eau", head_templates=[{"expansion": "eau f (plural eaux)"}])) == "f"
    )
    assert (
        seed.gender_of(
            entry("dom", head_templates=[{"expansion": "dom m inan (diminutive domek)"}])
        )
        == "m"
    )


def test_form_of_senses_are_not_lemmas() -> None:
    des = entry("des", pos="article", glosses=())
    des["senses"] = [
        {"glosses": ["genitive of der"], "tags": ["form-of"], "form_of": [{"word": "der"}]}
    ]
    assert seed.lexeme(des, "de") is None
    assert seed.form_targets_filtered(des) == ["der"]


def test_chess_abbreviations_do_not_become_targets() -> None:
    d = entry("D", glosses=())
    d["senses"] = [
        {
            "glosses": ["abbreviation of dame"],
            "tags": ["abbreviation"],
            "alt_of": [{"word": "dame"}],
        }
    ]
    assert seed.form_targets_filtered(d) == []


def test_etymology_tree_is_trimmed_to_prose() -> None:
    text = "Etymology tree\nProto-Germanic *hūsą\nGerman Haus\nFrom Middle High German hūs."
    assert (
        seed.clean_etymology(entry("Haus", etymology_text=text)) == "From Middle High German hūs."
    )


def test_japanese_kana_redirects_are_recognised_and_cleaned() -> None:
    kana = {"word": "のむ", "pos": "verb", "senses": [{"glosses": ["飲む, 呑む: to drink"]}]}
    assert seed.kana_redirect(kana) == "飲む"
    row = seed.strip_redirect_prefixes({"glosses": [{"text": "飲む, 呑む: to drink", "tags": []}]})
    assert row["glosses"][0]["text"] == "to drink"
    assert seed.kana_redirect({"word": "飲む", "senses": [{"glosses": ["to drink"]}]}) is None


def test_kana_deck_has_both_scripts_with_distinct_ids() -> None:
    deck = seed.kana_deck()
    assert len(deck) == 92
    assert deck[0]["word"] == "あ" and deck[46]["word"] == "ア"
    assert len({row["key"] for row in deck}) == 92


def test_merge_puts_primary_meaning_first_and_drops_letter_entries() -> None:
    rows = [
        {
            "word": "a",
            "pos": "noun",
            "glosses": [{"text": "The name of the Latin-script letter A", "tags": []}],
        },
        {"word": "a", "pos": "conj", "glosses": [{"text": "and", "tags": []}]},
    ]
    merged = seed.merge(rows)
    assert merged["pos"] == "conj"
    assert merged["glosses"][0]["text"] == "and"


def deck_row(word, gloss, rank=1, **etym):
    base = {"ancestors": [], "weak": [], "borrowed": [], "cognates": []}
    return {
        "rank": rank,
        "word": word,
        "pos": "noun",
        "glosses": [{"text": gloss, "tags": []}],
        "_etym": {**base, **etym},
    }


def kinds(row):
    return [(link["kind"], link["lang"], link["term"]) for link in row.get("links", [])]


def test_link_decks_finds_cognates_false_friends_borrowings_and_relatives() -> None:
    decks = {
        "de": [
            deck_row(
                "Wasser",
                "water",
                ancestors=[["gem-pro", "*watōr"], ["ine-pro", "*wódr̥"]],
                cognates=[["en", "water"]],
            ),
            deck_row("bekommen", "to receive; to get", 2, cognates=[["en", "become"]]),
            deck_row("Kind", "child", 3),
            deck_row("Küche", "kitchen", 4),
        ],
        "fr": [deck_row("pain", "bread", ancestors=[["la", "pānis", "bread"]])],
        "pl": [
            deck_row("woda", "water", weak=[["ine-pro", "*wódr̥"]]),
            deck_row(
                "kuchnia", "kitchen", 2, ancestors=[["de", "Küche"]], borrowed=[["de", "Küche"]]
            ),
            deck_row("szpital", "hospital", 3, weak=[["gem-pro", "*watōr"]]),
        ],
        "ja": [],
    }
    seed.link_decks(decks)
    de, fr, pl = ({r["word"]: r for r in decks[c]} for c in ("de", "fr", "pl"))
    assert ("cognate", "en", "water") in kinds(de["Wasser"])
    assert ("shared", "pl", "woda") in kinds(de["Wasser"])
    assert ("false_friend", "en", "become") in kinds(de["bekommen"])
    assert ("false_friend", "en", "kind") in kinds(de["Kind"])
    assert ("false_friend", "en", "pain") in kinds(fr["pain"])
    assert ("root", "la", "pānis") in kinds(fr["pain"])
    borrowed = [link for link in pl["kuchnia"]["links"] if link["kind"] == "borrowed"]
    assert borrowed and borrowed[0]["target"] == "de:Küche" and borrowed[0]["gloss"] == "kitchen"
    # A link-only ancestor with unrelated meanings is not a relative.
    assert not any(k[0] == "shared" for k in kinds(pl["szpital"]))
    assert all("_etym" not in row for rows in decks.values() for row in rows)


def test_etymology_reads_templates_chains_and_links() -> None:
    entry = {
        "lang_code": "pl",
        "etymology_templates": [
            {"name": "ety", "args": {"1": "pl", "2": ":bor", "3": "de:Schlafrock"}},
            {"name": "inh", "args": {"1": "pl", "2": "zlw-opl", "3": "woda"}},
            {"name": "cog", "args": {"1": "en", "2": "water"}},
            {"name": "root", "args": {"1": "pl", "2": "ine-pro", "3": "*wed-"}},
        ],
        "etymology_links": [
            ["*wed-", "Reconstruction:Proto-Indo-European/wed-"],
            ["*voda", "Reconstruction:Proto-Slavic/voda"],
        ],
    }
    etym = seed.etymology(entry)
    assert ["de", "Schlafrock"] in [b[:2] for b in etym["borrowed"]]
    assert ["zlw-opl", "woda"] in [a[:2] for a in etym["ancestors"]]
    assert ["en", "water"] in etym["cognates"]
    # Roots ending in "-" are too generic; link-only reconstructions are kept as weak.
    assert all(not a[1].endswith("-") for a in etym["ancestors"] + etym["weak"])
    assert ["sla-pro", "*voda"] in [w[:2] for w in etym["weak"]]


def test_outdated_meanings_do_not_lead_a_card() -> None:
    nos = entry("nos", lang="Polish")
    parent = "nose (on the face)"
    nos["senses"] = [
        {"glosses": [parent, "trunk"], "raw_glosses": ["(Middle Polish) trunk"], "tags": ["Middle"]},
        {"glosses": ["nose (sense of smell)"], "tags": ["colloquial"]},
    ]
    assert [g["text"] for g in seed.lexeme(nos, "pl")["glosses"]][0] == parent
    assert all("Middle" not in g["text"] for g in seed.lexeme(nos, "pl")["glosses"])
    old = entry("oraz", pos="adv")
    old["senses"] = [{"glosses": ["at once"], "raw_glosses": ["(obsolete) at once"]}]
    rows = [seed.lexeme(old, "pl"), seed.lexeme(entry("oraz", pos="conj", glosses=("and",)), "pl")]
    assert seed.merge(rows)["glosses"][0]["text"] == "and"


def test_examples_are_modern_and_decent() -> None:
    word = entry("Haus")
    word["senses"] = [
        {"glosses": ["x"], "tags": ["derogatory"], "examples": [{"text": "a", "english": "a"}]},
        {
            "glosses": ["house"],
            "examples": [
                {"text": "1932, Erich Mühsam, Prosa", "english": "b"},
                {"text": "Das Hauſ", "english": "c"},
                {"text": "Das alte Haus", "english": "d", "ref": "1788, Somebody"},
                {"text": "Das Haus ist neu.", "english": "The house is new."},
            ],
        },
    ]
    assert [e["text"] for e in seed.examples(word, "de")] == ["Das Haus ist neu."]


def test_shipped_decks_follow_the_content_audit() -> None:
    import gzip
    import json

    for code, pieces in seed.AUDIT["skip"].items():
        with gzip.open(seed.OUT / f"{code}.jsonl.gz", "rt", encoding="utf-8") as handle:
            rows = {r["word"]: r for r in map(json.loads, handle)}
        texts = [e["text"] for r in rows.values() for e in r.get("examples") or []]
        assert not [t for t in texts if "ſ" in t or any(p in t for p in pieces)], code
        for word, written in seed.AUDIT["examples"].get(code, {}).items():
            assert rows[word]["examples"] == written
