"""Build the inflection tables the forms trainer drills, from Wiktionary (kaikki.org).

Usage (same downloaded extracts as ``build_language_seed.py``):

    python scripts/build_form_tables.py --cache ../data-cache de fr pl nl ja

Only words in the starter decks are kept. Output goes to
``deepglottt/language_learning/data/forms/<code>.json.gz`` (Wiktionary content, CC BY-SA 4.0):
``{word: {"pos": ..., "tables": {table: {cell: [form, other accepted forms...]}}, ...}}``.
Japanese keeps only each verb's class and reading; its forms follow rules
(``deepglottt.language_learning.inflection``).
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
SEED = ROOT / "deepglottt/language_learning/data/seed"
OUT = ROOT / "deepglottt/language_learning/data/forms"
KAIKKI = {"de": "German", "fr": "French", "pl": "Polish", "ja": "Japanese", "nl": "Dutch"}
POS = {"noun", "verb", "adj"}
PERSONS = {"first-person": "1", "second-person": "2", "third-person": "3"}
NUMBERS = {"singular": "s", "plural": "p"}
CASES = ("nominative", "genitive", "dative", "accusative", "instrumental", "locative", "vocative")
CASE_KEY = {c: c[:3] for c in CASES}
GENDERS = {"masculine": "m", "feminine": "f", "neuter": "n"}
# Rows that are not the standard form a learner should produce.
SKIP_TAGS = {
    "archaic", "obsolete", "rare", "dialectal", "colloquial", "Flanders", "humorous", "ironic",
    "majestic", "alternative", "nonstandard", "error-unrecognized-form", "table-tags",
    "inflection-template", "romanization", "multiword-construction", "negative", "comparative",
    "superlative", "predicative", "impersonal", "formal", "diminutive",
}  # fmt: skip
# Letters a written form may use (keeps IPA rows such as "paʁl" out).
LETTERS = {
    "de": r"[A-Za-zÄÖÜäöüß' -]+",
    "fr": r"[A-Za-zÀ-ÿœŒæÆ' -]+",
    "pl": r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż -]+",
    "nl": r"[A-Za-zÀ-ÿ' -]+",
}


def seed_words(code: str) -> dict[tuple[str, str], int]:
    words = {}
    with gzip.open(SEED / f"{code}.jsonl.gz", "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["pos"] in POS:
                words.setdefault((row["word"], row["pos"]), row["rank"])
    return words


def first_table(entry: dict) -> list[dict]:
    """The rows of the entry's first inflection table (later ones are variants)."""
    rows, templates = [], 0
    for form in entry.get("forms") or []:
        tags = form.get("tags") or []
        if "inflection-template" in tags:
            templates += 1
            if templates > 1:
                break
            continue
        if templates == 1 and form.get("source") in ("conjugation", "declension"):
            rows.append(form)
    return rows


def usable(code: str, form: dict) -> str | None:
    value = (form.get("form") or "").strip()
    if not value or value in ("-", "—") or value.startswith("-"):
        return None
    if not re.fullmatch(LETTERS[code], value):
        return None
    return value


def put(table: dict, cell: str, value: str) -> None:
    cell_forms = table.setdefault(cell, [])
    if value not in cell_forms:
        cell_forms.append(value)


def person(tags: set[str]) -> str | None:
    p = next((PERSONS[t] for t in tags if t in PERSONS), None)
    n = next((NUMBERS[t] for t in tags if t in NUMBERS), None)
    return f"{p}{n}" if p and n else None


# --- German -------------------------------------------------------------------------------


def german(entry: dict, pos: str) -> dict:
    tables: dict[str, dict] = defaultdict(dict)
    if pos == "verb":  # the perfect is in the second table, built from the auxiliary
        for form in entry.get("forms") or []:
            tags = set(form.get("tags") or [])
            value = (form.get("form") or "").strip()
            cell = person(tags)
            if (
                {"perfect", "indicative", "multiword-construction"} <= tags
                and cell
                and cell not in tables["perfect"]
                and re.fullmatch(LETTERS["de"], value)
            ):
                put(tables["perfect"], cell, value)
    for form in first_table(entry):
        tags = set(form.get("tags") or [])
        value = usable("de", form)
        if not value or tags & SKIP_TAGS:
            continue
        if pos == "verb":
            cell = person(tags)
            if "imperative" in tags:
                put(tables["imperative"], "2s" if "singular" in tags else "2p", value)
            elif cell and "indicative" in tags and "present" in tags:
                put(tables["present"], cell, value)
            elif cell and "indicative" in tags and "preterite" in tags:
                put(tables["preterite"], cell, value)
            elif "participle" in tags and "past" in tags:
                put(tables["participle"], "past", value)
        elif pos == "noun":
            case = next((CASE_KEY[t] for t in tags if t in CASE_KEY), None)
            number = next((NUMBERS[t] for t in tags if t in NUMBERS), None)
            if case and number:
                put(tables["cases"], f"{case}.{number}", value)
        elif pos == "adj":
            case = next((CASE_KEY[t] for t in tags if t in CASE_KEY), None)
            slot = (
                "p" if "plural" in tags else next((GENDERS[t] for t in tags if t in GENDERS), None)
            )
            kind = next((k for k in ("strong", "weak", "mixed") if k in tags), None)
            if case and slot and kind:
                put(tables[kind], f"{case}.{slot}", value.split()[-1])
    return tables


