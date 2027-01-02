"""Dashboard, review queue and review actions over the language store."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from deepglottt.language_learning import srs
from deepglottt.language_learning.languages import LANGUAGES, require_language
from deepglottt.language_learning.onboarding import desktop_pet_offered
from deepglottt.language_learning.store import LanguageStore, card_state, iso, now_utc

# A card due again within this window is shown again in the same session.
IN_SESSION_SECONDS = 20 * 60
# Offline reviews: what the app keeps on the device, and how late a rating may still be applied.
OFFLINE_HOURS = 24
OFFLINE_LIMIT = 150
OFFLINE_MAX_DAYS = 14
# New words are spread out: one new card after every N reviews.
NEW_EVERY = 3
CATCH_UP_POOL = 2000  # due cards sorted by recall when catching up
ACTIVITY_DAYS = 28


def zone(tz: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def day_start(now: datetime, tz: ZoneInfo) -> datetime:
    local = now.astimezone(tz)
    return datetime.combine(local.date(), time.min, tzinfo=tz)


def language_meta(code: str) -> dict:
    lang = LANGUAGES[code]
    return {
        "code": lang.code,
        "name": lang.name,
        "native_name": lang.native_name,
        "has_gender": lang.has_gender,
        "needs_reading": lang.needs_reading,
        "articles": lang.articles,
    }


def language_summary(store: LanguageStore, code: str, now: datetime, tz: ZoneInfo) -> dict:
    store.ensure_seeded(code)
    profile = store.profile(code)
    start = day_start(now, tz)
    counts = store.counts(code, now, start)
    unseen = counts["total_words"] - counts["learning"] - counts["known"] - counts["skipped"]
    from deepglottt.language_learning.study_plan import new_word_limit

    plan_limit = new_word_limit(store, code)
    daily_new = (
        profile["daily_new"] if plan_limit is None else min(profile["daily_new"], plan_limit)
    )
    from deepglottt.language_learning import comeback

    back = comeback.state(store, code, counts["due"], daily_new, now)
    new_available = (
        0 if back["new_paused"] else max(0, min(daily_new - counts["new_today"], unseen))
    )
    tomorrow_end = start + timedelta(days=2)
    upcoming = store.upcoming(code, now, tomorrow_end)
    return {
        **language_meta(code),
        "profile": profile,
        "counts": {**counts, "unseen": unseen, "new_available": new_available},
        "plan_new_limit": plan_limit,
        "easy_start": easy_start_on(store, code, counts),
        "fast_track": fast_track_state(store, code),
        "due_later_today": sum(1 for due in upcoming if due < start + timedelta(days=1)),
        "due_tomorrow": sum(1 for due in upcoming if due >= start + timedelta(days=1)),
        "next_due": min(upcoming).isoformat() if upcoming else None,
        "links": store.link_counts(code),
        "comeback": back,
    }


def activity(store: LanguageStore, now: datetime, tz: ZoneInfo) -> dict:
    today = now.astimezone(tz).date()
    first = today - timedelta(days=ACTIVITY_DAYS - 1)
    since = datetime.combine(first, time.min, tzinfo=tz)
    per_day: dict[date, dict[str, int]] = {}
    for lang, at in store.review_times(since):
        day = at.astimezone(tz).date()
        per_day.setdefault(day, {}).setdefault(lang, 0)
        per_day[day][lang] += 1
    days = [
        {
            "date": (first + timedelta(days=i)).isoformat(),
            "by_lang": per_day.get(first + timedelta(days=i), {}),
        }
        for i in range(ACTIVITY_DAYS)
    ]
    # The streak looks at every day ever studied, however long ago it began.
    studied = {at.astimezone(tz).date() for _lang, at in store.review_minutes()}
    streak = 0
    cursor = today if today in studied else today - timedelta(days=1)
    while cursor in studied:
        streak += 1
        cursor -= timedelta(days=1)
    return {"days": days, "streak": streak, "studied_today": today in studied}


def overview(store: LanguageStore, tz_name: str | None = None) -> dict:
    tz = zone(tz_name)
    from deepglottt.language_learning.badges import badges

    now = now_utc()
    languages = [language_summary(store, code, now, tz) for code in LANGUAGES]
    active = [row for row in languages if row["profile"]["active"]]
    return {
        "languages": languages,
        "totals": {
            "due": sum(row["counts"]["due"] for row in active),
            "new_available": sum(row["counts"]["new_available"] for row in active),
            "reviews_today": sum(row["counts"]["reviews_today"] for row in languages),
        },
        "activity": activity(store, now, tz),
        "badges": badges(store, now.astimezone(tz).date(), tz),
        "learner": {
            **{
                k: v
                for k, v in store.learner().items()
                if k in {"onboarded", "pet_name", "fluent", "desktop_pet", "show_nsfw"}
            },
            "desktop_pet_offered": desktop_pet_offered(),
        },
    }


def annotate_links(store: LanguageStore, words: list[dict]) -> list[dict]:
    """Add the learner's status to links that point at words in their other decks."""
    targets = [link["target"] for w in words for link in w.get("links", []) if link.get("target")]
    statuses = store.statuses(sorted(set(targets)))
    hidden = store.hidden(targets)
    for word in words:
        if hidden and word.get("links"):
            word["links"] = [k for k in word["links"] if k.get("target") not in hidden]
        for link in word.get("links", []):
            if link.get("target"):
                link["status"] = statuses.get(link["target"], "new")
    return words


