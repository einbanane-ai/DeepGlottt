"""The AI tutor's lean prompts (v0.4).

Every prompt here stays a few hundred tokens: learner profile + the word's own
dictionary data + a narrow task. DeepGlottt's general agent sends 6–16k tokens a
turn, which takes a minute or more on local hardware (see DEEPGLOTTT.md, Local AI);
these return in seconds.

Quick calls (explain a word) run on the task model (the Pi); judgement calls
(sentence feedback, conversation) run on the main model (the Mac when its app is
open, the Pi otherwise).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json
import logging
import os
import re
from typing import Any

import httpx

from deepglottt.language_learning.languages import LANGUAGES, require_language
from deepglottt.language_learning.store import LanguageStore

logger = logging.getLogger(__name__)

LANGUAGE_GUIDANCE = {
    "de": (
        "For nouns: gender with the article, plural form, and one case pitfall. For verbs: "
        "separable prefix, Perfekt auxiliary (haben/sein) and the participle. For prepositions: "
        "which case they take."
    ),
    "fr": (
        "For nouns: gender (and whether the article elides to l'). For verbs: conjugation group, "
        "irregular forms worth knowing, auxiliary in passé composé (avoir/être). Note pronunciation "
        "traps (silent letters, liaison)."
    ),
    "pl": (
        "For nouns: gender and the most useful case forms (genitive, locative, instrumental). For "
        "verbs: aspect pair (imperfective/perfective) and the 1st-person singular present. Mention "
        "pronunciation of tricky letters (ł, ę, ą, cz, sz, rz)."
    ),
    "nl": (
        "For nouns: de or het, the plural and the diminutive. For verbs: separable prefix, perfect "
        "auxiliary (hebben/zijn) and the past participle, strong or weak. Note spelling changes "
        "between open and closed syllables (maken/maakt) and the sounds g, ui, ij and eu."
    ),
    "ja": (
        "Give the reading in hiragana and romaji. For kanji words: the meaning of each kanji. For "
        "verbs: group (ichidan/godan) and the masu form. Note politeness or register if it matters."
    ),
}

KIND_PHRASES = {
    "false_friend": "false friend",
    "borrowed": "borrowed from",
    "cognate": "related English word",
    "shared": "related word in another language the learner studies",
    "root": "ancestor",
    "look_alike": "unrelated look-alike",
}


# ---------- Claude (accuracy tier) ----------
# DeepGlottt.app on the Mac runs apps/mac/claude_bridge.py while it's open: one
# tool-free `claude -p` per request on the Mac's Claude Code login (subscription,
# not API credits). Grammar facts must be right, so explanations and sentence checks
# try Claude first and fall back to the local models.


def claude_bridge_url() -> str | None:
    return os.environ.get("DEEPGLOTTT_CLAUDE_BRIDGE") or None


def claude_bridge_online() -> bool:
    url = claude_bridge_url()
    if not url:
        return False
    try:
        return httpx.get(url.rstrip("/") + "/health", timeout=1.5).is_success
    except httpx.HTTPError:
        return False


async def claude_complete(system: str, prompt: str, model: str = "haiku") -> str | None:
    """The accurate tier's answer, or None (the caller falls back or does without).

    Follows the learner's AI tutor choice (ai_choice): Claude through the Mac bridge when it's
    allowed and up, else the model from Settings → Models when it's capable enough for hard
    tasks (a cloud model, or one the learner vouched for). ``model`` picks Claude's size, and
    for the learner's model how long an answer may be.
    """
    from deepglottt.language_learning import ai_choice
    from deepglottt.language_learning.store import get_language_store

    store = get_language_store()
    mode = ai_choice.settings(store)["mode"]
    if mode == "off":
        return None
    if mode == "auto":
        text = await _bridge_complete(system, prompt, model)
        if text:
            return text
    if await asyncio.to_thread(ai_choice.model_does_hard_tasks, store):
        return await _model_complete(system, prompt, model)
    return None


async def _model_complete(system: str, prompt: str, model: str) -> str | None:
    from deepglottt.services.llm import complete

    try:
        text = await complete(
            prompt=prompt,
            system_prompt=system,
            temperature=0.2,
            max_tokens=4000 if model == "sonnet" else 1500,
            max_retries=1,
        )
    except Exception:
        logger.warning("The tutor model could not answer", exc_info=True)
        return None
    return str(text or "").strip() or None


async def _bridge_complete(system: str, prompt: str, model: str) -> str | None:
    url = claude_bridge_url()
    if not url:
        return None
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=2.0)) as client:
            response = await client.post(
                url.rstrip("/") + "/v1/complete",
                json={"system": system, "prompt": prompt, "model": model},
            )
        if response.is_success:
            text = str(response.json().get("text") or "").strip()
            return text or None
    except (httpx.HTTPError, ValueError):
        pass
    return None


def learner_summary(store: LanguageStore) -> str:
    from deepglottt.language_learning.onboarding import FLUENT_CHOICES

    fluent = store.learner().get("fluent") or ["en"]
    parts = [f"{FLUENT_CHOICES.get(code, code)} (fluent)" for code in fluent]
    for profile in store.profiles():
        if not profile["active"]:
            continue
        lang = LANGUAGES[profile["lang"]]
        mode = "refreshing" if profile["mode"] == "reactivation" else "beginner"
        test = (store.learner().get("placement") or {}).get(profile["lang"]) or {}
        vocab, grammar = test.get("vocabulary_level"), test.get("grammar_level")
        detail = (
            f", vocabulary {vocab}, grammar {grammar}"
            if vocab and grammar and vocab != grammar
            else ""
        )
        rated = (store.learner().get("skills") or {}).get(profile["lang"]) or {}
        for rating in ("strong", "weak"):
            names = [skill for skill, value in rated.items() if value == rating]
            if names:
                detail += f"; {rating}: {', '.join(names)}"
        parts.append(f"{lang.name} {profile['level']} ({mode}{detail})")
    return "; ".join(parts)


def word_brief(word: dict) -> str:
    """The word's dictionary entry, compact. The model must treat it as ground truth."""
    lines = [f"Word: {word['word']}"]
    if word.get("reading") and word["reading"] != word["word"]:
        lines.append(
            f"Reading: {word['reading']}"
            + (f" ({word['romanization']})" if word.get("romanization") else "")
        )
    if word.get("gender"):
        lines.append(f"Gender: {word['gender']}")
    if word.get("parts_of_speech"):
        lines.append("Part of speech: " + ", ".join(word["parts_of_speech"]))
    lines.append("Meanings: " + "; ".join(g["text"] for g in word.get("glosses", [])[:4]))
    forms = [f"{f['form']} ({' '.join(f['tags'][:3])})" for f in word.get("forms", [])[:8]]
    if forms:
        lines.append("Forms: " + ", ".join(forms))
    for example in word.get("examples", [])[:1]:
        lines.append(f"Example: {example['text']} = {example['en']}")
    links = []
    for link in word.get("links", [])[:5]:
        detail = link.get("means") or link.get("gloss") or ""
        links.append(
            f"{KIND_PHRASES.get(link['kind'], link['kind'])}: {link['lang']} {link['term']}"
            + (f" ({detail})" if detail else "")
        )
    if links:
        lines.append("Connections: " + "; ".join(links))
    return "\n".join(lines)


