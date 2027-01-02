"""Forms trainer: conjugation and declension drills from the Wiktionary inflection tables.

``data/forms/<code>.json.gz`` (built by ``scripts/build_form_tables.py``) holds each starter
word's tables. A *paradigm* is one table a learner practises ("German: present tense",
"Polish: noun cases"); a drill asks for single cells of it in a small frame ("dem ___",
"nie ma ___"). Words come from the learner's own cards first, then from the most common
words for their level. Answers are graded here against the tables, mistakes go to the
mistake log, and each paradigm's best score shows up in Progress as a grammar point.
Japanese forms follow the verb classes (godan, ichidan, する, 来る) and i-adjectives.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
import gzip
import json
from pathlib import Path
import random
import unicodedata

from deepglottt.language_learning.form_lessons import FORM_LESSONS
from deepglottt.language_learning.store import LanguageStore, lexeme_id

DATA = Path(__file__).parent / "data" / "forms"
SET_SIZE = 10
LESSON_CELLS = 18  # how many forms a lesson shows at most, unless one word alone has more
LEARNED = 0.8  # the score from which a paradigm is practised without its lesson
# The most common words a learner at each level is expected to meet.
LEVEL_RANK = {"A0": 300, "A1": 600, "A2": 1200, "B1": 2000, "B2": 3000, "C1": 3000, "C2": 3000}
SOURCE = "forms"

SCHEMA = """
CREATE TABLE IF NOT EXISTS form_scores (
    lang TEXT NOT NULL,
    paradigm TEXT NOT NULL,
    best REAL NOT NULL,
    last REAL NOT NULL,
    sets INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (lang, paradigm)
);
"""


@dataclass(frozen=True)
class Paradigm:
    key: str  # "present", "cases", "weak"...
    pos: str
    name: str  # the grammar point, as Progress lists it
    mistake: str  # mistake-log type
    level: str = "A1"  # when the plan starts suggesting it


PARADIGMS: dict[str, tuple[Paradigm, ...]] = {
    "de": (
        Paradigm("present", "verb", "Present tense", "verb_form", "A0"),
        Paradigm("perfect", "verb", "Perfect tense (Perfekt)", "verb_form", "A1"),
        Paradigm("preterite", "verb", "Simple past (Präteritum)", "verb_form", "A2"),
        Paradigm("imperative", "verb", "Imperative", "verb_form", "A2"),
        Paradigm("cases", "noun", "Noun cases and plurals", "case", "A1"),
        Paradigm("weak", "adj", "Adjective endings after der/die/das", "agreement", "A2"),
        Paradigm("mixed", "adj", "Adjective endings after ein/kein/mein", "agreement", "A2"),
        Paradigm("strong", "adj", "Adjective endings without an article", "agreement", "B1"),
    ),
    "fr": (
        Paradigm("present", "verb", "Present tense (présent)", "verb_form", "A0"),
        Paradigm("passe_compose", "verb", "Passé composé", "verb_form", "A1"),
        Paradigm("imperfect", "verb", "Imperfect (imparfait)", "verb_form", "A2"),
        Paradigm("future", "verb", "Future (futur simple)", "verb_form", "A2"),
        Paradigm("conditional", "verb", "Conditional (conditionnel)", "verb_form", "B1"),
        Paradigm("subjunctive", "verb", "Subjunctive (subjonctif)", "verb_form", "B1"),
        Paradigm("agreement", "adj", "Adjective agreement", "agreement", "A1"),
        Paradigm("plural", "noun", "Irregular plurals", "case", "A2"),
    ),
    "pl": (
        Paradigm("present", "verb", "Present tense (and perfective future)", "verb_form", "A0"),
        Paradigm("past", "verb", "Past tense", "verb_form", "A1"),
        Paradigm("cases", "noun", "Noun cases", "case", "A1"),
        Paradigm("adj_cases", "adj", "Adjective cases", "agreement", "A2"),
    ),
    "nl": (
        Paradigm("present", "verb", "Present tense", "verb_form", "A0"),
        Paradigm("past", "verb", "Simple past (strong and weak verbs)", "verb_form", "A1"),
        Paradigm("participle", "verb", "Past participle", "verb_form", "A1"),
        Paradigm("plural", "noun", "Plurals and diminutives", "case", "A1"),
        Paradigm("degrees", "adj", "Adjective endings and comparison", "agreement", "A2"),
    ),
    "ja": (
        Paradigm("polite", "verb", "Polite verb forms (ます)", "verb_form", "A0"),
        Paradigm("plain", "verb", "Plain verb forms (ない・た)", "verb_form", "A1"),
        Paradigm("te", "verb", "The て-form", "verb_form", "A1"),
        Paradigm("i_adj", "adj", "い-adjective forms", "agreement", "A1"),
    ),
}

# The table in the data file each paradigm reads (most share the paradigm's key).
TABLE = {("pl", "adj_cases"): "cases"}

PRONOUNS = {
    "de": {"1s": "ich", "2s": "du", "3s": "er/sie/es", "1p": "wir", "2p": "ihr", "3p": "sie"},
    "fr": {"1s": "je", "2s": "tu", "3s": "il/elle", "1p": "nous", "2p": "vous", "3p": "ils/elles"},
    "pl": {"1s": "ja", "2s": "ty", "3s": "on/ona", "1p": "my", "2p": "wy", "3p": "oni/one"},
    "nl": {"1s": "ik", "2s": "jij", "3s": "hij/zij", "1p": "wij"},
}
PERSON_ORDER = ("1s", "2s", "3s", "1p", "2p", "3p")
CASE_NAMES = {
    "nom": "nominative", "gen": "genitive", "dat": "dative", "acc": "accusative",
    "ins": "instrumental", "loc": "locative", "voc": "vocative",
}  # fmt: skip
GENDER_NAMES = {
    "m": "masculine", "man": "masculine animate", "f": "feminine", "n": "neuter",
    "p": "plural", "pv": "plural (men)",
}  # fmt: skip
DE_DEFINITE = {
    "nom": {"m": "der", "f": "die", "n": "das", "p": "die"},
    "gen": {"m": "des", "f": "der", "n": "des", "p": "der"},
    "dat": {"m": "dem", "f": "der", "n": "dem", "p": "den"},
    "acc": {"m": "den", "f": "die", "n": "das", "p": "die"},
}
DE_INDEFINITE = {
    "nom": {"m": "ein", "f": "eine", "n": "ein", "p": "keine"},
    "gen": {"m": "eines", "f": "einer", "n": "eines", "p": "keiner"},
    "dat": {"m": "einem", "f": "einer", "n": "einem", "p": "keinen"},
    "acc": {"m": "einen", "f": "eine", "n": "ein", "p": "keine"},
}
# A small frame for each Polish case, so the case is used, not just named.
PL_FRAME = {
    "nom": "to jest / to są ___", "gen": "nie ma ___", "dat": "dzięki ___", "acc": "widzę ___",
    "ins": "z ___", "loc": "o ___", "voc": "___!",
}  # fmt: skip
FR_AUX = {
    "avoir": {"1s": "ai", "2s": "as", "3s": "a", "1p": "avons", "2p": "avez", "3p": "ont"},
    "être": {"1s": "suis", "2s": "es", "3s": "est", "1p": "sommes", "2p": "êtes", "3p": "sont"},
}
VOWELS = "aeéèêiîoôuûhy"


# ---------- data ----------


@cache
def tables(code: str) -> dict[str, dict]:
    path = DATA / f"{code}.json.gz"
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def paradigm(code: str, key: str) -> Paradigm:
    for item in PARADIGMS.get(code, ()):
        if item.key == key:
            return item
    raise ValueError(f"No forms practice called {key!r} for this language.")


def cells(code: str, word: str, para: Paradigm) -> dict[str, list[str]]:
    """The cells a learner can be asked for: cell -> accepted answers (first = the form)."""
    entry = tables(code).get(word)
    if not entry or entry.get("pos") != para.pos:
        return {}
    if code == "ja":
        return japanese_cells(word, entry, para.key)
    if code == "fr" and para.key == "passe_compose":
        participle = (entry.get("tables", {}).get("participle") or {}).get("past")
        if not participle:
            return {}
        aux = entry.get("aux", "avoir")
        out = {}
        for cell, form in FR_AUX[aux].items():
            endings = [""]
            if aux == "être":  # agrees with the subject; "vous" can be one person or several
                endings = {"s": ["", "e"], "p": ["s", "es"]}[cell[-1]]
                if cell == "2p":
                    endings = ["s", "es", "", "e"]
            # "mort", "né", "venu": a past participle ending in s ("mis") adds no second one.
            pasts = dict.fromkeys(
                participle[0] + (e[1:] if e == "s" and participle[0].endswith("s") else e)
                for e in endings
            )
            out[cell] = [f"{form} {past}" for past in pasts]
        return out
    found = (entry.get("tables") or {}).get(TABLE.get((code, para.key), para.key)) or {}
    if code == "pl" and para.key == "cases":
        return {c: v for c, v in found.items() if not c.startswith("voc")}
    if code == "pl" and para.key == "adj_cases":
        return {c: v for c, v in found.items() if not c.startswith("voc")}
    return dict(found)


def has(code: str, word: str, para: Paradigm) -> bool:
    return bool(cells(code, word, para))


# ---------- Japanese ----------

GODAN = {  # ending -> (i-row, a-row, te, ta)
    "く": ("き", "か", "いて", "いた"),
    "ぐ": ("ぎ", "が", "いで", "いだ"),
    "す": ("し", "さ", "して", "した"),
    "つ": ("ち", "た", "って", "った"),
    "ぬ": ("に", "な", "んで", "んだ"),
    "ぶ": ("び", "ば", "んで", "んだ"),
    "む": ("み", "ま", "んで", "んだ"),
    "る": ("り", "ら", "って", "った"),
    "う": ("い", "わ", "って", "った"),
}
JA_FORMS = {
    "polite": ("masu", "masen", "mashita", "masen_deshita"),
    "plain": ("nai", "ta", "nakatta"),
    "te": ("te",),
    "i_adj": ("kunai", "katta", "kunakatta", "kute"),
}
JA_LABEL = {
    "masu": "polite present (〜ます)",
    "masen": "polite negative (〜ません)",
    "mashita": "polite past (〜ました)",
    "masen_deshita": "polite past negative (〜ませんでした)",
    "nai": "plain negative (〜ない)",
    "ta": "plain past (〜た)",
    "nakatta": "plain past negative (〜なかった)",
    "te": "て-form",
    "kunai": "negative (〜くない)",
    "katta": "past (〜かった)",
    "kunakatta": "past negative (〜くなかった)",
    "kute": "て-form (〜くて)",
}


def conjugate(reading: str, kind: str, form: str) -> str:
    """One form of a Japanese verb or i-adjective, in kana."""
    if kind == "i":
        stem = "よ" if reading in ("いい", "よい") else reading[:-1]
        return (
            stem
            + {"kunai": "くない", "katta": "かった", "kunakatta": "くなかった", "kute": "くて"}[
                form
            ]
        )
    if kind == "suru":
        stem, neg, te, ta = (
            reading[:-2] + "し",
            reading[:-2] + "し",
            reading[:-2] + "して",
            reading[:-2] + "した",
        )
    elif kind == "kuru":
        stem, neg, te, ta = "き", "こ", "きて", "きた"
    elif kind == "ichidan":
        base = reading[:-1]
        stem, neg, te, ta = base, base, base + "て", base + "た"
    else:
        base, end = reading[:-1], reading[-1]
        i_row, a_row, te_end, ta_end = GODAN[end]
        stem, neg, te, ta = base + i_row, base + a_row, base + te_end, base + ta_end
        if kind == "iku":
            te, ta = base + "って", base + "った"
    if form == "nai" and reading == "ある":
        return "ない"
    if form == "nakatta" and reading == "ある":
        return "なかった"
    return {
        "masu": stem + "ます",
        "masen": stem + "ません",
        "mashita": stem + "ました",
        "masen_deshita": stem + "ませんでした",
        "nai": neg + "ない",
        "nakatta": neg + "なかった",
        "te": te,
        "ta": ta,
    }[form]


def _with_kanji(word: str, reading: str, kana: str) -> str:
    """Put a kana form back on the word's kanji: 書く/かく + かきます -> 書きます."""
    if word == reading:
        return kana
    shared = 0
    while shared < min(len(word), len(reading)) and word[-1 - shared] == reading[-1 - shared]:
        shared += 1
    head = len(reading) - shared
    if shared == 0 or not kana.startswith(reading[:head]):
        return kana
    return word[: len(word) - shared] + kana[head:]


