"""Build deepglottt/language_learning/data/wals_facts.json from the WALS CLDF tables.

WALS Online (Dryer & Haspelmath 2013, https://wals.info, CC BY 4.0) gives grammar facts for the
languages a learner can speak or study: cases, gender, articles, word order, aspect, the polite
"you" and yes/no questions. Each value gets a plain label for learners. Where WALS has no value,
or its typologist's view would mislead a learner (English "three genders" counts he/she/it), a
hand-checked entry from SUPPLEMENT replaces it and is marked ``"source": "supplement"``.

    python scripts/build_wals_facts.py [CLDF_DIR]

Without CLDF_DIR the four tables are downloaded from github.com/cldf-datasets/wals.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deepglottt" / "language_learning" / "data" / "wals_facts.json"
CLDF_URL = "https://raw.githubusercontent.com/cldf-datasets/wals/master/cldf/{}.csv"

# DeepGlottt code → WALS language id (Norwegian has no WALS entry).
WALS_IDS = {
    "en": "eng", "de": "ger", "fr": "fre", "es": "spa", "it": "ita", "pt": "por", "nl": "dut",
    "pl": "pol", "ru": "rus", "uk": "ukr", "cs": "cze", "sv": "swe", "da": "dsh", "fi": "fin",
    "hu": "hun", "ro": "rom", "el": "grk", "tr": "tur", "ar": "ams", "he": "heb", "hi": "hin",
    "ja": "jpn", "zh": "mnd", "ko": "kor", "vi": "vie", "id": "ind",
}  # fmt: skip

# topic → (label, WALS features)
TOPICS = {
    "case": ("Cases", ["49A"]),
    "gender": ("Gender", ["30A"]),
    "articles": ("Articles", ["37A", "38A"]),
    "word_order": ("Word order", ["81A"]),
    "aspect": ("Aspect", ["65A"]),
    "polite_you": ("Polite “you”", ["45A"]),
    "yes_no_questions": ("Yes/no questions", ["116A"]),
}

LABELS = {
    "49A-1": "no case endings on nouns", "49A-2": "2 cases", "49A-3": "3 cases",
    "49A-4": "4 cases", "49A-5": "5 cases", "49A-6": "6–7 cases", "49A-7": "8–9 cases",
    "49A-8": "10 or more cases", "49A-9": "case only in pronouns",
    "30A-1": "no grammatical gender", "30A-2": "two genders", "30A-3": "three genders",
    "30A-4": "four genders", "30A-5": "five or more genders",
    "37A-1": "a word for “the”", "37A-2": "“this/that” used as “the”",
    "37A-3": "“the” as an ending on the noun", "37A-4": "no word for “the”",
    "37A-5": "no articles",
    "38A-1": "a word for “a”", "38A-2": "an “a” that is also the word for “one”",
    "38A-3": "“a” as an ending on the noun", "38A-4": "no word for “a”", "38A-5": "no articles",
    "81A-1": "subject–object–verb (verb last)", "81A-2": "subject–verb–object",
    "81A-3": "verb–subject–object", "81A-7": "no fixed order",
    "65A-1": "perfective and imperfective marked on the verb",
    "65A-2": "no perfective/imperfective distinction",
    "45A-1": "one “you” for everyone", "45A-2": "a familiar and a polite “you”",
    "45A-3": "several levels of polite “you”",
    "45A-4": "avoids “you”: names and titles are polite",
    "116A-1": "a question particle", "116A-2": "a question ending on the verb",
    "116A-4": "the verb moves to the front", "116A-6": "only rising intonation",
}  # fmt: skip

# (language, topic) → label. Fills WALS gaps and replaces values that mislead learners.
SUPPLEMENT = {
    ("en", "case"): "only in pronouns (I/me, he/him)",
    ("en", "gender"): "only in pronouns (he, she, it)",
    ("de", "case"): "4 cases (nominative, accusative, dative, genitive)",
    ("de", "word_order"): "verb second in main clauses, verb last in subordinate clauses",
    ("nl", "word_order"): "verb second in main clauses, verb last in subordinate clauses",
    ("sv", "word_order"): "subject–verb–object, verb second in main clauses",
    ("da", "word_order"): "subject–verb–object, verb second in main clauses",
    ("nl", "gender"): "two genders (common “de”, neuter “het”)",
    ("sv", "gender"): "two genders (common, neuter)",
    ("da", "gender"): "two genders (common, neuter)",
    ("pl", "gender"): "three genders",
    ("cs", "gender"): "three genders",
    ("ro", "gender"): "three genders",
    ("it", "gender"): "two genders",
    ("pt", "gender"): "two genders",
    ("ar", "gender"): "two genders",
    ("ja", "gender"): "no grammatical gender",
    ("ko", "gender"): "no grammatical gender",
    ("pl", "case"): "7 cases",
    ("ru", "case"): "6 cases",
    ("uk", "case"): "7 cases",
    ("cs", "case"): "7 cases",
    ("pt", "case"): "no case endings on nouns",
    ("da", "case"): "2 cases",
    ("ja", "case"): "case particles after the noun (が, を, に…)",
    ("ja", "articles"): "no articles",
    ("pl", "aspect"): "perfective and imperfective verb pairs (robić / zrobić)",
    ("uk", "aspect"): "perfective and imperfective verb pairs",
    ("cs", "aspect"): "perfective and imperfective verb pairs",
    ("ru", "aspect"): "perfective and imperfective verb pairs (делать / сделать)",
    ("nl", "aspect"): "no perfective/imperfective distinction",
    ("da", "aspect"): "no perfective/imperfective distinction",
    ("fr", "aspect"): "only in the past: imparfait vs passé composé",
    ("es", "aspect"): "only in the past: imperfecto vs pretérito",
    ("it", "aspect"): "only in the past: imperfetto vs passato prossimo",
    ("pt", "aspect"): "only in the past: imperfeito vs perfeito",
    ("fr", "yes_no_questions"): "“est-ce que”, inversion or rising intonation",
    ("pl", "yes_no_questions"): "the particle “czy” or rising intonation",
}


def read_tables(directory: Path | None) -> dict[str, list[dict]]:
    tables = {}
    for name in ("values", "codes", "parameters", "languages"):
        if directory:
            text = (directory / f"{name}.csv").read_text(encoding="utf-8")
        else:
            with urllib.request.urlopen(CLDF_URL.format(name), timeout=60) as response:
                text = response.read().decode("utf-8")
        tables[name] = list(csv.DictReader(io.StringIO(text)))
    return tables


def build(tables: dict[str, list[dict]]) -> dict:
    wanted = {f for _, features in TOPICS.values() for f in features}
    by_language = {v: k for k, v in WALS_IDS.items()}
    found: dict[tuple[str, str], str] = {}
    for row in tables["values"]:
        code = by_language.get(row["Language_ID"])
        if code and row["Parameter_ID"] in wanted:
            found[(code, row["Parameter_ID"])] = row["Code_ID"]
    languages: dict[str, dict] = {}
    for code in WALS_IDS:
        facts = {}
        for topic, (_, features) in TOPICS.items():
            if (code, topic) in SUPPLEMENT:
                facts[topic] = {"label": SUPPLEMENT[(code, topic)], "source": "supplement"}
                continue
            values = [found[(code, f)] for f in features if (code, f) in found]
            if not values:
                continue
            labels = list(dict.fromkeys(LABELS[v] for v in values))
            facts[topic] = {"label": "; ".join(labels), "source": "wals:" + ",".join(values)}
        languages[code] = facts
    return {
        "source": "WALS Online (Dryer & Haspelmath 2013), https://wals.info, CC BY 4.0, "
        "with hand-checked supplements where WALS has no value or would mislead a learner",
        "topics": {topic: label for topic, (label, _) in TOPICS.items()},
        "languages": languages,
    }


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    data = build(read_tables(directory))
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    facts = sum(len(v) for v in data["languages"].values())
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['languages'])} languages, {facts} facts")


if __name__ == "__main__":
    main()