def fast_track_state(store: LanguageStore, code: str) -> dict:
    """Back into a dormant language: offered in reactivation mode; the record once taken."""
    from deepglottt.language_learning import refresh

    record = refresh.track(store, code)
    return {"offered": record is not None or refresh.offered(store, code), "on": record is not None,
            **({"level": record["level"], "at": record["at"]} if record else {})}  # fmt: skip


def easy_start_on(store: LanguageStore, code: str, counts: dict | None = None) -> bool:
    from deepglottt.language_learning import easy_start

    if counts is None:
        counts = store.counts(code, now_utc(), now_utc())
    fluent = store.learner().get("fluent") or ["en"]
    started = counts["learning"] + counts["known"]
    return easy_start.active(store.profile(code), fluent, started)


def new_words(store: LanguageStore, code: str, limit: int) -> list[dict]:
    """Today's new words: queued first, then by frequency, with English look-alikes pulled forward
    while the learner is a beginner."""
    from deepglottt.language_learning import easy_start

    fresh = store.new_words(code, limit)
    if limit > 0 and easy_start_on(store, code):
        pool = store.unseen_with_english_cognate(code, easy_start.POOL_RANK)
        lookalikes = [w for w in pool if easy_start.english_lookalike(w)]
        for word in lookalikes:
            word["looks_english"] = True
        fresh = easy_start.mix(fresh, lookalikes, limit)
    for word in fresh:
        word.pop("queued", None)
    return fresh


def _contexts(store: LanguageStore, cards: list[dict]) -> list[dict]:
    """The sentences words were met in (Kindle, pasted texts, subtitles), on their cards."""
    from deepglottt.language_learning.own_material import with_contexts

    return with_contexts(store, cards)


def with_previews(word: dict, now: datetime, parameters: srs.Parameters = None) -> dict:
    state = card_state(word)
    return {
        **word,
        "is_new": state is None,
        "previews": {str(k): v for k, v in srs.previews(state, now, parameters).items()},
    }


