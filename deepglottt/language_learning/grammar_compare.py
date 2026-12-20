"""Grammar compared across your languages (v1.3).

A lesson's grammar points are matched to a few topics (cases, gender, articles, word order,
aspect, the polite "you", yes/no questions). For each, the facts for the lesson's language and for
the other languages the learner speaks or studies come from ``data/wals_facts.json`` (WALS, see
scripts/build_wals_facts.py). Claude writes a short note from those facts only; without Claude
the note is built from the facts directly, so it is never guessed by a local model.
"""

from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

from deepglottt.language_learning.mixups import name, other_languages
from deepglottt.language_learning.store import LanguageStore

FACTS_PATH = Path(__file__).with_name("data") / "wals_facts.json"
MAX_TOPICS = 3

TOPIC_PATTERNS = {
    "case": r"\bcases?\b|nominative|accusative|dative|genitive|instrumental|locative|vocative"
    r"|akkusativ|dativ|genitiv|narzędnik|biernik|dopełniacz|miejscownik|celownik|wołacz|particles? (が|を|に|は)",
    "gender": r"\bgenders?\b|masculine|feminine|neuter|\bde\b ?(/|or|and) ?\bhet\b|\bder, die,? (und|and|or) das\b",
    "articles": r"\barticles?\b|\bkein(e|en)?\b|\bpartitive\b|\bun(e)?\b ?/ ?\ble\b",
    "word_order": r"word order|verb (in )?(second|first|final|last)|(second|final|end) position"
    r"|position of the verb|verb position|sentence bracket|satzklammer|inversion|subordinate clause|\bv2\b",
    "aspect": r"\baspects?\b|perfective|imperfective|dokonany|niedokonany|imparfait|passé composé",
    "polite_you": r"(formal|informal|polite)( and (formal|informal))? (address|you|pronouns?)"
    r"|\bdu\b.{0,12}\bsie\b|\bsie\b.{0,14}\bdu\b|\bsie\b \(formal\)|\btu\b.{0,12}\bvous\b|\bpan\b ?/ ?\bpani\b|\bjij\b.{0,12}\bu\b|敬語|keigo",
    "yes_no_questions": r"yes/no|yes-no|ja-?/ ?nein|ja/nein|\bczy\b|est-ce que|polar question|question particle|\bか\b",
}
COMPILED = {topic: re.compile(pattern, re.IGNORECASE) for topic, pattern in TOPIC_PATTERNS.items()}
# "Possessive article" (mein) or "article words" aren't about "the" and "a".
NOT_ARTICLES = re.compile(
    r"(possessive|demonstrative|interrogative|negative|welch-)\s+articles?|article words?"
    r"|articles? used as pronouns",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def facts() -> dict:
    return json.loads(FACTS_PATH.read_text(encoding="utf-8"))


def topics_for(grammar: list[dict]) -> list[str]:
    """Topics a lesson's grammar points touch, most mentioned first (at most MAX_TOPICS)."""
    hits: dict[str, int] = {}
    for position, item in enumerate(grammar):
        # Only the point's name: explanations mention genders and cases in passing.
        text = NOT_ARTICLES.sub(" ", str(item.get("point") or ""))
        for topic, pattern in COMPILED.items():
            if pattern.search(text):
                hits.setdefault(topic, 0)
                hits[topic] += 10 - min(position, 9)  # earlier points weigh a little more
    return sorted(hits, key=lambda t: (-hits[t], list(COMPILED).index(t)))[:MAX_TOPICS]


def comparison(code: str, others: list[str], topics: list[str]) -> list[dict]:
    """Per topic: this language's fact and the other languages' facts, where known."""
    data = facts()
    own = data["languages"].get(code, {})
    out = []
    for topic in topics:
        if topic not in own:
            continue
        rows = [
            {"lang": other, "name": name(other), "label": data["languages"][other][topic]["label"]}
            for other in others
            if topic in data["languages"].get(other, {})
        ]
        if rows:
            out.append(
                {
                    "topic": topic,
                    "label": data["topics"][topic],
                    "lang": code,
                    "name": name(code),
                    "value": own[topic]["label"],
                    "others": rows,
                }
            )
    return out


def facts_note(rows: list[dict]) -> str:
    """The note from the facts alone: languages with the same value are grouped."""
    lines = []
    for row in rows:
        same = [o["name"] for o in row["others"] if o["label"] == row["value"]]
        groups: dict[str, list[str]] = {}
        for other in row["others"]:
            if other["label"] != row["value"]:
                groups.setdefault(other["label"], []).append(other["name"])
        line = f"{row['label']}: {row['name']} has {row['value']}"
        if same:
            line += f", like {join(same)}"
        line += "."
        if groups:
            line += " " + " ".join(f"{join(names)}: {label}." for label, names in groups.items())
        lines.append(line)
    return "\n".join(lines)


def join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def note_prompt(rows: list[dict], grammar: list[dict], fluent: list[str]) -> tuple[str, str]:
    system = (
        "You write one short note for a language learner comparing a grammar point across the "
        "languages they know. Use ONLY the facts given; never add a fact, example or rule that "
        "isn't in them. Plain English, at most 3 sentences, no lists, no headings."
    )
    points = "; ".join(str(g.get("point") or "") for g in grammar[:6])
    known = ", ".join(name(c) for c in fluent)
    prompt = (
        f"The lesson teaches: {points}\n"
        f"The learner speaks {known} fluently.\n"
        "Facts (from WALS):\n"
        + "\n".join(
            f"- {row['label']}: {row['name']}: {row['value']}; "
            + "; ".join(f"{o['name']}: {o['label']}" for o in row["others"])
            for row in rows
        )
        + "\nWrite the note: what is the same as in a language they know, and what is new. "
        'Start with the most useful comparison, e.g. "Like Polish, German has cases, but only '
        'four."'
    )
    return system, prompt


def cache_key(rows: list[dict]) -> str:
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


async def lesson_comparison(store: LanguageStore, lesson: dict, code: str) -> dict:
    """The comparison for a lesson: facts per topic and a note (Claude's, cached, or the facts')."""
    from deepglottt.language_learning.tutor import claude_complete

    data = dict(lesson.get("data") or {})
    grammar = data.get("grammar") or []
    rows = comparison(code, other_languages(store, code), topics_for(grammar))
    if not rows:
        return {"topics": [], "note": None, "source": None}
    key = cache_key(rows)
    cached = data.get("comparison") or {}
    if cached.get("key") == key and cached.get("note"):
        return {"topics": rows, "note": cached["note"], "source": "claude"}
    fluent = store.learner().get("fluent") or ["en"]
    reply = await claude_complete(*note_prompt(rows, grammar, fluent))
    note = clean_note(reply) if reply else None
    if note:
        data["comparison"] = {"key": key, "note": note}
        store.update_lesson(lesson["id"], data=data)
        return {"topics": rows, "note": note, "source": "claude"}
    return {"topics": rows, "note": facts_note(rows), "source": "facts"}


def clean_note(text: str) -> str | None:
    text = re.sub(r"^\s*(note|here'?s? (the|a) note)\s*:\s*", "", text.strip(), flags=re.IGNORECASE)
    text = text.strip().strip('"').strip()
    return text[:700] or None