# --- French -------------------------------------------------------------------------------

FR_TENSES = (
    ("subjunctive", "subjunctive"),
    ("imperfect", "imperfect"),
    ("future", "future"),
    ("conditional", "conditional"),
    ("present", "present"),
)


def french(entry: dict, pos: str) -> tuple[dict, dict]:
    tables: dict[str, dict] = defaultdict(dict)
    extra: dict = {}
    if pos == "verb":
        for form in entry.get("forms") or []:
            value = form.get("form") or ""
            if "multiword-construction" in (form.get("tags") or []) and value.endswith(
                "+ past participle"
            ):
                extra["aux"] = "être" if value.startswith("être") else "avoir"
                break
        for form in first_table(entry):
            tags = set(form.get("tags") or [])
            value = usable("fr", form)
            if not value or tags & SKIP_TAGS or "historic" in tags or "imperative" in tags:
                continue
            if "participle" in tags and "past" in tags:
                put(tables["participle"], "past", value)
                continue
            cell = person(tags)
            if not cell:
                continue
            if "subjunctive" in tags and "imperfect" in tags:
                continue
            for tag, table in FR_TENSES:
                if tag in tags:
                    put(tables[table], cell, value)
                    break
    elif pos == "adj":
        for form in entry.get("forms") or []:
            tags = set(form.get("tags") or [])
            value = usable("fr", form)
            if not value or tags & SKIP_TAGS or "before-vowel" in tags:
                continue
            if tags == {"feminine"} or tags == {"feminine", "singular"}:
                put(tables["agreement"], "f.s", value)
            elif tags == {"masculine", "plural"}:
                put(tables["agreement"], "m.p", value)
            elif tags == {"feminine", "plural"}:
                put(tables["agreement"], "f.p", value)
        if tables:
            put(tables["agreement"], "m.s", entry["word"])
    elif pos == "noun":
        for form in entry.get("forms") or []:
            tags = set(form.get("tags") or [])
            value = usable("fr", form)
            if value and tags == {"plural"}:
                if value != entry["word"] + "s":  # only plurals worth drilling
                    put(tables["plural"], "p", value)
                break
    return tables, extra


# --- Polish -------------------------------------------------------------------------------


def polish(entry: dict, pos: str) -> tuple[dict, dict]:
    tables: dict[str, dict] = defaultdict(dict)
    extra: dict = {}
    rows = first_table(entry)
    if pos == "noun":
        for form in rows:
            tags = set(form.get("tags") or [])
            value = usable("pl", form)
            case = next((CASE_KEY[t] for t in tags if t in CASE_KEY), None)
            number = next((NUMBERS[t] for t in tags if t in NUMBERS), None)
            if value and case and number and not tags & SKIP_TAGS:
                put(tables["cases"], f"{case}.{number}", value)
    elif pos == "adj":
        for form in rows:
            tags = set(form.get("tags") or [])
            value = usable("pl", form)
            if not value or (tags - {"error-unrecognized-form"}) & SKIP_TAGS:
                continue
            case = next((CASE_KEY[t] for t in tags if t in CASE_KEY), "nom")
            if "plural" in tags:
                slot = "pv" if "virile" in tags else "p"
            else:
                slot = next((GENDERS[t] for t in tags if t in GENDERS), None)
                if slot == "m" and case == "acc":
                    slot = "man" if "animate" in tags else "m"
            if slot and (f"{case}.{slot}" not in tables["cases"]):
                put(tables["cases"], f"{case}.{slot}", value)
    elif pos == "verb":
        # Wiktionary's Polish tables tag only the third person; rows come 1, 2, 3 in order.
        seen: dict[tuple, int] = defaultdict(int)
        if "perfective" in entry_tags(entry):
            extra["perfective"] = True
        for form in rows:
            tags = set(form.get("tags") or [])
            value = usable("pl", form)
            if not value or tags & SKIP_TAGS or " " in value:
                continue
            number = "s" if "singular" in tags else "p" if "plural" in tags else None
            if not number:
                continue
            if "present" in tags or ("future" in tags and "perfective" in entry_tags(entry)):
                table = "present"
                key = ("present", number)
            elif "past" in tags:
                gender = (
                    next((GENDERS[t] for t in tags if t in GENDERS), None)
                    if number == "s"
                    else ("v" if "virile" in tags else "nv")
                )
                if not gender:
                    continue
                table = "past"
                key = ("past", number, gender)
            else:
                continue
            if "third-person" in tags:
                p = "3"
            else:
                seen[key] += 1
                if seen[key] > 2:
                    continue
                p = str(seen[key])
            cell = f"{p}{number}" if table == "present" else f"{p}{number}.{key[2]}"
            if cell not in ("1s.n", "2s.n"):  # "robiłom" exists on paper only
                put(tables[table], cell, value)
    return tables, extra