def queue(store: LanguageStore, code: str, tz_name: str | None = None, limit: int = 100) -> dict:
    require_language(code)
    tz = zone(tz_name)
    now = now_utc()
    summary = language_summary(store, code, now, tz)
    if summary["comeback"]["catching_up"]:
        # Catching up after a break: the words still most likely remembered first.
        from deepglottt.language_learning import comeback

        back = summary["comeback"]
        # Keeping new words coming: they get their room even when the pile alone would fill it.
        room = limit - (summary["counts"]["new_available"] if back["keep_new_words"] else 0)
        pool = store.due_cards(code, now, CATCH_UP_POOL)
        due = comeback.order(pool, now, card_state, store.srs_parameters(code))[:room]
    else:
        due = store.due_cards(code, now, limit)
    fresh = new_words(
        store, code, min(summary["counts"]["new_available"], max(0, limit - len(due)))
    )
    cards: list[dict] = []
    while due or fresh:
        for _ in range(NEW_EVERY):
            if due:
                cards.append(due.pop(0))
        if fresh:
            cards.append(fresh.pop(0))
    annotate_links(store, cards)
    _contexts(store, cards)
    parameters = store.srs_parameters(code)
    return {
        "language": summary,
        "cards": [with_previews(card, now, parameters) for card in cards],
    }


def review(
    store: LanguageStore,
    code: str,
    lexeme_id: str,
    rating: int,
    duration_ms: int | None = None,
    reviewed_at: datetime | None = None,
) -> dict:
    """Apply one rating. ``reviewed_at`` is when an offline review really happened."""
    require_language(code)
    store.ensure_seeded(code)
    word = store.lexeme(lexeme_id)
    if word is None or word["lang"] != code:
        raise KeyError("Word not found.")
    now = now_utc()
    if reviewed_at is not None:
        if reviewed_at.tzinfo is None:
            reviewed_at = reviewed_at.replace(tzinfo=UTC)
        if reviewed_at < now - timedelta(days=OFFLINE_MAX_DAYS):
            raise ValueError("That offline review is too old to apply.")
        now = min(reviewed_at, now)
    previous = card_state(word)
    if (
        reviewed_at is not None
        and previous
        and previous.last_review
        and now <= previous.last_review
    ):
        # Reviewed again since (online, or another device): this offline rating is stale.
        return {"word": with_previews(word, now_utc()), "skipped": True}
    parameters = store.srs_parameters(code)
    new_state = srs.review(previous, rating, now, parameters=parameters)
    lapsed = previous is not None and previous.state == "review" and rating == 1
    store.save_card(lexeme_id, code, new_state, lapsed=lapsed, now=now)
    store.log_review(lexeme_id, code, rating, now, duration_ms, previous is None)
    seconds = (new_state.due - now).total_seconds()
    updated = _contexts(store, annotate_links(store, [store.lexeme(lexeme_id)]))[0]
    return {
        "word": with_previews(updated, now, parameters),
        "due": new_state.due.isoformat(),
        "due_in_seconds": seconds,
        "repeat_in_session": seconds <= IN_SESSION_SECONDS,
    }


def offline_pack(store: LanguageStore, code: str, tz_name: str | None = None) -> dict:
    """Cards to review without the server: due within OFFLINE_HOURS, then today's new words."""
    require_language(code)
    tz = zone(tz_name)
    now = now_utc()
    summary = language_summary(store, code, now, tz)
    due = store.due_cards(code, now + timedelta(hours=OFFLINE_HOURS), OFFLINE_LIMIT)
    fresh = new_words(
        store, code, min(summary["counts"]["new_available"], max(0, OFFLINE_LIMIT - len(due)))
    )
    cards = _contexts(store, annotate_links(store, due + fresh))
    for card in cards:
        card["is_new"] = card_state(card) is None
    return {"lang": code, "saved_at": now.isoformat(), "cards": cards}


def set_status(store: LanguageStore, code: str, lexeme_id: str, status: str) -> dict:
    require_language(code)
    store.ensure_seeded(code)
    word = store.lexeme(lexeme_id)
    if word is None or word["lang"] != code:
        raise KeyError("Word not found.")
    if status == "reset":
        store.reset_card(lexeme_id)
    elif status in {"known", "skipped"}:
        store.set_status(lexeme_id, code, status, now_utc())
    else:
        raise ValueError("Status must be known, skipped or reset.")
    return store.lexeme(lexeme_id)