def explain_prompt(store: LanguageStore, word: dict) -> tuple[str, str]:
    lang = require_language(word["lang"])
    system = (
        "You are a concise language tutor. Explain one word to a learner in English. "
        "Use the dictionary entry as ground truth; never contradict it or invent forms. "
        "Answer in 4 to 6 short Markdown bullet points, under 150 words, no heading, no preamble."
    )
    prompt = (
        f"Learner: {learner_summary(store)}.\n"
        f"Language of the word: {lang.name}.\n\n"
        f"{word_brief(word)}\n\n"
        f"Explain how to use this word. {LANGUAGE_GUIDANCE[word['lang']]} "
        "End with one memory hook that uses a connection to a language the learner knows, "
        "or a vivid image if there is none."
    )
    return system, prompt


async def explain_stream(store: LanguageStore, word: dict) -> AsyncIterator[str]:
    """Claude when allowed and the Mac bridge is up, else stream the learner's model; cache it."""
    from deepglottt.language_learning import ai_choice
    from deepglottt.services.llm import stream
    from deepglottt.services.model_selection.tasks import TaskKind, task_llm_scope

    system, prompt = explain_prompt(store, word)
    # Only Claude answers whole; the learner's own model streams, so words appear at once.
    auto = ai_choice.settings(store)["mode"] == "auto"
    text = await _bridge_complete(system, prompt, "haiku") if auto else None
    if text:
        store.save_note(word["id"], "explain", text, source="claude")
        yield text
        return
    parts: list[str] = []
    with task_llm_scope(TaskKind.LANGUAGE_EXPLAIN):
        async for chunk in stream(
            prompt=prompt, system_prompt=system, temperature=0.3, max_tokens=500, max_retries=1
        ):
            parts.append(chunk)
            yield chunk
    text = "".join(parts).strip()
    if text:
        store.save_note(word["id"], "explain", text, source="local")


