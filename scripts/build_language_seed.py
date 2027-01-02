"""Build DeepGlottt's starter vocabulary from Wiktionary (kaikki.org) + wordfreq.

Usage (needs the Wiktionary extracts downloaded and ``pip install wordfreq``):

    python scripts/build_language_seed.py --cache ../data-cache --size 3000 de fr pl ja nl

Extract files: https://kaikki.org/dictionary/<Language>/kaikki.org-dictionary-<Language>.jsonl.gz

How it works: wordfreq gives the most common *surface forms* ("des", "ist", "są").
Wiktionary's form-of senses map each one back to its dictionary word ("der", "sein",
"być"). Every word is credited with the frequency of all its forms, and the top N
dictionary words become the seed deck. Output goes to
``deepglottt/language_learning/data/seed/<code>.jsonl.gz`` (Wiktionary content, CC BY-SA 4.0).

Cross-language links (v0.3, Polyglott): each word's etymology (inheritance chains,
borrowings, cognate notes) is read from the Wiktionary templates and links. After all
decks are built, every word gets ``links``: where it was borrowed from, its English
cognates, false friends (look-alikes with another meaning), and related words in the
other decks. Build all four languages in one run so the decks can be linked.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deepglottt/language_learning/data/seed"

KAIKKI = {"de": "German", "fr": "French", "pl": "Polish", "ja": "Japanese", "nl": "Dutch"}
KEEP_POS = {
    "noun",
    "verb",
    "adj",
    "adv",
    "pron",
    "det",
    "article",
    "prep",
    "postp",
    "conj",
    "particle",
    "num",
    "intj",
    "contraction",
    "counter",
    "adnominal",
    "phrase",
}
# "c": Dutch common gender (a "de" word).
# Parts of speech whose words are themselves the most frequent surfaces (adverbs too:
# "niet", "maar", "uit" aren't really forms of the rare verbs nieten, maren, uiten).
CLOSED_CLASS = {
    "pron",
    "det",
    "article",
    "prep",
    "postp",
    "conj",
    "particle",
    "num",
    "contraction",
    "adv",
}
GENDERS = {"m", "f", "n", "c", "m pl", "f pl", "n pl", "c pl", "m or f", "m or n", "f or n"}
KANA = re.compile(r"^[぀-ヿーー・]+$")
MAX_GLOSSES = 4
MAX_EXAMPLES = 2
MAX_FORMS = 14
TEMPLATE_KEYS = ("1", "2", "3", "4", "t", "id")
ETYMOLOGY_TEMPLATES = {
    "inh",
    "inh+",
    "bor",
    "bor+",
    "der",
    "der+",
    "lbor",
    "slbor",
    "cog",
    "noncog",
    "calque",
    "etymon",
    "ety",
    "affix",
    "af",
    "compound",
    "suffix",
    "prefix",
    "m",
    "l",
}


def senses_with_glosses(entry):
    for sense in entry.get("senses", []):
        if sense.get("form_of") or sense.get("alt_of"):
            continue
        tags = set(sense.get("tags", []))
        if tags & {"no-gloss", "form-of", "alt-of"}:
            continue
        glosses = sense.get("glosses") or []
        if glosses:
            yield sense


def form_targets(entry):
    targets = []
    for sense in entry.get("senses", []):
        for key in ("form_of", "alt_of"):
            for target in sense.get(key) or []:
                word = (target.get("word") or "").strip()
                if word and word not in targets:
                    targets.append(word)
    return targets


def gender_of(entry):
    for head in entry.get("head_templates") or []:
        expansion = head.get("expansion") or ""
        rest = (
            expansion[len(entry["word"]) :].strip() if expansion.startswith(entry["word"]) else ""
        )
        match = re.match(r"^(m or f|m or n|f or n|[mfnc](?: pl)?)\b", rest)
        if match and match.group(1) in GENDERS:
            return match.group(1)
    for sense in entry.get("senses", []):
        tags = set(sense.get("tags", []))
        for tag, short in (("masculine", "m"), ("feminine", "f"), ("neuter", "n")):
            if tag in tags and entry.get("pos") == "noun":
                return short
    return None


def clean_etymology(entry):
    text = (entry.get("etymology_text") or "").strip()
    if text.startswith("Etymology tree"):
        lines = text.split("\n")
        marker = f"{entry.get('lang')} {entry['word']}"
        for index, line in enumerate(lines):
            if line.strip() == marker:
                text = "\n".join(lines[index + 1 :]).strip()
                break
        else:
            text = lines[-1].strip()
    return text[:600] or None


# Wiktionary language names (from link anchors) -> codes used in templates.
LANG_CODES = {
    "English": "en",
    "German": "de",
    "French": "fr",
    "Polish": "pl",
    "Japanese": "ja",
    "Latin": "la",
    "Late Latin": "LL",
    "Medieval Latin": "ML",
    "New Latin": "NL",
    "Ancient Greek": "grc",
    "Greek": "el",
    "Italian": "it",
    "Spanish": "es",
    "Portuguese": "pt",
    "Dutch": "nl",
    "Old English": "ang",
    "Middle English": "enm",
    "Old French": "fro",
    "Middle French": "frm",
    "Old High German": "goh",
    "Middle High German": "gmh",
    "Old Polish": "zlw-opl",
    "Old Japanese": "ojp",
    "Middle Chinese": "ltc",
}
# Link anchors name proto-languages in full; templates use codes. Normalise to codes.
PROTO_CODES = {
    "Proto-Indo-European": "ine-pro",
    "Proto-Germanic": "gem-pro",
    "Proto-West Germanic": "gmw-pro",
    "Proto-Slavic": "sla-pro",
    "Proto-Balto-Slavic": "ine-bsl-pro",
    "Proto-Italic": "itc-pro",
    "Proto-Celtic": "cel-pro",
    "Proto-Japonic": "jpx-pro",
    "Proto-Hellenic": "grk-pro",
}
BORROW = {"bor", "bor+", "lbor", "slbor", "ubor", "obor", "calque", "slbor+", "lbor+"}
ANCESTOR = {"inh", "inh+", "der", "der+", "uder", *BORROW}
CHAIN_ITEM = re.compile(r"([a-z]{2,3}(?:-[a-z]{2,4}){0,2}|[A-Z]{2}):([^<>,]+)")
NOT_LANG = {"id", "ety", "t", "pos", "tr", "q", "qq", "g", "lit"}


def split_terms(value: str) -> list[str]:
    return [t.strip() for t in re.split(r",|/", value or "") if t.strip() and t.strip() != "-"]


def link_language(page: str) -> tuple[str | None, str | None]:
    """'hus#Old_High_German:_house' -> ('goh', 'house'); reconstruction pages too."""
    gloss = None
    if "#" in page:
        anchor = page.split("#", 1)[1]
        name, _, gloss = anchor.partition(":")
        name = name.replace("_", " ")
        gloss = gloss.replace("_", " ").strip() or None
    elif page.startswith("Reconstruction:"):
        name = page[len("Reconstruction:") :].split("/", 1)[0]
    else:
        return None, None
    if name.startswith("Proto-"):
        return PROTO_CODES.get(name, name), gloss
    return LANG_CODES.get(name), gloss


def etymology(entry) -> dict:
    """Ancestors, borrowing sources and cognates from templates and links."""
    ancestors: list[list[str]] = []
    weak: list[list[str]] = []  # from page links: may be ancestors, may be comparisons
    borrowed: list[list[str]] = []
    cognates: list[list[str]] = []

    def add(bucket, lang, term, gloss=None):
        term = term.strip()
        bare = term.lstrip("*")
        if not lang or not bare or bare.endswith("-") or bare.startswith("-"):
            return
        row = [lang, term] + ([gloss] if gloss else [])
        if all(r[:2] != row[:2] for r in bucket):
            bucket.append(row)

    for template in entry.get("etymology_templates") or []:
        name = template.get("name")
        args = template.get("args") or {}
        gloss = args.get("t") or args.get("5") or args.get("gloss") or None
        if name in ANCESTOR:
            for term in split_terms(args.get("3", "")):
                add(ancestors, args.get("2"), term, gloss)
                if name in BORROW:
                    add(borrowed, args.get("2"), term, gloss)
        elif name in {"etymon", "ety"}:
            chain = [
                (lang, term)
                for lang, term in CHAIN_ITEM.findall(args.get("3", ""))
                if lang not in NOT_LANG
            ]
            relation = args.get("2", "")
            for index, (lang, term) in enumerate(chain):
                add(ancestors, lang, term, args.get("id") if index == 0 else None)
                if index == 0 and relation.lstrip(":") in {"bor", "lbor", "slbor", "calque"}:
                    add(borrowed, lang, term, args.get("id"))
        elif name in {"cog", "noncog"}:
            for term in split_terms(args.get("2", "")):
                add(cognates, args.get("1"), term)
    for link in entry.get("etymology_links") or []:
        if not isinstance(link, list) or len(link) < 2:
            continue
        term, page = link[0], link[1]
        lang, gloss = link_language(page)
        if not lang:
            continue
        if lang.endswith("-pro") or lang.startswith("Proto-") or page.startswith("Reconstruction:"):
            add(weak, lang, term, gloss)
        elif (
            lang == "en"
            and entry.get("lang_code") != "ja"
            and all(b[:2] != ["en", term] for b in borrowed)
        ):
            add(cognates, "en", term)
    return {
        "ancestors": ancestors[:24],
        "weak": weak[:24],
        "borrowed": borrowed[:3],
        "cognates": cognates[:24],
    }


def first_ipa(entry):
    for sound in entry.get("sounds") or []:
        if sound.get("ipa") and not sound.get("tags"):
            return sound["ipa"]
    for sound in entry.get("sounds") or []:
        if sound.get("ipa"):
            return sound["ipa"]
    return None


def first_audio(entry):
    for sound in entry.get("sounds") or []:
        if sound.get("mp3_url"):
            return sound["mp3_url"]
    return None


def japanese_reading(entry):
    for head in entry.get("head_templates") or []:
        candidate = ((head.get("args") or {}).get("1") or "").replace(" ", "")
        if candidate and KANA.match(candidate):
            return candidate
    if KANA.match(entry["word"]):
        return entry["word"]
    for sound in entry.get("sounds") or []:
        other = sound.get("other")
        if other and KANA.match(other):
            return other
    return None


def japanese_ruby(entry):
    for form in entry.get("forms") or []:
        if "canonical" in (form.get("tags") or []) and form.get("ruby"):
            return form["ruby"]
    return None


def romanization(entry):
    for form in entry.get("forms") or []:
        if "romanization" in (form.get("tags") or []) and form.get("form"):
            value = form["form"]
            if not any(word in value for word in ("kanji", "grade", "Jōyō", "Jinmeiyō")):
                return value
    return None


def key_forms(entry):
    rows = []
    for form in entry.get("forms") or []:
        tags = form.get("tags") or []
        value = form.get("form") or ""
        if not value or {"table-tags", "inflection-template", "romanization", "canonical"} & set(
            tags
        ):
            continue
        if value in {"-", "—", entry["word"]} and "nominative" not in tags:
            continue
        rows.append({"form": value, "tags": tags[:6]})
        if len(rows) >= MAX_FORMS:
            break
    return rows


# Content read and judged by hand: sentences to leave out, and a few written for a card.
AUDIT = json.loads((OUT.parent / "content_audit.json").read_text(encoding="utf-8"))
# Meanings whose example sentences don't belong on a learner's card.
UNSUITABLE_EXAMPLES = {
    "archaic", "obsolete", "dated", "middle", "dialectal", "slang", "vulgar", "offensive",
    "derogatory", "pejorative", "slur", "ethnic",
}  # fmt: skip
OLDEST_SOURCE = {"fr": 1800}  # French spelling settled earlier; elsewhere 1900
YEAR = re.compile(r"\b1[0-9]{3}\b")
# Some quotations carry their source where the sentence should be ("1932, Erich Mühsam, …").
CITATION = re.compile(r"^(?:1[0-9]|20)\d\d\b.{0,20},|\bVerlag,|\bEm\. Querido|\(Haarlem 1|, chap\. \d|^Lothar Berg,")


def mark_nsfw(row: dict, code: str) -> dict:
    """Flag crude words, and crude side meanings of ordinary words, for the app's NSFW setting."""
    if row["word"] in AUDIT["nsfw"].get(code, ()):
        return {**row, "nsfw": True}
    pieces = AUDIT["nsfw_meanings"].get(code, {}).get(row["word"], ())
    glosses = [
        {**g, "nsfw": True} if any(p in g["text"] for p in pieces) else g for g in row["glosses"]
    ]
    return {**row, "glosses": glosses} if pieces else row


