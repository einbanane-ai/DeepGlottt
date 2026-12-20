"""Back into a dormant language (v1.4): a fast track for a language the learner once knew well.

A short high-level placement replaces the full intro test: only the upper vocabulary bands
(the first 600 words are taken as known when the first tested band goes well) and grammar from
B1 up (A1–A2 taken as known). After it, the study plan gives the language advanced readings,
talks and error hunts instead of textbook lessons, unless the learner sets a textbook pace or
target of their own. An error hunt is a drill of sentences with one mistake each, built from
the learner's own mistakes and the typical slips of someone coming back to a language.
"""

from __future__ import annotations

from deepglottt.language_learning import onboarding
from deepglottt.language_learning.grammar_check import GRAMMAR, LEVEL_ORDER, lower_level
from deepglottt.language_learning.languages import require_language
from deepglottt.language_learning.store import LanguageStore, now_utc
from deepglottt.language_learning.tutor import TOPICS

FIRST_BAND = 3  # bands 0–2 (the first 600 words) are not tested
ASSUMED = sum(last - first + 1 for first, last in onboarding.BANDS[:FIRST_BAND])
GRAMMAR_FROM = "B1"
FULL_TEST_BELOW = 0.5  # the first tested band under this: the full intro test fits better
HUNT = "hunt"  # drill target of an error hunt


def items(store: LanguageStore, code: str, seed: int | None = None) -> dict:
    """The fast-track test: the intro test's upper bands and its grammar from B1 up."""
    test = onboarding.placement_items(store, code, seed)
    floor = LEVEL_ORDER.index(GRAMMAR_FROM)
    return {
        **test,
        "fast": True,
        "kana_check": False,
        "bands": test["bands"][FIRST_BAND:],
        "grammar": [g for g in test["grammar"] if LEVEL_ORDER.index(g["level"]) >= floor],
    }


def grammar_level(code: str, answers: list[dict]) -> str | None:
    """Like the intro test's, but A1–A2 count as known: the highest level from B1 up where at
    least half the items are right."""
    grammar = GRAMMAR.get(code, [])
    if not grammar or not answers:
        return None
    given = {a.get("index"): a.get("choice") for a in answers}
    reached = LEVEL_ORDER[LEVEL_ORDER.index(GRAMMAR_FROM) - 1]
    for level in LEVEL_ORDER[LEVEL_ORDER.index(GRAMMAR_FROM) :]:
        at_level = [i for i, item in enumerate(grammar) if item[0] == level]
        if not at_level:
            break
        if sum(1 for i in at_level if given.get(i) == grammar[i][3]) * 2 < len(at_level):
            break
        reached = level
    return reached


def missed_points(code: str, answers: list[dict]) -> list[str]:
    """The grammar sentences answered wrong, with the right answer filled in (for error hunts)."""
    grammar = GRAMMAR.get(code, [])
    given = {a.get("index"): a.get("choice") for a in answers}
    return [
        grammar[i][1].replace("___", grammar[i][3])
        for i in sorted(given)
        if isinstance(i, int) and 0 <= i < len(grammar) and given[i] != grammar[i][3]
    ]


def apply(
    store: LanguageStore, code: str, answers: list[dict], grammar_answers: list[dict] | None = None
) -> dict:
    """answers: [{"band": i, "known": bool}] with the intro test's band numbers (3–6)."""
    require_language(code)
    store.ensure_seeded(code)
    offset = onboarding.KANA_RANKS if code == "ja" else 0
    scores = []
    for index, (first, last) in enumerate(onboarding.BANDS):
        if index < FIRST_BAND:
            continue
        rows = [a for a in answers if a.get("band") == index]
        share = sum(1 for a in rows if a.get("known")) / len(rows) if rows else 0.0
        scores.append(
            {"band": index, "ranks": [first, last], "answered": len(rows), "known": share}
        )
    lead = scores[0]["known"]
    # The untested first 600 words count as known as far as the first tested band suggests.
    assumed = ASSUMED * min(1.0, lead / onboarding.KNOWN_BAND)
    estimate = assumed + sum(s["known"] * (s["ranks"][1] - s["ranks"][0] + 1) for s in scores)
    vocabulary = onboarding.level_for(estimate)
    grammar = grammar_level(code, grammar_answers or [])
    level = lower_level(vocabulary, grammar) if grammar else vocabulary
    now = now_utc()
    marked = 0
    if lead >= onboarding.KNOWN_BAND:
        marked += store.mark_known_range(code, 1, onboarding.BANDS[FIRST_BAND - 1][1] + offset, now)
        for score in scores:  # then the leading run of upper bands the learner clearly knows
            if score["answered"] == 0 or score["known"] < onboarding.KNOWN_BAND:
                break
            first, last = score["ranks"]
            marked += store.mark_known_range(code, first + offset, last + offset, now)
    full_test = lead < FULL_TEST_BELOW
    store.update_profile(code, {"level": level, "mode": "reactivation", "active": True})
    record = {
        "estimate": round(estimate),
        "level": level,
        "vocabulary_level": vocabulary,
        "grammar_level": grammar,
        "marked_known": marked,
        "missed": missed_points(code, grammar_answers or [])[:6],
        "at": now.isoformat(),
    }
    learner = store.learner()
    tracks = dict(learner.get("refresh") or {})
    placement = dict(learner.get("placement") or {})
    if full_test:
        tracks.pop(code, None)  # not much left to reactivate: the usual route fits better
    else:
        tracks[code] = record
    placement[code] = {k: record[k] for k in ("estimate", "level", "vocabulary_level",
                                              "grammar_level", "marked_known", "at")}  # fmt: skip
    store.update_learner({"refresh": tracks, "placement": placement})
    return {
        "lang": code,
        **record,
        "fast_track": not full_test,
        "full_test": full_test,
        "bands": scores,
    }