# ---------- sentence practice ----------

FEEDBACK_KEYS = {"correct", "corrected", "issues", "note"}
ISSUE_TYPES = (
    "gender", "case", "agreement", "verb_form", "tense", "aspect", "word_order", "preposition",
    "article", "spelling", "word_choice", "particle", "politeness", "other",
)  # fmt: skip


def sentence_prompt(store: LanguageStore, word: dict, sentence: str) -> tuple[str, str]:
    lang = require_language(word["lang"])
    others = [LANGUAGES[p["lang"]].name for p in store.profiles() if p["lang"] != word["lang"]]
    system = (
        "You are a precise, encouraging language teacher. You check one sentence written by a "
        "learner and reply with JSON only, no other text."
    )
    prompt = (
        f"Learner: {learner_summary(store)}.\n"
        f"The learner practised the {lang.name} word below and wrote this {lang.name} sentence:\n"
        f"«{sentence}»\n\n{word_brief(word)}\n\n"
        "Return JSON with exactly these keys:\n"
        '{"correct": true|false, "corrected": "<the sentence fixed, natural, minimal changes>",\n'
        ' "issues": [{"type": "<one of: ' + ", ".join(ISSUE_TYPES) + '>", '
        '"wrong": "<the learner\'s words>", "right": "<the fix>", "why": "<one short English sentence>", '
        '"interference": "<English|' + "|".join(others) + '|none>"}],\n'
        ' "note": "<one short English sentence: praise, or a tip>"}\n'
        "Rules: if the sentence is correct and natural, issues is []. Only report real errors, "
        "not style preferences. Set interference to another language when the mistake copies its "
        "grammar, spelling or vocabulary (for example a French gender used on a German noun); "
        "otherwise none. Check that the target word is used correctly."
    )
    return system, prompt


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a model reply (tolerates code fences and chatter)."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    value = json.loads(text[start : index + 1])
                except ValueError:
                    return None
                return value if isinstance(value, dict) else None
    return None


def clean_feedback(data: dict[str, Any], sentence: str) -> dict[str, Any]:
    issues = []
    for issue in data.get("issues") or []:
        if not isinstance(issue, dict):
            continue
        kind = str(issue.get("type") or "other").strip().lower().replace(" ", "_")
        # Keep just the language name: models sometimes add a reason ("English (no gender)").
        named = re.match(r"[^\W\d_]+", str(issue.get("interference") or "none").strip())
        interference = named.group(0) if named else "none"
        issues.append(
            {
                "type": kind if kind in ISSUE_TYPES else "other",
                "wrong": str(issue.get("wrong") or "")[:200],
                "right": str(issue.get("right") or "")[:200],
                "why": str(issue.get("why") or "")[:400],
                "interference": None
                if interference.lower() in {"", "none", "null"}
                else interference[:20],
            }
        )
    corrected = str(data.get("corrected") or sentence)[:500]
    return {
        "correct": bool(data.get("correct")) and not issues,
        "corrected": corrected,
        "issues": issues[:8],
        "note": str(data.get("note") or "")[:400],
    }


async def check_sentence(store: LanguageStore, word: dict, sentence: str) -> dict[str, Any]:
    """Main model: grade a sentence, log its mistakes."""
    from deepglottt.services.llm import complete

    system, prompt = sentence_prompt(store, word, sentence)
    data = None
    claude_reply = await claude_complete(system, prompt)
    if claude_reply:
        data = parse_json_object(claude_reply)
    for attempt in range(0 if data is not None else 2):
        reply = await complete(
            prompt=prompt if attempt == 0 else prompt + "\n\nReply with the JSON object only.",
            system_prompt=system,
            temperature=0.2,
            max_tokens=900,
            max_retries=1,
            response_format={"type": "json_object"},
        )
        data = parse_json_object(reply)
        if data is not None:
            break
    if data is None:
        raise ValueError("The tutor's answer could not be read. Try again.")
    feedback = clean_feedback(data, sentence)
    store.log_practice(word["lang"], word["id"], "sentence", sentence, feedback)
    return feedback


# ---------- conversation practice ----------