def suitable_example(text: str, source: str, code: str | None) -> bool:
    if "ſ" in text or CITATION.search(text):  # ſ: spelling from before modern print
        return False
    years = [int(y) for y in YEAR.findall(source)]
    if years and min(years) < OLDEST_SOURCE.get(code, 1900):
        return False
    return not any(piece in text for piece in AUDIT["skip"].get(code, ()))


def examples(entry, code=None):
    written = AUDIT["examples"].get(code, {}).get(entry["word"])
    if written and entry.get("pos") == "noun":
        return [dict(e) for e in written]
    rows = []
    for sense in senses_with_glosses(entry):
        if sense_words(sense) & UNSUITABLE_EXAMPLES:
            continue
        for example in sense.get("examples") or []:
            text = example.get("text")
            english = example.get("english") or example.get("translation")
            if not text or not english or len(text) > 160:
                continue
            if not suitable_example(text, example.get("ref") or "", code):
                continue
            row = {"text": text, "en": english}
            if example.get("roman"):
                row["roman"] = example["roman"]
            if example.get("ruby"):
                row["ruby"] = example["ruby"]
            rows.append(row)
            if len(rows) >= MAX_EXAMPLES:
                return rows
    return rows


# Senses a learner shouldn't meet first: figurative, slang, old or rare uses.
MARGINAL = {
    "figuratively", "figurative", "slang", "colloquial", "informal", "archaic", "obsolete", "dated",
    "rare", "literary", "humorous", "derogatory", "vulgar", "offensive", "dialectal", "nonstandard",
    "poetic", "pejorative", "euphemistic", "historical", "jargon", "uncommon", "auxiliary",
}  # fmt: skip