def entry_tags(entry: dict) -> set[str]:
    tags = set(entry.get("tags") or [])
    for form in entry.get("forms") or []:
        if "table-tags" in (form.get("tags") or []):
            tags.add(form.get("form") or "")
    return tags


# --- Dutch --------------------------------------------------------------------------------

NL_PERSON = {"1s": "1s", "2s": "2s", "3s": "3s"}


def dutch(entry: dict, pos: str) -> tuple[dict, dict]:
    tables: dict[str, dict] = defaultdict(dict)
    extra: dict = {}
    if pos == "verb":
        tags_all = entry_tags(entry)
        if "strong" in tags_all:
            extra["strong"] = True
        for form in first_table(entry):
            tags = set(form.get("tags") or [])
            value = usable("nl", form)
            if not value or tags & SKIP_TAGS or "subjunctive" in tags or "imperative" in tags:
                continue
            if "participle" in tags:
                if "past" in tags:
                    put(tables["participle"], "past", value)
                continue
            tense = "present" if "present" in tags else "past" if "past" in tags else None
            if not tense:
                continue
            cell = person(tags) or ("1p" if "plural" in tags else None)
            if cell and cell not in tables[tense]:
                put(tables[tense], cell, value)
    elif pos == "noun":
        for form in entry.get("forms") or []:
            tags = set(form.get("tags") or [])
            value = usable("nl", form)
            if not value or (tags - {"diminutive", "neuter"}) & SKIP_TAGS:
                continue
            if tags == {"plural"}:
                put(tables["plural"], "p", value)
            elif tags == {"diminutive", "neuter"} and "dim" not in tables["plural"]:
                put(tables["plural"], "dim", value)
    elif pos == "adj":
        for form in entry.get("forms") or []:
            tags = set(form.get("tags") or [])
            value = usable("nl", form)
            if not value:
                continue
            if tags == {"comparative"}:
                put(tables["degrees"], "comp", value)
            elif tags == {"superlative"}:
                put(tables["degrees"], "sup", value)
            elif {"indefinite", "positive", "singular", "masculine"} <= tags:
                put(tables["degrees"], "infl", value)
    return tables, extra


# --- Japanese -----------------------------------------------------------------------------

JA_TYPES = {"1": "godan", "1s": "iku", "2": "ichidan", "suru": "suru", "kuru": "kuru"}


def japanese(entry: dict, pos: str) -> dict | None:
    for head in entry.get("head_templates") or []:
        args = head.get("args") or {}
        if head.get("name") == "ja-verb" and pos == "verb":
            kind = JA_TYPES.get(args.get("type", ""))
            reading = args.get("1") or (entry["word"] if kind in ("suru", "kuru") else "")
            if kind == "suru" and not reading:
                reading = "する"
            if kind and reading:
                return {"pos": "verb", "class": kind, "reading": reading}
        if head.get("name") == "ja-adj" and pos == "adj" and args.get("infl") == "i":
            reading = args.get("1") or entry["word"]
            return {"pos": "adj", "class": "i", "reading": reading}
    return None


# --- Build --------------------------------------------------------------------------------


def build(code: str, cache: Path) -> dict:
    wanted = seed_words(code)
    out: dict[str, dict] = {}
    path = cache / f"{KAIKKI[code]}.jsonl.gz"
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            word, pos = entry.get("word"), entry.get("pos")
            if (word, pos) not in wanted or word in out:
                continue
            if code == "ja":
                info = japanese(entry, pos)
                if info:
                    out[word] = info
                continue
            extra: dict = {}
            if code == "de":
                tables = german(entry, pos)
            elif code == "fr":
                tables, extra = french(entry, pos)
            elif code == "pl":
                tables, extra = polish(entry, pos)
            else:
                tables, extra = dutch(entry, pos)
            tables = {name: cells for name, cells in tables.items() if cells}
            if tables:
                out[word] = {"pos": pos, "rank": wanted[(word, pos)], "tables": tables, **extra}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("languages", nargs="+", choices=sorted(KAIKKI))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for code in args.languages:
        data = build(code, args.cache)
        target = OUT / f"{code}.json.gz"
        with gzip.open(target, "wt", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        print(f"{code}: {len(data)} words -> {target.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