def track(store: LanguageStore, code: str) -> dict | None:
    """The fast-track result while the language is on it (reactivation mode, test taken)."""
    record = (store.learner().get("refresh") or {}).get(code)
    if not record or store.profile(code).get("mode") != "reactivation":
        return None
    return record


def offered(store: LanguageStore, code: str) -> bool:
    """Worth offering: a refresher-mode language where something is there to bring back. Setup
    puts every started language in refresher mode, so a true beginner (intro test under A2 and
    every skill rated weak) is left out."""
    if store.profile(code).get("mode") != "reactivation":
        return False
    learner = store.learner()
    tested = (learner.get("placement") or {}).get(code)
    rated = (learner.get("skills") or {}).get(code) or {}
    if not tested and not rated:
        return True
    knew = tested and LEVEL_ORDER.index(
        tested.get("vocabulary_level") or "A0"
    ) >= LEVEL_ORDER.index("A2")
    return bool(knew or any(v in ("okay", "strong") for v in rated.values()))


def leave(store: LanguageStore, code: str) -> None:
    tracks = dict(store.learner().get("refresh") or {})
    if tracks.pop(code, None) is not None:
        store.update_learner({"refresh": tracks})


def plan(code: str, slots: int) -> list[dict]:
    """Study-plan sessions on the fast track, mostly input: reading, talk, listening, the next
    part of a story series and an error hunt in turn."""
    lang = require_language(code)
    topics = [t for t in TOPICS if t != "free"]
    days = []
    for index in range(slots):
        topic = topics[(index // 5) % len(topics)]
        turn = index % 5
        if turn == 2:
            days.append({"kind": "listening", "title": "Listening", "target": "",
                         "detail": "A listening set at your level: listen first, then check what you understood."})  # fmt: skip
        elif turn == 3:
            days.append({"kind": "reading", "title": "Read: the next part of your story", "target": "series",
                         "detail": "The same characters and setting as last time, so the words come back."})  # fmt: skip
        elif turn == 1:
            days.append({"kind": "talk", "title": f"Talk about {TOPICS[topic]}", "target": topic,
                         "detail": f"Use your {lang.name} at full speed; read the corrections."})  # fmt: skip
        elif turn == 0:
            days.append({"kind": "reading", "title": f"Read: {TOPICS[topic]}", "target": topic,
                         "detail": "A text at your level; tap the words that slipped, then answer the questions."})  # fmt: skip
        else:
            days.append({"kind": "drill", "title": "Error hunt", "target": HUNT,
                         "detail": "Sentences with one mistake each: find it and fix it."})  # fmt: skip
    return days


def hunt_prompt(store: LanguageStore, code: str, learner: str) -> tuple[str, str]:
    """An error hunt: 8 sentences with one mistake each, from the learner's own slips first."""
    lang = require_language(code)
    profile = store.profile(code)
    own = [f"{m['wrong']} → {m['right']}" for m in store.mistakes(code, 30)][:6]
    record = (store.learner().get("refresh") or {}).get(code) or {}
    missed = record.get("missed") or []
    system = (
        f"You are a {lang.name} teacher writing an error hunt for someone coming back to the "
        "language after years. Each sentence holds exactly one clear mistake; everything else in "
        "it is correct. Reply with JSON only."
    )
    prompt = (
        f"Learner: {learner}. {lang.name} level: {profile['level']}.\n"
        + (f"Their own recent mistakes: {'; '.join(own)}.\n" if own else "")
        + (
            f"Grammar they missed in their placement (correct forms): {' / '.join(missed)}.\n"
            if missed
            else ""
        )
        + "Write 8 natural sentences at their level, each with ONE mistake of the kind a returning "
        "learner makes (tense and mood, agreement, prepositions, pronouns, word order, gender, an "
        "English-influenced word or phrase), favouring the mistakes above. Return JSON:\n"
        '{"exercises": [\n'
        '  {"type": "choice", "prompt": "Which part is wrong? <the sentence>", '
        '"choices": ["<3 or 4 words or short phrases copied from the sentence, one of them the mistake>"], '
        '"answer": "<the wrong part, as in choices>"},\n'
        '  {"type": "fill", "prompt": "Fix the part in [brackets]: <the sentence with the wrong part in [brackets]>", '
        '"answer": "<the correct word or words for that part only>"}]}\n'
        "4 of each type, different sentences."
    )
    return system, prompt