REGIONAL = {
    "austria", "switzerland", "swiss", "belgium", "quebec", "canada", "louisiana", "regional",
    "africa", "african", "southern", "northern", "bavaria", "silesia", "provincial", "local",
}  # fmt: skip
# Labels that only describe grammar: dropped from the shown text, since they say nothing about meaning.
GRAMMAR_LABELS = {
    "relational", "transitive", "intransitive", "countable", "uncountable", "reflexive", "impersonal",
    "ambitransitive", "comparable", "not", "plural", "singular", "usually", "often", "chiefly", "in",
}  # fmt: skip


def qualifier_words(sense: dict) -> set[str]:
    raw = " ".join(sense.get("raw_glosses") or []).lower()
    qualifier = re.match(r"^\(([^)]*)\)", raw)
    return set(re.findall(r"[a-z]+", qualifier.group(1))) if qualifier else set()


def sense_words(sense: dict) -> set[str]:
    return {t.lower() for t in sense.get("tags", [])} | qualifier_words(sense)


# Meanings no longer in use ("Middle Polish"): shown only when a word has no other.
OUTDATED = {"archaic", "obsolete", "middle"}
# Slurs against a group are left out when the word has another meaning.
SLURS = {"slur", "ethnic"}


# Capitalised words in a Polish label that aren't the places a dialect word is used in.
NOT_PLACES = {
    "Middle", "Polish", "Poland", "Internet", "Christianity", "Catholicism", "Judaism", "Islam",
    "Anglicanism", "Lutheranism", "Protestantism", "Orthodoxy", "Buddhism", "Hinduism", "Bible",
    "Old", "New", "Testament", "Roman", "Catholic", "Greek", "Slavic", "Norse", "Christian",
}  # fmt: skip


def regional(sense: dict, words: set[str], code: str | None) -> bool:
    if words & REGIONAL:
        return True
    if code != "pl":
        return False
    label = re.match(r"^\(([^)]*)\)", " ".join(sense.get("raw_glosses") or []))
    if not label or "colloquial" in label.group(1):  # "colloquial or Zagórze": used everywhere
        return False
    return bool(set(re.findall(r"\b[A-ZŁŚŻŹĆ]\w+", label.group(1))) - NOT_PLACES)


def sense_rank(sense: dict, code: str | None = None, entry_tags: frozenset = frozenset()) -> int:
    """0 everyday, 1 marginal, 2 regional, 3 outdated or a slur. ``entry_tags`` are on every
    meaning of the entry (they describe one of its forms), so they don't count against one."""
    tags = {t.lower() for t in sense.get("tags", [])} - entry_tags
    words = tags | qualifier_words(sense)
    if words & (OUTDATED | SLURS):
        return 3
    return 2 if regional(sense, words, code) else 1 if words & MARGINAL else 0


def with_parents(senses: list[dict], rank) -> list[dict]:
    """Wiktionary nests meanings ("nose" > "trunk"), and the extract keeps only the inner ones.
    When an inner meaning is outdated, its parent is the one a learner needs."""
    out, seen = [], set()
    for sense in senses:
        glosses = sense.get("glosses") or []
        parent = glosses[0] if len(glosses) > 1 else None
        if parent and not parent.endswith(":") and parent not in seen and rank(sense) == 3:
            seen.add(parent)
            out.append({"glosses": [parent], "tags": []})
        out.append(sense)
    return out