def japanese_cells(word: str, entry: dict, key: str) -> dict[str, list[str]]:
    kind, reading = entry.get("class"), entry.get("reading")
    if not kind or not reading:
        return {}
    if (key == "i_adj") != (kind == "i"):
        return {}
    out = {}
    for form in JA_FORMS[key]:
        kana = conjugate(reading, kind, form)
        written = _with_kanji(word, reading, kana)
        out[form] = [written] + ([kana] if kana != written else [])
    return out


# ---------- prompts ----------


def prompt(code: str, para: Paradigm, cell: str, word: str, gender: str | None) -> dict:
    """What the learner sees around the gap: ``before ___ after`` and a short label."""
    before, after, label = "", "", ""
    if para.pos == "verb" and code != "ja":
        if code == "pl" and para.key == "past":
            person_cell, gender_key = cell.split(".")
            before = PRONOUNS["pl"][person_cell]
            label = (
                "past · "
                + {
                    "m": "man",
                    "f": "woman",
                    "n": "thing",
                    "v": "men / mixed",
                    "nv": "women / things",
                }[gender_key]
            )
            return {"before": before, "after": after, "label": label}
        if para.key in ("participle",):
            return {"before": "", "after": "", "label": "past participle"}
        if para.key == "imperative":
            return {"before": "", "after": "!", "label": "command · " + PRONOUNS["de"][cell]}
        pronoun = PRONOUNS[code].get(cell, cell)
        if code == "fr":
            if para.key == "subjunctive":
                pronoun = "que " + pronoun
            if cell == "1s" and para.key != "subjunctive":
                pronoun = "je / j'"
        before = pronoun
        names = {
            "present": "present", "perfect": "perfect", "preterite": "simple past",
            "passe_compose": "passé composé", "imperfect": "imparfait", "future": "futur",
            "conditional": "conditionnel", "subjunctive": "subjonctif", "past": "past",
        }  # fmt: skip
        label = names.get(para.key, para.key)
        if (
            code == "pl"
            and para.key == "present"
            and (tables("pl").get(word) or {}).get("perfective")
        ):
            label = "future (perfective verb)"
        return {"before": before, "after": after, "label": label}
    if code == "ja":
        return {"before": "", "after": "", "label": JA_LABEL[cell]}
    if code == "de" and para.key == "cases":
        case, number = cell.split(".")
        slot = "p" if number == "p" else (gender or "")
        article = DE_DEFINITE[case].get(slot, "")
        return {
            "before": article,
            "after": "",
            "label": f"{CASE_NAMES[case]} {'plural' if number == 'p' else 'singular'}",
        }
    if code == "de" and para.pos == "adj":
        case, slot = cell.split(".")
        article = (
            {"weak": DE_DEFINITE, "mixed": DE_INDEFINITE}.get(para.key, {})
            .get(case, {})
            .get(slot, "")
        )
        return {
            "before": article,
            "after": "…",
            "label": f"{CASE_NAMES[case]} · {GENDER_NAMES[slot]}",
        }
    if code == "pl" and para.key == "cases":
        case, number = cell.split(".")
        before, _, after = PL_FRAME[case].partition("___")
        return {
            "before": before.strip(),
            "after": after.strip(),
            "label": f"{CASE_NAMES[case]} {'plural' if number == 'p' else 'singular'}",
        }
    if code == "pl" and para.key == "adj_cases":
        case, slot = cell.split(".")
        return {"before": "", "after": "", "label": f"{CASE_NAMES[case]} · {GENDER_NAMES[slot]}"}
    if code == "fr" and para.key == "agreement":
        gender_key, number = cell.split(".")
        article = {"m.s": "un", "f.s": "une", "m.p": "des", "f.p": "des"}[cell]
        return {
            "before": article + " …",
            "after": "",
            "label": f"{'feminine' if gender_key == 'f' else 'masculine'} {'plural' if number == 'p' else 'singular'}",
        }
    if code == "fr" and para.key == "plural":
        return {"before": "les", "after": "", "label": "plural"}
    if code == "nl" and para.key == "plural":
        if cell == "dim":
            return {"before": "het", "after": "", "label": "diminutive (a small one)"}
        return {"before": "de", "after": "", "label": "plural"}
    if code == "nl" and para.key == "degrees":
        return {
            "infl": {"before": "een", "after": "man", "label": "before a noun"},
            "comp": {"before": "", "after": "dan …", "label": "comparative"},
            "sup": {"before": "het", "after": "", "label": "superlative"},
        }[cell]
    return {"before": before, "after": after, "label": cell}