TOPICS = {
    "daily": "everyday life and routines",
    "food": "food, cooking and eating out",
    "travel": "travel and getting around",
    "family": "family and friends",
    "hobbies": "hobbies and free time",
    "free": "whatever the learner wants to talk about",
}
# Role-play partners for Talk: someone with a job and a scene, who stays in character.
PERSONAS: dict[str, list[dict[str, str]]] = {
    "de": [
        {"id": "de-baker", "name": "Jonas", "role": "baker in Hamburg", "scene": "You are buying bread and asking about the cakes."},
        {"id": "de-landlady", "name": "Frau Keller", "role": "landlady in Munich", "scene": "You are viewing a flat you might rent."},
        {"id": "de-colleague", "name": "Lena", "role": "new colleague in Berlin", "scene": "A coffee break on your first day at work."},
        {"id": "de-doctor", "name": "Dr. Braun", "role": "family doctor", "scene": "You describe how you feel and get advice."},
    ],
    "fr": [
        {"id": "fr-waiter", "name": "Julien", "role": "waiter in a Paris bistro", "scene": "You order lunch and ask what he recommends."},
        {"id": "fr-market", "name": "Mireille", "role": "market seller in Lyon", "scene": "You buy fruit, cheese and ask about prices."},
        {"id": "fr-neighbour", "name": "Antoine", "role": "your new neighbour", "scene": "You meet on the stairs and get to know each other."},
        {"id": "fr-station", "name": "Sophie", "role": "ticket agent at Gare de Lyon", "scene": "You need a train ticket and have questions."},
    ],
    "pl": [
        {"id": "pl-cafe", "name": "Kasia", "role": "barista in Kraków", "scene": "You order a coffee and chat about the city."},
        {"id": "pl-grandma", "name": "Pani Zofia", "role": "a friend's grandmother", "scene": "She invites you for dinner and asks about your family."},
        {"id": "pl-taxi", "name": "Marek", "role": "taxi driver in Warsaw", "scene": "A ride across town; he likes to talk."},
        {"id": "pl-shop", "name": "Pan Tomasz", "role": "shopkeeper in Gdańsk", "scene": "You are buying groceries."},
    ],
    "nl": [
        {"id": "nl-bakery", "name": "Sanne", "role": "baker in Utrecht", "scene": "You are buying bread and asking what's fresh today."},
        {"id": "nl-bikes", "name": "Pieter", "role": "bike-rental owner in Amsterdam", "scene": "You rent a bike for the day and ask for a route."},
        {"id": "nl-neighbour", "name": "Mevrouw de Vries", "role": "your neighbour in Rotterdam", "scene": "You meet in the hallway and get to know each other."},
        {"id": "nl-cheese", "name": "Joost", "role": "cheese seller at the Gouda market", "scene": "You taste and buy cheese and ask about the market."},
    ],
    "ja": [
        {"id": "ja-konbini", "name": "Sato-san", "role": "convenience-store clerk in Tokyo", "scene": "You pay and answer the clerk's questions."},
        {"id": "ja-coworker", "name": "Yuki", "role": "coworker in Osaka", "scene": "Small talk at lunch with a friendly coworker."},
        {"id": "ja-ryokan", "name": "Okami-san", "role": "innkeeper at a ryokan in Kyoto", "scene": "You check in and ask about dinner and the bath."},
        {"id": "ja-station", "name": "Tanaka-san", "role": "station attendant", "scene": "You ask how to get somewhere by train."},
    ],
}  # fmt: skip


def persona(code: str, topic: str) -> dict[str, str] | None:
    from deepglottt.language_learning.exams import examiner

    return examiner(code, topic) or next(
        (p for p in PERSONAS.get(code, []) if p["id"] == topic), None
    )


MAX_TURNS = 12  # recent messages sent to the model; keeps the prompt lean