def entry_weight(best: dict, rank: int) -> int:
    """How far back an entry goes on its word's card: 2 outdated, 1 only used in some regions."""
    return 2 if rank == 3 else 1 if rank == 2 or "dialectal" in best.get("tags", []) else 0


def lexeme(entry, code):
    glosses = []
    senses = list(senses_with_glosses(entry))
    shared = [{t.lower() for t in s.get("tags", [])} for s in senses]
    # Japanese entries are split by reading, so there a tag on every meaning is about the meaning.
    entry_tags = frozenset(set.intersection(*shared)) if shared and code != "ja" else frozenset()

    def rank(sense):
        return sense_rank(sense, code, entry_tags)

    dropped = AUDIT["skip_meanings"].get(code, {}).get(entry["word"], ())
    senses = [
        s for s in with_parents(senses, rank)
        if not any(d in (s.get("raw_glosses") or s["glosses"])[-1] for d in dropped)
    ]  # fmt: skip
    senses.sort(key=rank)  # stable: Wiktionary order otherwise
    if senses and rank(senses[0]) < 3:
        senses = [s for s in senses if rank(s) < 3]
    for sense in senses:
        # raw_glosses keep Wiktionary's context label, e.g. "(cooking) a fine-meshed strainer".
        qualifiers = qualifier_words(sense)
        labelled = bool(qualifiers) and not qualifiers <= GRAMMAR_LABELS
        gloss = ((sense.get("raw_glosses") or [None])[-1] if labelled else None) or sense[
            "glosses"
        ][-1]
        gloss = gloss.strip()
        tags = [
            t
            for t in sense.get("tags", [])
            if t not in {"masculine", "feminine", "neuter", "inanimate", "animate", "personal"}
        ]
        if gloss and gloss not in [g["text"] for g in glosses]:
            glosses.append({"text": gloss, "tags": tags[:4]})
        if len(glosses) >= MAX_GLOSSES:
            break
    if not glosses:
        return None
    row = {
        "word": entry["word"],
        "pos": entry["pos"],
        "glosses": glosses,
        "gender": gender_of(entry),
        "ipa": first_ipa(entry),
        "audio": first_audio(entry),
        "forms": key_forms(entry),
        "examples": examples(entry, code),
        "etymology": clean_etymology(entry),
        "_etym": etymology(entry),
        "_weight": entry_weight(senses[0], rank(senses[0])),
    }
    if code == "ja":
        row["reading"] = japanese_reading(entry)
        row["ruby"] = japanese_ruby(entry)
        row["romanization"] = romanization(entry)
    return {k: v for k, v in row.items() if v not in (None, [], "")}


# Japanese kana-spelling entries point at the kanji word: "飲む, 呑む: to drink".
KANA_REDIRECT = re.compile(r"^([^\x00-\x7f,:]+)(?:, [^\x00-\x7f,:]+)*: ")


def kana_redirect(entry) -> str | None:
    """The kanji headword a kana-spelling entry points at (from its first sense)."""
    if not KANA.match(entry["word"]):
        return None
    for sense in senses_with_glosses(entry):
        match = KANA_REDIRECT.match(sense["glosses"][-1])
        return match.group(1).strip() if match else None
    return None


def strip_redirect_prefixes(row: dict) -> dict:
    glosses = [{**g, "text": KANA_REDIRECT.sub("", g["text"])} for g in row["glosses"]]
    return {**row, "glosses": glosses}


SKIP_TARGET_TAGS = {"abbreviation", "initialism", "symbol", "acronym", "clipping"}
LETTER = re.compile(r"\bletter\b|\balphabet\b|\bkana\b|\bsyllable\b", re.I)


def form_targets_filtered(entry):
    targets = []
    for sense in entry.get("senses", []):
        if SKIP_TARGET_TAGS & set(sense.get("tags", [])):
            continue
        for key in ("form_of", "alt_of"):
            for target in sense.get(key) or []:
                word = (target.get("word") or "").strip()
                if word and word not in targets:
                    targets.append(word)
    return targets


def merge(rows):
    """One card per written word: primary part of speech first, others appended."""

    rows = [r for r in rows if not all(LETTER.search(g["text"]) for g in r["glosses"])]
    if not rows:
        return None
    # Entries with only outdated meanings are left out, regional ones come last.
    rows = [r for r in rows if r.get("_weight", 0) < 2] or rows
    rows = sorted(rows, key=lambda r: r.get("_weight", 0))
    primary = {k: v for k, v in rows[0].items() if k != "_weight"}
    if primary.get("_etym"):
        primary["_etym"] = {k: list(v) for k, v in primary["_etym"].items()}
    glosses = [{**g, "pos": rows[0]["pos"]} for g in rows[0]["glosses"][:3]]
    for other in rows[1:]:
        if other["pos"] == "intj" and len(rows) > 1:
            continue
        for gloss in other["glosses"][:1]:
            if len(glosses) < 5 and gloss["text"] not in [g["text"] for g in glosses]:
                glosses.append({**gloss, "pos": other["pos"]})
        if other["pos"] == "noun" and other.get("gender") and not primary.get("gender"):
            primary["gender"] = other["gender"]
        for key in ("ipa", "audio", "etymology", "reading", "ruby", "romanization"):
            if not primary.get(key) and other.get(key):
                primary[key] = other[key]
        if other.get("_etym"):
            mine = primary.setdefault(
                "_etym", {"ancestors": [], "weak": [], "borrowed": [], "cognates": []}
            )
            for key in ("ancestors", "weak", "borrowed", "cognates"):
                for row in other["_etym"].get(key, []):
                    if all(r[:2] != row[:2] for r in mine.setdefault(key, [])):
                        mine[key] = [*mine[key], row]
        if len(primary.get("examples", [])) < MAX_EXAMPLES:
            primary["examples"] = (primary.get("examples", []) + other.get("examples", []))[
                :MAX_EXAMPLES
            ]
    primary["glosses"] = glosses
    primary["parts_of_speech"] = list(dict.fromkeys(g["pos"] for g in glosses))
    return primary