# ---------- choosing words ----------


def _learner_words(store: LanguageStore, code: str) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word, l.rank, l.pos, l.data, c.status FROM shown_words l JOIN cards c ON c.lexeme_id=l.id "
            "WHERE l.lang=? AND c.status IN ('learning','known') ORDER BY l.rank",
            (code,),
        ).fetchall()
    return [dict(r) for r in rows]


def _common_words(store: LanguageStore, code: str, limit_rank: int) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT word, rank, pos, data FROM shown_words WHERE lang=? AND rank<=? ORDER BY rank",
            (code, limit_rank),
        ).fetchall()
    return [dict(r) for r in rows]


def _gloss(data: str | None) -> str:
    try:
        glosses = json.loads(data or "{}").get("glosses") or []
    except json.JSONDecodeError:
        return ""
    return str(glosses[0].get("text", "")) if glosses else ""


def _gender(data: str | None) -> str | None:
    try:
        value = json.loads(data or "{}").get("gender")
    except json.JSONDecodeError:
        return None
    return {"masculine": "m", "feminine": "f", "neuter": "n", "m": "m", "f": "f", "n": "n"}.get(
        value or ""
    )


def overview(store: LanguageStore, code: str) -> dict:
    """Each paradigm with how many of the learner's words it can drill and the best score."""
    if code not in PARADIGMS:
        return {"paradigms": []}
    ensure_schema(store)
    level = store.profile(code).get("level", "A1")
    mine = _learner_words(store, code)
    scores = _scores(store, code)
    out = []
    for para in PARADIGMS[code]:
        own = sum(1 for w in mine if w["pos"] == para.pos and has(code, w["word"], para))
        score = scores.get(para.key)
        out.append(
            {
                "key": para.key,
                "name": para.name,
                "pos": para.pos,
                "level": para.level,
                "suggested": _level_index(level) >= _level_index(para.level),
                "own_words": own,
                "best": score["best"] if score else None,
                "last": score["last"] if score else None,
                "sets": score["sets"] if score else 0,
            }
        )
    return {"paradigms": out}