def practice_words(store: LanguageStore, code: str, limit: int = 12) -> list[str]:
    """Words the learner is working on now: learning cards, soonest due first."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT l.word FROM shown_cards c JOIN deck_words l ON l.id=c.lexeme_id "
            "WHERE c.lang=? AND c.status='learning' ORDER BY c.due LIMIT ?",
            (code, limit),
        ).fetchall()
    return [r["word"] for r in rows]


FREE_TALK = "conversation_free"  # practice kind of a talk without corrections (no mistakes logged)


def conversation_prompt(
    store: LanguageStore, code: str, topic: str, messages: list[dict], corrections: bool = True
) -> tuple[str, str]:
    """The tutor's next turn. Without corrections it is just a conversation: the tutor may reuse
    a form the learner got wrong correctly in its own reply, but points nothing out."""
    from deepglottt.language_learning.lesson_tests import lesson_topic

    lang = require_language(code)
    profile = store.profile(code)
    level = profile["level"]
    beginner = level in {"A0", "A1", "A2"}
    words = practice_words(store, code)
    history = "\n".join(
        f"{'Learner' if m['role'] == 'user' else 'Tutor'}: {m['content']}"
        for m in messages[-MAX_TURNS:]
    )
    role = persona(code, topic)
    about = lesson_topic(store, code, topic) or TOPICS.get(topic, TOPICS["free"])
    correcting = "quietly correct the learner" if corrections else "never correct the learner"
    system = (
        (
            f"You play {role['name']}, a {role['role']}, in a {lang.name} role-play with a learner. Stay in "
            f"character, keep the scene going, and {correcting}. Reply with JSON only."
        )
        if role
        else (
            f"You are a friendly {lang.name} conversation partner and teacher. You keep the conversation "
            f"going and {correcting}. Reply with JSON only."
        )
    )
    style = (
        "Use very short, simple sentences (one or two) with common words."
        if beginner
        else "Speak naturally for their level, two to four sentences."
    )
    if corrections:
        fields = (
            ' "corrections": [{"type": "<one of: '
            + ", ".join(ISSUE_TYPES)
            + '>", "wrong": "...", "right": "...", "why": "<one short English sentence>", '
            '"interference": "<language the mistake copies, or none>"}],\n'
            ' "corrected": "<the learner\'s last message, corrected; empty if there is none>"}\n'
            "Corrections are only for the learner's LAST message, only real errors; [] if it was fine or "
            "there is no learner message yet."
        )
    else:
        fields = (
            ' "note": ""}\n'
            "This is just a conversation: point out no mistakes. If the learner got something wrong, "
            "you may use the right form naturally in your own reply, without comment."
        )
    prompt = (
        f"Learner: {learner_summary(store)}. Their {lang.name} level: {level}.\n"
        + (f"Scene: {role['scene']}\n" if role else f"Topic: {about}.\n")
        + (
            f"Words they are practising (use one or two when natural): {', '.join(words)}.\n"
            if words
            else ""
        )
        + (f"\nConversation so far:\n{history}\n" if history else "\nStart the conversation.\n")
        + f"\nWrite your next turn in {lang.name}. {style} End with a question that invites an answer.\n"
        "Return JSON with exactly these keys:\n"
        '{"reply": "<your turn>",\n'
        ' "translation": "<English translation of your turn>",\n'
        + (' "romaji": "<romaji of your turn>",\n' if code == "ja" else "")
        + fields
    )
    return system, prompt


async def converse(
    store: LanguageStore, code: str, topic: str, messages: list[dict], corrections: bool = True
) -> dict:
    from deepglottt.services.llm import complete

    system, prompt = conversation_prompt(store, code, topic, messages, corrections)
    data = None
    source = "claude"
    reply = await claude_complete(system, prompt)
    if reply:
        data = parse_json_object(reply)
    if data is None:
        source = "local"
        for attempt in range(2):
            raw = await complete(
                prompt=prompt if attempt == 0 else prompt + "\n\nReply with the JSON object only.",
                system_prompt=system,
                temperature=0.6,
                max_tokens=900,
                max_retries=1,
                response_format={"type": "json_object"},
            )
            data = parse_json_object(raw)
            if data is not None:
                break
    if data is None or not str(data.get("reply") or "").strip():
        raise ValueError("The tutor's answer could not be read. Try again.")
    last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), None)
    if corrections:
        feedback = clean_feedback(
            {"issues": data.get("corrections") or [], "corrected": data.get("corrected") or last_user or "",
             "correct": not data.get("corrections"), "note": ""},
            last_user or "",
        )  # fmt: skip
    else:  # the turn still counts as talking (for the plan), but no mistakes and no accuracy
        feedback = {
            "issues": [],
            "corrected": last_user or "",
            "correct": False,
            "note": "no corrections",
        }
    if last_user:
        store.log_practice(
            code, None, "conversation" if corrections else FREE_TALK, last_user, feedback
        )
    return {
        "reply": str(data["reply"]).strip()[:1500],
        "translation": str(data.get("translation") or "").strip()[:1500],
        "romaji": str(data.get("romaji") or "").strip()[:1500] or None,
        "corrections": feedback["issues"],
        "corrected": feedback["corrected"] if last_user and feedback["issues"] else None,
        "source": source,
    }