HIRAGANA = (
    "あa いi うu えe おo かka きki くku けke こko さsa しshi すsu せse そso たta ちchi つtsu てte とto "
    "なna にni ぬnu ねne のno はha ひhi ふfu へhe ほho まma みmi むmu めme もmo やya ゆyu よyo "
    "らra りri るru れre ろro わwa をwo んn"
).split()


def kana_deck() -> list[dict]:
    """Hiragana, then katakana: a Japanese beginner learns the scripts before words."""

    rows = []
    for script, offset in (("hiragana", 0), ("katakana", 0x60)):
        for item in HIRAGANA:
            char, roman = item[0], item[1:]
            char = chr(ord(char) + offset)
            rows.append(
                {
                    "key": f"kana:{char}",
                    "word": char,
                    "pos": "kana",
                    "reading": char,
                    "romanization": roman,
                    "glosses": [{"text": f"{script} ‘{roman}’", "tags": [script], "pos": "kana"}],
                    "parts_of_speech": ["kana"],
                }
            )
    return rows


def build(code: str, cache: Path, size: int, forms_out: dict | None = None) -> list[dict]:
    from wordfreq import get_frequency_dict

    path = cache / f"{KAIKKI[code]}.jsonl.gz"
    entries: dict[str, list[dict]] = defaultdict(list)  # exact word -> lexemes, page order
    forms: dict[str, set[str]] = defaultdict(set)  # lowercase form -> exact lemma words
    redirects: dict[str, set[str]] = defaultdict(set)  # Japanese kana spelling -> kanji headwords
    kana_rows: dict[str, list[dict]] = defaultdict(list)
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            if entry.get("pos") not in KEEP_POS or entry.get("lang_code") != code:
                continue
            word = entry["word"]
            if " " in word:
                continue
            if len(word) > 1 or code == "ja":
                for target in form_targets_filtered(entry):
                    forms[word.lower()].add(target)
            row = lexeme(entry, code)
            if code == "ja" and (target := kana_redirect(entry)):
                redirects[word].add(target)
                if row:
                    kana_rows[word].append(strip_redirect_prefixes(row))
                continue
            if row:
                entries[word].append(row)

    words: dict[str, dict] = {}
    by_lower: dict[str, list[str]] = defaultdict(list)
    for word, rows in entries.items():
        merged = merge(rows)
        if merged:
            words[word] = merged
            by_lower[word.lower()].append(word)

    frequencies = get_frequency_dict(code)
    reading_index: dict[str, list[str]] = defaultdict(list)
    for key, row in words.items():
        if row.get("reading") and row["reading"] != key:
            reading_index[row["reading"]].append(key)
    by_kanji: dict[str, list[str]] = defaultdict(list)
    for kana_word, targets in redirects.items():
        # Only a kanji word read exactly like this kana spelling counts (ある -> 有る, not の -> 篦).
        candidates = [t for t in targets if t in words and words[t].get("reading") == kana_word]
        # Verbs/adjectives rarely share a reading, so a more frequent one wins (いく -> 行く, not 生く).
        candidates += [
            t
            for t in reading_index.get(kana_word, [])
            if t in words
            and t not in candidates
            and words[t]["pos"] in {"verb", "adj"}
            and frequencies.get(t, 0) > max([frequencies.get(c, 0) for c in candidates] or [0])
        ]
        best = max(candidates, key=lambda t: frequencies.get(t, 0)) if candidates else None
        if kana_word in words:
            if not best and kana_rows.get(kana_word) and not any(t in words for t in targets):
                extra = merge(kana_rows[kana_word])
                if extra:
                    own = words[kana_word]
                    words[kana_word] = {
                        **own,
                        "glosses": (extra["glosses"][:2] + own["glosses"])[:5],
                        "parts_of_speech": list(
                            dict.fromkeys(extra["parts_of_speech"] + own.get("parts_of_speech", []))
                        ),
                        "alt_spellings": sorted(targets, key=lambda t: -frequencies.get(t, 0))[:2],
                    }
            if best:
                own = words[kana_word]
                extra = [
                    {**g, "pos": g.get("pos", words[best]["pos"])}
                    for g in words[best]["glosses"][:2]
                ]
                words[kana_word] = {
                    **own,
                    "glosses": (extra + own["glosses"])[:5],
                    "parts_of_speech": list(
                        dict.fromkeys([g["pos"] for g in extra] + own.get("parts_of_speech", []))
                    ),
                    "alt_spellings": [best],
                }
                del words[best]
                by_lower[best.lower()].remove(best)
                forms[best].add(kana_word)
            continue
        if best:
            by_kanji[best].append(kana_word)
            forms[kana_word].add(best)
        elif kana_rows.get(kana_word) and not candidates:
            row = merge(kana_rows[kana_word])
            if row and not any(t in words for t in targets):
                # No kanji entry of its own: keep the kana card, cleaned, with its kanji spelling.
                kanji = sorted(targets, key=lambda t: -frequencies.get(t, 0))
                words[kana_word] = {**row, "alt_spellings": kanji[:2]}
                by_lower[kana_word].append(kana_word)
    for kanji, spellings in by_kanji.items():
        best = max(spellings, key=lambda w: frequencies.get(w, 0))
        row = words[kanji]
        if frequencies.get(best, 0) > frequencies.get(kanji, 0):
            # Usually written in kana: show the kana, keep the kanji as an alternative.
            row = {**row, "word": best, "key": kanji, "reading": best, "alt_spellings": [kanji]}
            row.pop("ruby", None)
        else:
            row = {**row, "alt_spellings": [best]}
        words[kanji] = row

    def exact_or_case(surface: str) -> list[str]:
        candidates = by_lower.get(surface.lower(), [])
        exact = [w for w in candidates if w == surface]
        if exact or len(surface) < 3:
            return exact
        return [w for w in candidates if words[w]["pos"] == "noun"][:1]

    scores: dict[str, float] = defaultdict(float)
    for surface, frequency in get_frequency_dict(code).items():
        if frequency < 1e-7:
            continue
        lemma_hits = exact_or_case(surface)
        targets = [
            t
            for t in forms.get(surface.lower(), ())
            if t in words
            and t not in lemma_hits
            and t.lower() != surface.lower()
            and (len(t) > 1 or code == "ja")
        ]
        # Dutch: a surface that is itself a function word or adverb ("in", "maar", "niet")
        # keeps its own frequency; Wiktionary also lists it as a form of a rare verb (innen,
        # maren, nieten). Elsewhere the inflected reading is often the common one (German
        # "willen" of Wille, Polish "dniem"), so the other decks keep the 90/10 split.
        closed = code == "nl" and any(
            CLOSED_CLASS & {words[w]["pos"], *words[w].get("parts_of_speech", [])}
            for w in lemma_hits
        )
        lemma_share = 0.1 if targets and not closed else 1.0
        for word in lemma_hits:
            if (
                code == "ja"
                and len(surface) == 1
                and KANA.match(surface)
                and words[word]["pos"] != "particle"
            ):
                continue
            scores[word] += frequency * lemma_share
        for word in targets if lemma_share < 1.0 or not lemma_hits else ():
            scores[word] += frequency * (1 - lemma_share if lemma_hits else 1.0) / len(targets)

    ranked = sorted(scores.items(), key=lambda item: -item[1])
    rows = []
    kana = kana_deck() if code == "ja" else []
    for row in kana:
        rows.append({"rank": len(rows) + 1, "freq": 0, **row})
    for word, score in ranked:
        row = words[word]
        if row["pos"] == "phrase" or (code != "de" and word[:1].isupper()):
            continue
        if meanings := AUDIT["meanings"].get(code, {}).get(word):
            row = {**row, "pos": meanings[0]["pos"], "glosses": meanings,
                   "parts_of_speech": [meanings[0]["pos"]], "examples": []}  # fmt: skip
            if row["pos"] != words[word]["pos"]:
                row["forms"] = []
        row = mark_nsfw(row, code)
        rows.append({"rank": len(rows) + 1, "freq": round(score * 1e6, 3), **row})
        if len(rows) >= size + len(kana):
            break
    print(f"{code}: {len(rows)} words", flush=True)
    if forms_out is not None:  # the dictionary builder also wants surface form -> lemmas
        forms_out.update({surface: set(targets) for surface, targets in forms.items()})
    return rows