def _level_index(level: str) -> int:
    order = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")
    return order.index(level) if level in order else 1


def lesson_words(store: LanguageStore, code: str, para: Paradigm) -> list[str]:
    """The model words to teach before the next set; empty once the paradigm is learned.

    Each lesson takes the next few words, and every word is taught before lessons stop.
    """
    ensure_schema(store)
    _tip, words = FORM_LESSONS.get(code, {}).get(para.key, ("", ()))
    words = [w for w in words if has(code, w, para)]
    if not words:
        return []
    per = max(1, LESSON_CELLS // max(len(cells(code, w, para)) for w in words))
    groups = [words[i : i + per] for i in range(0, len(words), per)]
    score = _scores(store, code).get(para.key)
    if score and score["last"] >= LEARNED and score["sets"] >= len(groups):
        return []
    return groups[(score["sets"] if score else 0) % len(groups)]


def _rows(code: str, word: str, para: Paradigm, gender: str | None = None) -> list[dict]:
    return [
        {"cell": cell, "forms": forms, **prompt(code, para, cell, word, gender)}
        for cell, forms in sorted(
            cells(code, word, para).items(), key=lambda kv: _cell_order(kv[0])
        )
    ]


def make_set(
    store: LanguageStore,
    code: str,
    key: str,
    *,
    word: str | None = None,
    size: int = SET_SIZE,
    rng: random.Random | None = None,
) -> dict:
    """A set of gaps from one paradigm. With ``word``, every gap is a form of that word.

    Until the paradigm is learned, the set comes with a ``lesson`` (the pattern and a few
    words' tables) and asks only for forms that lesson shows.
    """
    para = paradigm(code, key)
    rng = rng or random.Random()
    store.ensure_seeded(code)
    lesson = None
    if word:
        entry = store.lexeme(lexeme_id(code, word))
        if not entry or not has(code, word, para):
            raise ValueError("That word has no such table.")
        pool = [{"word": word, "rank": entry.get("rank", 0), "data": json.dumps(entry)}]
    elif taught := lesson_words(store, code, para):
        pool = [
            {"word": w, "data": json.dumps(store.lexeme(lexeme_id(code, w)) or {})} for w in taught
        ]
        lesson = {
            "tip": FORM_LESSONS[code][para.key][0],
            "words": [
                {
                    "word": w["word"],
                    "gloss": _gloss(w["data"]),
                    "rows": _rows(code, w["word"], para, _gender(w["data"])),
                }
                for w in pool
            ],
        }
    else:
        level = store.profile(code).get("level", "A1")
        own = [
            w
            for w in _learner_words(store, code)
            if w["pos"] == para.pos and has(code, w["word"], para)
        ]
        rng.shuffle(own)
        pool = own[:size]
        if len(pool) < size:
            have = {w["word"] for w in pool}
            common = [
                w
                for w in _common_words(store, code, LEVEL_RANK.get(level, 1200))
                if w["pos"] == para.pos and w["word"] not in have and has(code, w["word"], para)
            ]
            # The most common first, with a little shuffle so sets differ.
            common = common[: max(size * 3, 30)]
            rng.shuffle(common)
            pool += common[: size - len(pool)]
    if not pool:
        raise ValueError("No words to practise this with yet.")
    items, used = [], set()
    turn = 0
    while len(items) < size and pool:
        row = pool[turn % len(pool)]
        available = cells(code, row["word"], para)
        options = [c for c in available if (row["word"], c) not in used]
        if not options:  # every form of this word is in the set already
            pool.remove(row)
            continue
        turn += 1
        cell = rng.choice(sorted(options))
        used.add((row["word"], cell))
        items.append(
            {
                "word": row["word"],
                "gloss": _gloss(row.get("data")),
                "cell": cell,
                "answers": available[cell],  # for instant feedback; the check grades again
                **prompt(code, para, cell, row["word"], _gender(row.get("data"))),
            }
        )
    return {"paradigm": para.key, "name": para.name, "items": items, "lesson": lesson}


def table(code: str, word: str) -> list[dict]:
    """Every table there is for a word, for the "show the whole table" view."""
    known = tables(code)
    if word not in known:  # "haus" finds "Haus"
        word = next((w for w in known if w.casefold() == word.strip().casefold()), word)
    out = []
    for para in PARADIGMS.get(code, ()):
        if rows := _rows(code, word, para):
            out.append({"paradigm": para.key, "name": para.name, "rows": rows})
    return out


def _cell_order(cell: str) -> tuple:
    head = cell.split(".")[0]
    if head in PERSON_ORDER:
        return (0, PERSON_ORDER.index(head), 0, cell)
    cases = list(CASE_NAMES)
    if head in cases:
        tail = cell.split(".")[1]
        slots = ["s", *GENDER_NAMES]
        return (1, cases.index(head), slots.index(tail) if tail in slots else 9, cell)
    return (2, 0, 0, cell)


# ---------- grading ----------


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").strip().split()).casefold()


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def grade(given: str, accepted: list[str]) -> dict:
    said = normalize(given)
    for form in accepted:
        if said == normalize(form):
            return {"correct": True, "close": False}
    close = any(_strip_accents(said) == _strip_accents(normalize(f)) for f in accepted)
    return {"correct": False, "close": close}


def check(store: LanguageStore, code: str, key: str, answers: list[dict]) -> dict:
    """Grade a finished set: log it, put mistakes in the log, keep the paradigm's best score."""
    para = paradigm(code, key)
    results = []
    issues = []
    for answer in answers:
        word = str(answer.get("word") or "")
        cell = str(answer.get("cell") or "")
        given = str(answer.get("given") or "")
        accepted = cells(code, word, para).get(cell)
        if not accepted:
            continue
        verdict = grade(given, accepted)
        results.append(
            {"word": word, "cell": cell, "given": given, "answer": accepted[0], **verdict}
        )
        if not verdict["correct"]:
            label = prompt(code, para, cell, word, None)["label"]
            issues.append(
                (
                    word,
                    {
                        "type": para.mistake,
                        "wrong": given or "—",
                        "right": accepted[0],
                        "why": f"{word}: {label} ({para.name})"
                        + (" — check the accents" if verdict["close"] else ""),
                    },
                )
            )
    if not results:
        raise ValueError("No answers to check.")
    right = sum(1 for r in results if r["correct"])
    score = right / len(results)
    for word, issue in issues:  # one log row per mistake, tied to its word
        store.log_practice(
            code,
            lexeme_id(code, word),
            SOURCE,
            issue["wrong"],
            {"correct": False, "issues": [issue], "paradigm": key},
        )
    if right:
        store.log_practice(
            code, None, SOURCE, f"{para.name}: {right} right", {"correct": True, "paradigm": key}
        )
    saved = _save_score(store, code, key, score)
    return {"results": results, "right": right, "total": len(results), "score": score, **saved}


# ---------- scores ----------


def ensure_schema(store: LanguageStore) -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def _scores(store: LanguageStore, code: str) -> dict[str, dict]:
    ensure_schema(store)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT paradigm, best, last, sets FROM form_scores WHERE lang=?", (code,)
        ).fetchall()
    return {r["paradigm"]: dict(r) for r in rows}


def _save_score(store: LanguageStore, code: str, key: str, score: float) -> dict:
    ensure_schema(store)
    now = datetime.now(UTC).isoformat()
    with store.connect() as conn:
        old = conn.execute(
            "SELECT best, sets FROM form_scores WHERE lang=? AND paradigm=?", (code, key)
        ).fetchone()
        best = max(score, old["best"]) if old else score
        sets = (old["sets"] if old else 0) + 1
        conn.execute(
            "INSERT OR REPLACE INTO form_scores(lang, paradigm, best, last, sets, updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (code, key, best, score, sets, now),
        )
    return {"best": best, "sets": sets, "new_best": not old or score > old["best"]}


def point_scores(conn, code: str) -> list[tuple[str, float]]:
    """(grammar point, best score) per practised paradigm, for Progress."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='form_scores'"
    ).fetchone()
    if not exists:
        return []
    names = {p.key: p.name for p in PARADIGMS.get(code, ())}
    rows = conn.execute("SELECT paradigm, best FROM form_scores WHERE lang=?", (code,)).fetchall()
    return [(names[r["paradigm"]], r["best"]) for r in rows if r["paradigm"] in names]
