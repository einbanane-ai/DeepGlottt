"""Build the website demo deck: site/demo/words.json.

A dozen real cards per language from the starter decks, with the connections the app makes
(English look-alikes, words shared with your other languages, false friends). Favours nouns,
verbs and adjectives that have an example sentence, so every card has something to show.

    .venv/bin/python scripts/build_site_demo.py

The word data is derived from Wiktionary (CC BY-SA 4.0); the site credits it.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile

from deepglottt.language_learning import service
from deepglottt.language_learning.languages import LANGUAGES, article_for
from deepglottt.language_learning.store import LanguageStore

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "demo" / "words.json"
CODES = ["de", "fr", "pl", "ja", "nl"]
PER_LANGUAGE = 12
CONTENT = {"noun", "verb", "adj"}
ARTICLES = {
    "de": {"m": "der", "f": "die", "n": "das"},
    "fr": {"m": "le", "f": "la"},
    "nl": {"m": "de", "f": "de", "n": "het", "c": "de"},
}
LINK_KINDS = {"cognate", "false_friend", "shared", "borrowed", "look_alike"}
# Hand-picked: everyday words with the connections the app is about (English look-alikes,
# false friends, loanwords). Missing ones are reported and skipped.
CURATED = {
    "de": [
        "Haus",
        "Hand",
        "Wasser",
        "Kind",
        "bekommen",
        "Freund",
        "alt",
        "Buch",
        "sprechen",
        "Arm",
        "Mond",
        "Gift",
        "Rat",
        "Brot",
    ],
    "fr": [
        "monde",
        "temps",
        "main",
        "eau",
        "maison",
        "parler",
        "livre",
        "chance",
        "mal",
        "entendre",
        "personne",
        "grand",
        "pain",
        "chat",
    ],
    "pl": [
        "dom",
        "czas",
        "akcja",
        "kot",
        "woda",
        "chleb",
        "mówić",
        "książka",
        "szkoła",
        "pies",
        "rodzina",
        "moment",
        "ręka",
        "miasto",
    ],
    "ja": [
        "名前",
        "水",
        "学校",
        "食べる",
        "ゲーム",
        "アルバイト",
        "パン",
        "猫",
        "友達",
        "電話",
        "本",
        "先生",
        "アンケート",
        "テレビ",
    ],
    "nl": [
        "man",
        "net",
        "wereld",
        "groen",
        "bed",
        "arm",
        "huis",
        "hond",
        "eten",
        "spreken",
        "water",
        "boek",
        "brood",
        "kind",
    ],
}
# Where the dictionary's first senses read oddly on a demo card, the everyday meaning.
MEANINGS = {
    ("fr", "eau"): "water",
    ("fr", "livre"): "book",
    ("fr", "maison"): "house, home",
    ("de", "Buch"): "book",
    ("ja", "先生"): "teacher, doctor",
    ("ja", "パン"): "bread",
    ("ja", "食べる"): "to eat",
    ("nl", "boek"): "book",
    ("nl", "huis"): "house, home",
}
ODD = re.compile(r"[‼⁉〰…~♪＆Ｗ]|\.\.\.")


def short(text: str, room: int = 60) -> str:
    text = re.sub(r"\s*\([^)]*\)", "", text).strip().rstrip(".")
    if len(text) <= room:
        return text
    parts, out = [p.strip() for p in text.split(",")], ""
    for part in parts:
        if len(out) + len(part) + 2 > room:
            break
        out = f"{out}, {part}" if out else part
    return out or text[:room].rsplit(" ", 1)[0]


def article(word: dict) -> str | None:
    if word.get("pos") != "noun" or not word.get("gender"):
        return None
    table = ARTICLES.get(word["lang"], {})
    found = table.get(word["gender"]) or table.get(str(word["gender"]).split(" ")[0])
    if found and word["lang"] == "fr" and "pl" not in word["gender"]:
        return article_for("fr", word["word"], word["gender"])
    return found


def card(word: dict) -> dict | None:
    glosses = [short(g["text"]) for g in word.get("glosses") or [] if g.get("text")]
    glosses = [g for g in glosses if g and (not g[0].isupper() or g.isupper())]
    examples = [
        e
        for e in word.get("examples") or []
        if e.get("text")
        and e.get("en")
        and 4 < len(e["text"]) <= (24 if word["lang"] == "ja" else 60)
        and not ODD.search(e["text"])
    ]
    examples.sort(key=lambda e: (len(e["text"].split()) < 3, len(e["text"])))
    if not glosses:
        return None
    # The first sense, plus the start of the second; no repeats ("to see; to see" → "to see").
    parts: list[str] = []
    for index, gloss in enumerate(glosses[:2]):
        pieces = [p.strip() for p in re.split(r"[;,]", gloss) if p.strip()]
        if index == 1 and len(pieces) > 1:
            continue
        for part in pieces[: (3 if index == 0 else 1)]:
            if (
                part.lower() not in {x.lower() for x in parts}
                and len(part) <= 24
                and not part.lower().startswith(("synonym", "alternative"))
            ):
                parts.append(part)
    meaning = ", ".join(parts[:3]) or glosses[0]
    example = examples[0] if examples else {}
    links = [
        {k: v for k, v in link.items() if k in {"kind", "lang", "term", "gloss", "means", "same"}}
        for link in word.get("links") or []
        if link.get("kind") in LINK_KINDS and link.get("lang") in {"en", *CODES}
    ][:3]
    return {
        "lang": word["lang"],
        "word": word["word"],
        "article": article(word),
        "pos": word.get("pos"),
        "ipa": word.get("ipa"),
        "reading": word.get("reading"),
        "ruby": word.get("ruby"),
        "romanization": word.get("romanization"),
        "audio": word.get("audio"),
        "meaning": MEANINGS.get((word["lang"], word["word"]), meaning),
        "example": example.get("text"),
        "translation": example.get("en"),
        "example_ruby": example.get("ruby"),
        "links": links,
        "rank": word.get("rank"),
    }


def pick(cards: list[dict]) -> list[dict]:
    """A mix: false friends and English look-alikes first, then other connections, then plain."""

    def has(card: dict, kind: str) -> bool:
        return any(link["kind"] == kind for link in card["links"])

    chosen: list[dict] = []
    for test, room in (
        (lambda c: has(c, "false_friend"), 3),
        (lambda c: any(link["kind"] == "cognate" and link.get("same") for link in c["links"]), 4),
        (lambda c: bool(c["links"]), 3),
        (lambda c: True, PER_LANGUAGE),
    ):
        for c in cards:
            if len(chosen) >= PER_LANGUAGE or room == 0:
                break
            if c not in chosen and test(c):
                chosen.append(c)
                room -= 1
    return sorted(chosen, key=lambda c: c["rank"] or 0)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = LanguageStore(Path(tmp) / "demo.db")
        for code in CODES:
            store.ensure_seeded(code)
        deck = {}
        for code in CODES:
            by_word: dict[str, dict] = {}
            for w in service.new_words(store, code, 5000):
                if w.get("pos") in CONTENT:
                    by_word.setdefault(w["word"], w)
            cards = []
            for name in CURATED[code]:
                built = card(by_word[name]) if name in by_word else None
                if built:
                    cards.append(built)
                else:
                    print(f"  {code}: skipped {name}")
            meta = LANGUAGES[code]
            deck[code] = {
                "name": meta.name,
                "native_name": meta.native_name,
                "cards": cards[:PER_LANGUAGE],
            }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(deck, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT, {code: len(v["cards"]) for code, v in deck.items()})


if __name__ == "__main__":
    main()