# ---------- cross-language links (Polyglott) ----------

LINK_LANGS = {"en", "de", "fr", "pl", "ja", "nl"}
# Ancestors shared by too many deck words (e.g. a Latin pronoun) say nothing specific.
MAX_ANCESTOR_SHARE = 8
MAX_LINKS = 6
# Languages a learner can declare fluent besides English (onboarding.FLUENT_CHOICES):
# their cognates are kept so a card can show the word in every language you know.
OTHER_KNOWN = {
    "es",
    "it",
    "pt",
    "nl",
    "ru",
    "uk",
    "cs",
    "sv",
    "da",
    "no",
    "nb",
    "fi",
    "hu",
    "ro",
    "el",
    "tr",
    "ar",
    "he",
    "hi",
    "zh",
    "ko",
    "vi",
    "id",
}
# Only common English words count as look-alikes (drops "maison", "eau", "dom").
ENGLISH_MIN_ZIPF = 3.9
# Spelling similarity above which a cognate is a look-alike a learner could confuse
# (bekommen/become, deutsch/Dutch) rather than a related word (klein/clean, Geld/yield).
LOOK_ALIKE = 0.7
# Names that wordfreq's English list treats as words.
ENGLISH_NAMES = {
    "pierre",
    "daniel",
    "york",
    "nick",
    "tom",
    "sam",
    "ben",
    "chan",
    "frank",
    "jean",
    "stan",
    "don",
    "mars",
    "pan",
    "jan",
    "max",
    "anna",
    "maria",
    "paul",
    "michel",
    "marc",
    "adam",
    "ted",
}
PROTO_INDO_EUROPEAN = {"ine-pro", "Proto-Indo-European"}
KIND_ORDER = {
    "false_friend": 0,
    "borrowed": 1,
    "cognate": 2,
    "shared": 3,
    "root": 4,
    "look_alike": 5,
}


STOP_WORDS = {
    "to",
    "a",
    "the",
    "of",
    "be",
    "one",
    "an",
    "in",
    "or",
    "and",
    "for",
    "with",
    "as",
    "on",
    "at",
    "by",
    "is",
    "it",
    "s",
}