def words(
    store: LanguageStore,
    code: str,
    query: str,
    status: str,
    offset: int,
    limit: int,
    link: str = "",
) -> dict:
    require_language(code)
    store.ensure_seeded(code)
    rows, total = store.words(
        code, query=query.strip(), status=status, link=link, offset=offset, limit=limit
    )
    return {"words": annotate_links(store, rows), "total": total, "offset": offset, "limit": limit}


# ---------- concepts (Polyglott's concept-based decks) ----------


def concepts(store: LanguageStore, query: str = "", offset: int = 0, limit: int = 40) -> dict:
    """Concepts with each active language's word and the learner's progress on it."""
    store.ensure_concepts()
    active = [p["lang"] for p in store.profiles() if p["active"]]
    for code in active:
        store.ensure_seeded(code)
    rows, total = store.concepts(query.strip(), offset, limit)
    ids = [rows_id for row in rows for code, rows_id in row["words"].items() if code in active]
    statuses = store.statuses(ids)
    queued = store.is_queued(ids)
    hidden = store.hidden(ids)
    found = {i: w for i, w in store.lexemes(ids).items() if i not in hidden}
    out = []
    for row in rows:
        words = {}
        for code in active:
            lexeme_id = row["words"].get(code)
            word = found.get(lexeme_id)
            if not word:
                continue
            words[code] = {
                "id": word["id"],
                "word": word["word"],
                "reading": word.get("reading"),
                "gender": word.get("gender"),
                "pos": word.get("pos"),
                "gloss": word["glosses"][0]["text"] if word.get("glosses") else "",
                "status": statuses.get(word["id"], "queued" if word["id"] in queued else "new"),
            }
        if words:
            out.append({"concept": row["concept"], "rank": row["rank"], "words": words})
    return {"concepts": out, "total": total, "offset": offset, "limit": limit, "languages": active}


CONCEPT_REVIEW_MIN = 2  # a concept is worth a round once it's started in this many languages


def concept_review(store: LanguageStore, limit: int = 10) -> dict:
    """Concepts to recall in every language, one after another.

    Only words already being learned take part (nothing new is introduced here). Concepts with a
    card due come first, then those started in the most languages; each card carries its rating
    previews, and answers go through the usual ``review``.
    """
    store.ensure_concepts()
    active = [p["lang"] for p in store.profiles() if p["active"]]
    for code in active:
        store.ensure_seeded(code)
    rows, _ = store.concepts("", 0, 100_000)
    ids = [i for row in rows for code, i in row["words"].items() if code in active]
    dues = store.learning_dues(ids)
    now = now_utc()
    candidates = []
    for row in rows:
        started = [(code, row["words"][code]) for code in active if row["words"].get(code) in dues]
        if len(started) < CONCEPT_REVIEW_MIN:
            continue
        due_times = [dues[i] for _, i in started]
        due_count = sum(1 for d in due_times if d <= iso(now))
        candidates.append((-due_count, -len(started), min(due_times), row["rank"], row, started))
    candidates.sort(key=lambda c: c[:4])
    parameters = {code: store.srs_parameters(code) for code in active}
    out = []
    for *_, row, started in candidates[:limit]:
        cards = annotate_links(store, [store.lexeme(i) for _, i in started])
        out.append(
            {
                "concept": row["concept"],
                "rank": row["rank"],
                "cards": [with_previews(card, now, parameters[card["lang"]]) for card in cards],
            }
        )
    return {"concepts": out, "available": len(candidates), "languages": active}


def study_concept(store: LanguageStore, concept: str) -> dict:
    """Queue a concept's words (active languages, not started yet) to come up next in reviews."""
    store.ensure_concepts()
    row = store.concept(concept)
    if row is None:
        raise KeyError("Concept not found.")
    active = {p["lang"] for p in store.profiles() if p["active"]}
    ids = [i for code, i in row["words"].items() if code in active]
    hidden = store.hidden(ids)
    return {"concept": concept, "queued": store.queue([i for i in ids if i not in hidden])}
