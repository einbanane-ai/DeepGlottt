from __future__ import annotations

from deepglottt.language_learning.false_friends import (
    apply_audit,
    apply_cross_audit,
    audit_key,
    cross_candidates,
    cross_key,
    load_audit,
    load_cross_audit,
    one_edit,
    skeleton,
)


def test_audited_same_meaning_links_become_cognates() -> None:
    rows = [
        {
            "word": "mama",
            "links": [{"kind": "false_friend", "lang": "en", "term": "mama", "means": "mum"}],
        },
        {
            "word": "data",
            "links": [{"kind": "false_friend", "lang": "en", "term": "data", "means": "date"}],
        },
        {"word": "nowy", "links": [{"kind": "cognate", "lang": "en", "term": "new"}]},
    ]
    audit = {
        audit_key("pl", "mama", "mama"): "same",
        audit_key("pl", "data", "data"): "false_friend",
    }
    assert apply_audit("pl", rows, audit) == 1
    assert rows[0]["links"] == [{"kind": "cognate", "lang": "en", "term": "mama", "same": True}]
    assert rows[1]["links"][0]["kind"] == "false_friend"
    assert rows[2]["links"][0] == {"kind": "cognate", "lang": "en", "term": "new"}


def test_the_shipped_audit_keeps_the_real_traps() -> None:
    audit = load_audit()
    assert audit[audit_key("pl", "mama", "mama")] == "same"
    assert audit[audit_key("de", "Kind", "kind")] == "false_friend"
    assert audit[audit_key("de", "mein", "mine")] == "false_friend"


# ---------- between target languages ----------


def _row(word: str, gloss: str, pos: str = "noun", links: list | None = None) -> dict:
    return {"word": word, "pos": pos, "glosses": [{"text": gloss}], "links": links or []}


def test_cross_key_is_the_same_from_both_sides() -> None:
    assert cross_key("nl", "gedicht", "de", "Gericht") == cross_key(
        "de", "Gericht", "nl", "gedicht"
    )
    assert cross_key("de", "Gericht", "nl", "gedicht") == "de|Gericht|nl|gedicht"


def test_skeleton_merges_spellings_that_sound_alike() -> None:
    assert skeleton("dywan") == skeleton("Diwan")
    assert skeleton("klaar") == skeleton("klar")
    assert skeleton("wissen") == skeleton("vissen")
    assert one_edit(skeleton("Gericht"), skeleton("gedicht"))


def test_candidates_come_from_links_and_close_spellings() -> None:
    decks = {
        "de": [
            _row("Gericht", "court (of justice)"),
            _row(
                "hier",
                "here",
                "adv",
                [{"kind": "look_alike", "lang": "fr", "term": "hier", "target": "fr:hier"}],
            ),  # fmt: skip
            _row(
                "Bild",
                "picture",
                links=[{"kind": "shared", "lang": "nl", "term": "beeld", "target": "nl:beeld"}],
            ),  # fmt: skip
            _row(
                "Mutter",
                "mother",
                links=[{"kind": "shared", "lang": "nl", "term": "moeder", "target": "nl:moeder"}],
            ),  # fmt: skip
        ],
        "nl": [
            _row("gedicht", "poem"),
            _row("beeld", "image; statue"),
            _row("moeder", "mother"),
            _row("fiets", "bicycle"),
        ],
        "fr": [_row("hier", "yesterday", "adv")],
    }
    found = {c["key"]: c["source"] for c in cross_candidates(decks)}
    assert found == {
        "de|Gericht|nl|gedicht": "spelling",
        "de|hier|fr|hier": "look_alike",
        "de|Bild|nl|beeld": "shared",  # no shared gloss word: Claude decides
    }  # Mutter/moeder share "mother", so they are not asked about
    assert cross_candidates(decks, {"de|hier|fr|hier": "false_friend"}) and all(
        c["key"] != "de|hier|fr|hier" for c in cross_candidates(decks, {"de|hier|fr|hier": "x"})
    )


def test_false_friends_link_both_words_and_replace_a_look_alike() -> None:
    hier = _row("hier", "here", "adv", [{"kind": "look_alike", "lang": "fr", "term": "hier",
                                         "target": "fr:hier"}])  # fmt: skip
    decks = {
        "de": [hier, _row("Bild", "picture")],
        "fr": [
            _row(
                "hier",
                "yesterday",
                "adv",
                [{"kind": "look_alike", "lang": "de", "term": "hier", "target": "de:hier"}],
            )
        ],  # fmt: skip
        "nl": [_row("beeld", "image")],
    }
    audit = {"de|hier|fr|hier": "false_friend", "de|Bild|nl|beeld": "same"}
    assert apply_cross_audit(decks, audit) == 2
    assert hier["links"] == [{"kind": "false_friend", "lang": "fr", "term": "hier",
                              "gloss": "yesterday", "means": "here", "target": "fr:hier"}]  # fmt: skip
    assert decks["fr"][0]["links"][0]["gloss"] == "here"
    assert decks["de"][1]["links"] == []  # "same": nothing to warn about
    assert apply_cross_audit(decks, audit) == 2 and len(hier["links"]) == 1  # idempotent


def test_a_word_shows_at_most_three_false_friends_closest_first() -> None:
    gericht = _row("Gericht", "court")
    others = [
        _row(w, w + " meaning") for w in ("gedicht", "gezicht", "gewicht", "gerucht", "bericht")
    ]
    audit = {cross_key("de", "Gericht", "nl", o["word"]): "false_friend" for o in others}
    apply_cross_audit({"de": [gericht], "nl": others}, audit)
    assert [x["term"] for x in gericht["links"]] == [
        "bericht",
        "gedicht",
        "gerucht",
    ]  # one letter off
    assert all(len(o["links"]) == 1 for o in others)


def test_english_corrections_leave_cross_links_alone() -> None:
    rows = [{"word": "Art", "links": [{"kind": "false_friend", "lang": "fr", "term": "art"}]}]
    assert apply_audit("de", rows, {audit_key("de", "Art", "art"): "same"}) == 0


def test_the_shipped_cross_audit_keeps_the_classics() -> None:
    audit = load_cross_audit()
    assert audit["de|Gericht|nl|gedicht"] == "false_friend"
    assert audit["de|leiden|nl|leiden"] == "false_friend"
    assert audit["de|hier|fr|hier"] == "false_friend"
    assert audit["de|Bild|nl|beeld"] == "same"
    assert set(audit.values()) <= {"false_friend", "same", "unlike"}