def fold(text: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", text.lower().lstrip("*"))
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def gloss_words(row: dict) -> set[str]:
    words: set[str] = set()
    for gloss in row.get("glosses", []):
        words.update(re.findall(r"[a-z]+", fold(gloss["text"])))
    return words


def means(term: str, words: set[str]) -> bool:
    """Does an English term show up among a word's meanings (allowing inflection)?"""
    parts = re.findall(r"[a-z]+", fold(term))
    if not parts:
        return False
    head = max(parts, key=len)
    if head in words or (len(head) >= 5 and any(w.startswith(head[:5]) for w in words)):
        return True
    # Inflected forms: "fallen" ~ "fall", "houses" ~ "house".
    stem = re.sub(r"(ing|ed|en|es|s)$", "", head)
    return len(stem) >= 3 and any(
        w == stem or re.sub(r"(ing|ed|en|es|s)$", "", w) == stem for w in words
    )


def similar(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, fold(a), fold(b)).ratio()


def short_gloss(row: dict) -> str:
    text = row["glosses"][0]["text"] if row.get("glosses") else ""
    return re.sub(r"\s*\(.*?\)", "", text).split(";")[0].strip()[:60]


def link_decks(decks: dict[str, list[dict]]) -> None:
    """Fill ``links`` on every row in place, then drop the raw etymology."""
    from wordfreq import top_n_list, zipf_frequency

    english = {w for w in top_n_list("en", 30000) if zipf_frequency(w, "en") >= ENGLISH_MIN_ZIPF}
    lookup = {code: {row["word"]: row for row in rows} for code, rows in decks.items()}
    by_fold = {code: defaultdict(list) for code in decks}
    for code, rows in decks.items():
        for row in rows:
            if row.get("pos") != "kana":
                by_fold[code][fold(row["word"])].append(row)

    def row_id(code: str, row: dict) -> str:
        return f"{code}:{row.get('key') or row['word']}"

    def keys(code: str, row: dict) -> set[tuple[str, str]]:
        etym = row.get("_etym", {})
        own = {(code, fold(row["word"]))} | {(code, fold(a)) for a in row.get("alt_spellings", [])}
        ancestors = {(lang, fold(term)) for lang, term, *_ in etym.get("ancestors", [])}
        weak = {("~" + lang, fold(term)) for lang, term, *_ in etym.get("weak", [])}
        return own | ancestors | weak

    all_keys = {code: [keys(code, row) for row in rows] for code, rows in decks.items()}
    # (lang, term) -> [(deck, row index, weak?)]; "~lang" marks a link-only (weak) ancestor.
    index: dict[tuple[str, str], list[tuple[str, int, bool]]] = defaultdict(list)
    for code, key_sets in all_keys.items():
        for i, key_set in enumerate(key_sets):
            for lang, term in key_set:
                index[(lang.lstrip("~"), term)].append((code, i, lang.startswith("~")))

    for code, rows in decks.items():
        for i, row in enumerate(rows):
            if row.get("pos") == "kana":
                row.pop("_etym", None)
                continue
            etym = row.get("_etym") or {}
            meaning = gloss_words(row)
            links: list[dict] = []
            seen: set[tuple[str, str]] = set()

            def add(kind: str, lang: str, term: str, **extra):
                if (lang, fold(term)) in seen or (lang == code and fold(term) == fold(row["word"])):
                    return
                seen.add((lang, fold(term)))
                links.append(
                    {
                        "kind": kind,
                        "lang": lang,
                        "term": term,
                        **{k: v for k, v in extra.items() if v},
                    }
                )

            # Borrowed from one of the languages you know or learn.
            for lang, term, *gloss in etym.get("borrowed", [])[:1]:
                if lang not in LINK_LANGS:
                    continue
                target = lookup.get(lang, {}).get(term)
                if (
                    lang == "en"
                    and not means(term, meaning)
                    and similar(term, row.get("romanization") or row["word"]) >= LOOK_ALIKE
                ):
                    add("false_friend", "en", term, means=short_gloss(row), source="borrowed")
                else:
                    add(
                        "borrowed",
                        lang,
                        term,
                        gloss=(gloss[0] if gloss else None) or (target and short_gloss(target)),
                        target=target and row_id(lang, target),
                    )

            # English cognates: transparent, related, or a false friend.
            for lang, term, *_ in etym.get("cognates", []):
                if lang != "en" or len([x for x in links if x["lang"] == "en"]) >= 2:
                    continue
                if means(term, meaning):
                    add("cognate", "en", term, same=True)
                elif code == "ja" or fold(term) not in english:
                    continue
                elif (
                    len(term) >= 4
                    and fold(term) in english
                    and similar(term, row["word"]) >= LOOK_ALIKE
                ):
                    add("false_friend", "en", term, means=short_gloss(row))
                else:
                    add("cognate", "en", term)

            # Cognates in other languages a learner may already speak (Polyglott: show the
            # word "radiating" to the languages you know). The UI shows only your fluent ones.
            others: dict[str, int] = defaultdict(int)
            for lang, term, *_ in etym.get("cognates", []):
                if lang in OTHER_KNOWN and lang != code and others[lang] < 1 and code != "ja":
                    others[lang] += 1
                    add("cognate", lang, term)

            # Spelled like a common English word.
            folded = fold(row["word"])
            if (
                code != "ja"
                and len(folded) >= 3
                and folded in english
                and folded not in ENGLISH_NAMES
                # über/uber, même/meme: an accent or umlaut already tells them apart.
                and row["word"].lower().isascii()
                and ("en", folded) not in seen
                # "der", "und", "von" show up in English text, but they are German words there.
                and zipf_frequency(folded, code) - zipf_frequency(folded, "en") <= 1.5
            ):
                if means(folded, meaning):
                    add("cognate", "en", folded, same=True)
                else:
                    add("false_friend", "en", folded, means=short_gloss(row), source="spelling")

            # Relatives in your other decks: shared ancestry or a direct borrowing.
            mine = all_keys[code][i]
            related: dict[tuple[str, int], int] = defaultdict(int)
            for lang, term in mine:
                hits = index.get((lang.lstrip("~"), term), [])
                if len({(c, j) for c, j, _ in hits}) > MAX_ANCESTOR_SHARE or len(term) < 2:
                    continue
                for other_code, j, other_weak in hits:
                    if other_code == code:
                        continue
                    # A shared prehistoric root, or an ancestor only mentioned in a link, is too
                    # loose on its own: the meanings must overlap too.
                    loose = lang.startswith("~") or other_weak or lang in PROTO_INDO_EUROPEAN
                    if loose and not (gloss_words(decks[other_code][j]) & meaning - STOP_WORDS):
                        continue
                    related[(other_code, j)] += 1
            for (other_code, j), _score in sorted(
                related.items(), key=lambda kv: (-kv[1], decks[kv[0][0]][kv[0][1]]["rank"])
            )[:3]:
                other = decks[other_code][j]
                add(
                    "shared",
                    other_code,
                    other["word"],
                    gloss=short_gloss(other),
                    target=row_id(other_code, other),
                )

            # Same spelling in another deck, but unrelated: a look-alike to keep apart.
            if code != "ja":
                for other_code in decks:
                    if other_code in (code, "ja"):
                        continue
                    for other in by_fold[other_code].get(folded, [])[:1]:
                        if (other_code, fold(other["word"])) in seen:
                            continue
                        if gloss_words(other) & meaning - STOP_WORDS:
                            continue
                        add(
                            "look_alike",
                            other_code,
                            other["word"],
                            gloss=short_gloss(other),
                            target=row_id(other_code, other),
                        )

            # Latin / Greek ancestor as a memory hook (aqua -> eau, aquarium).
            for lang, term, *gloss in etym.get("ancestors", []):
                if lang in {"la", "LL", "ML", "grc"} and not term.startswith("*"):
                    add(
                        "root",
                        "la" if lang in {"LL", "ML"} else lang,
                        term,
                        gloss=gloss[0] if gloss else None,
                    )
                    break

            links.sort(key=lambda link: KIND_ORDER[link["kind"]])
            if links:
                main = [x for x in links if x["kind"] != "cognate" or x["lang"] in LINK_LANGS]
                extra = [x for x in links if x not in main]
                row["links"] = main[:MAX_LINKS] + extra[:6]
            row.pop("_etym", None)


# ---------- concepts (Polyglott's concept-based decks) ----------

CONCEPT_STOP = {
    "the", "a", "an", "to", "of", "and", "or", "in", "on", "at", "for", "with", "by", "be", "is",
    "it", "this", "that", "one", "some", "used", "form", "alternative", "obsolete", "plural",
}  # fmt: skip
MAX_CONCEPTS = 400


def concept_head(row: dict) -> str | None:
    """The main English meaning of a word, reduced to one head word ("house", "eat")."""
    if not row.get("glosses") or row.get("pos") in {
        "kana",
        "particle",
        "article",
        "det",
        "pron",
        "conj",
    }:
        return None
    text = re.sub(r"\(.*?\)|\[.*?\]", " ", row["glosses"][0]["text"]).lower()
    text = re.split(r"[;,:/]", text)[0].strip()
    tokens = re.findall(r"[a-z]+", text)
    words = [w for w in tokens if w not in CONCEPT_STOP]
    # One clear meaning only ("house", "to eat"); longer glosses are definitions, not concepts.
    if len(words) != 1 or len(tokens) > 3:
        return None
    return words[0]


def build_concepts(decks: dict[str, list[dict]]) -> list[dict]:
    def exact(row: dict, head: str) -> bool:
        first = re.split(r"[;,:/]", row["glosses"][0]["text"].lower())[0].strip()
        return first in {head, f"to {head}", f"a {head}", f"an {head}", f"the {head}"}

    def word_class(row: dict) -> str:
        pos = row.get("pos")
        return {"noun": "noun", "verb": "verb", "adj": "mod", "adv": "mod", "num": "num"}.get(
            pos, "other"
        )

    # Keyed by (meaning, part of speech): "love" the verb and "love" the noun are different cards.
    best: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for code, rows in decks.items():
        for row in rows:
            meaning = concept_head(row)
            if not meaning:
                continue
            head = (meaning, word_class(row))
            # Only words whose first meaning is exactly the concept ("to have (to)" is not
            # "have", "and so on" is not "how"); the most common such word per language.
            if not exact(row, meaning):
                continue
            current = best[head].get(code)
            if current is None or row["rank"] < current["rank"]:
                best[head][code] = row
    # One entry per meaning: the part of speech that covers the most languages.
    chosen: dict[str, dict[str, dict]] = {}
    for (meaning, _cls), by_lang in sorted(best.items(), key=lambda kv: -len(kv[1])):
        chosen.setdefault(meaning, by_lang)
    concepts = []
    for head, by_lang in chosen.items():
        if len(by_lang) < 3:
            continue
        concepts.append(
            {
                "concept": head,
                "score": sum(r["rank"] for r in by_lang.values()) / len(by_lang),
                "words": {
                    code: f"{code}:{r.get('key') or r['word']}" for code, r in by_lang.items()
                },
            }
        )
    concepts.sort(key=lambda c: c["score"])
    return [
        {"rank": i + 1, **{k: v for k, v in c.items() if k != "score"}}
        for i, c in enumerate(concepts[:MAX_CONCEPTS])
    ]


def write(code: str, rows: list[dict]) -> Path:
    from deepglottt.language_learning.false_friends import apply_audit

    # "False friends" checked by hand that mean the same in English (mama, super, auto).
    apply_audit(code, rows)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{code}.jsonl.gz"
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    linked = sum(1 for r in rows if r.get("links"))
    print(
        f"{code}: wrote {len(rows)} words ({linked} with links) -> {out.relative_to(ROOT)}",
        flush=True,
    )
    return out


def main(argv: list[str] | None = None) -> int:
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("languages", nargs="+", choices=sorted(KAIKKI))
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--size", type=int, default=3000)
    args = parser.parse_args(argv)
    with ProcessPoolExecutor(max_workers=len(args.languages)) as pool:
        futures = {code: pool.submit(build, code, args.cache, args.size) for code in args.languages}
        decks = {code: future.result() for code, future in futures.items()}
    link_decks(decks)
    from deepglottt.language_learning.false_friends import apply_cross_audit

    # False friends between the target languages, judged once (scripts/audit_false_friends.py).
    apply_cross_audit(decks)
    for code, rows in decks.items():
        write(code, rows)
    if len(decks) == len(KAIKKI):
        concepts = build_concepts(decks)
        with gzip.open(OUT / "concepts.json.gz", "wt", encoding="utf-8", compresslevel=9) as handle:
            json.dump(concepts, handle, ensure_ascii=False)
        print(
            f"concepts: {len(concepts)} -> {(OUT / 'concepts.json.gz').relative_to(ROOT)}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
