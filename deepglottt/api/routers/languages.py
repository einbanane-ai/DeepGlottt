"""DeepGlottt language learning: profiles, vocabulary and FSRS review."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from deepglottt.language_learning import service
from deepglottt.language_learning.languages import LEVELS, MODES, require_language
from deepglottt.language_learning.store import get_language_store

router = APIRouter()


@contextmanager
def errors():
    try:
        yield
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


TUTOR_OFF = "The AI tutor is off. Turn it on under Languages → AI tutor."


def tutor_on() -> None:
    """Dependency for routes that only an AI can answer: a clear 409 when the learner chose none."""
    from deepglottt.language_learning import ai_choice

    if ai_choice.is_off(get_language_store()):
        raise HTTPException(409, TUTOR_OFF)


NEEDS_AI = [Depends(tutor_on)]


class ProfileUpdate(BaseModel):
    active: bool | None = None
    level: Literal[LEVELS] | None = None  # type: ignore[valid-type]
    mode: Literal[MODES] | None = None  # type: ignore[valid-type]
    daily_new: int | None = Field(default=None, ge=0, le=100)
    goal: str | None = Field(default=None, max_length=500)


class ReviewRequest(BaseModel):
    lexeme_id: str = Field(min_length=1, max_length=200)
    rating: int = Field(ge=1, le=4)
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    # Set when the rating was given offline and is being synced later.
    reviewed_at: datetime | None = None


class StatusRequest(BaseModel):
    lexeme_id: str = Field(min_length=1, max_length=200)
    status: Literal["known", "skipped", "reset"]


@router.get("/ai-status")
def ai_status():
    from deepglottt.language_learning import ai_choice
    from deepglottt.language_learning.ai_status import ai_status as probe

    return {**probe(), "tutor": ai_choice.status(get_language_store())}


@router.get("/chat-focus")
def chat_focus():
    """What the chat's Language menu offers: the studied languages and their lessons."""
    from deepglottt.language_learning.chat_focus import choices

    return choices(get_language_store())


class TutorChoice(BaseModel):
    mode: Literal["auto", "model", "off"] | None = None
    # True/False: the learner's model does (not) take hard tasks; None: decide by where it runs.
    hard_tasks: bool | None = None
    reset_hard_tasks: bool = False


@router.put("/ai-tutor")
def set_ai_tutor(payload: TutorChoice):
    from deepglottt.language_learning import ai_choice

    store = get_language_store()
    hard = (
        ... if payload.hard_tasks is None and not payload.reset_hard_tasks else payload.hard_tasks
    )
    with errors():
        ai_choice.save(store, payload.mode, hard)
    return ai_choice.status(store)


@router.post("/ai-tutor/test")
async def test_ai_tutor():
    from deepglottt.language_learning import ai_choice

    return await ai_choice.test_model()


@router.get("/overview")
def overview(tz: str | None = Query(default=None, max_length=64)):
    return service.overview(get_language_store(), tz)


@router.get("/quick-card")
def quick_card(tz: str | None = Query(default=None, max_length=64)):
    """One card to review from the desk (Glotti's menu on the Mac)."""
    from deepglottt.language_learning import desk

    return desk.quick_card(get_language_store(), tz)


@router.get("/word-of-the-day")
def word_of_the_day(tz: str | None = Query(default=None, max_length=64)):
    from deepglottt.language_learning import desk

    return desk.word_of_the_day(get_language_store(), tz)


@router.get("/backup")
def backup_download():
    """Every word, review, plan and score in one file (the language database)."""
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    from deepglottt.language_learning import backup

    path = backup.snapshot(get_language_store())

    def cleanup() -> None:
        path.unlink(missing_ok=True)
        path.parent.rmdir()

    return FileResponse(
        path,
        media_type="application/vnd.sqlite3",
        filename=backup.backup_name(),
        background=BackgroundTask(cleanup),
    )


@router.post("/backup/restore")
def backup_restore(file: UploadFile = File(...)):
    from deepglottt.language_learning import backup

    blob = file.file.read(backup.MAX_RESTORE + 1)
    with errors():
        return backup.restore(get_language_store(), blob)


@router.get("/{lang}/profile")
def get_profile(lang: str):
    with errors():
        return get_language_store().profile(lang)


@router.put("/{lang}/profile")
def update_profile(lang: str, payload: ProfileUpdate):
    with errors():
        return get_language_store().update_profile(lang, payload.model_dump(exclude_unset=True))


@router.get("/{lang}/queue")
def review_queue(
    lang: str,
    tz: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
):
    with errors():
        store = get_language_store()
        found = service.queue(store, lang, tz, limit)
        if not found["cards"]:  # the pile is done: tick today's review off in the study plan
            from deepglottt.language_learning import instructor

            instructor.ensure_schema(store)
            instructor.refresh_done(store, lang, tz)
        return found


@router.post("/{lang}/review")
def review(lang: str, payload: ReviewRequest):
    from deepglottt.language_learning import srs_tuning

    store = get_language_store()
    with errors():
        result = service.review(
            store,
            lang,
            payload.lexeme_id,
            payload.rating,
            payload.duration_ms,
            payload.reviewed_at,
        )
    # Refit the learner's schedule on a worker thread once enough new reviews came in.
    srs_tuning.maybe_tune(store, lang)
    return result


@router.get("/{lang}/offline-pack")
def offline_pack(lang: str, tz: str | None = Query(default=None, max_length=64)):
    """Cards the app keeps on the device for reviewing while the server is unreachable."""
    with errors():
        return service.offline_pack(get_language_store(), lang, tz)


@router.post("/{lang}/status")
def set_status(lang: str, payload: StatusRequest):
    with errors():
        return service.set_status(get_language_store(), lang, payload.lexeme_id, payload.status)


@router.get("/{lang}/words")
def words(
    lang: str,
    q: str = Query(default="", max_length=100),
    status: Literal["", "new", "learning", "known", "skipped"] = "",
    link: Literal[
        "", "false_friend", "borrowed", "cognate", "cognate_same", "shared", "root", "look_alike"
    ] = "",
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
):
    with errors():
        return service.words(get_language_store(), lang, q, status, offset, limit, link)


# ---------- tutor (v0.4) ----------


class ExplainRequest(BaseModel):
    lexeme_id: str = Field(min_length=1, max_length=200)
    regenerate: bool = False


class SentenceRequest(BaseModel):
    lexeme_id: str = Field(min_length=1, max_length=200)
    sentence: str = Field(min_length=1, max_length=500)


def _word(lang: str, lexeme_id: str) -> dict:
    store = get_language_store()
    store.ensure_seeded(lang)
    word = store.lexeme(lexeme_id)
    if word is None or word["lang"] != lang:
        raise HTTPException(404, "Word not found.")
    return word


@router.post("/{lang}/explain", dependencies=NEEDS_AI)
async def explain(lang: str, payload: ExplainRequest):
    import asyncio

    from deepglottt.language_learning import ai_choice
    from deepglottt.language_learning.tutor import claude_bridge_online, explain_stream

    with errors():
        word = _word(lang, payload.lexeme_id)
    store = get_language_store()
    cached = None if payload.regenerate else store.note(word["id"], "explain")
    # A local-model explanation is replaced by Claude's once the Mac bridge is up (and allowed).
    if cached and not (
        cached["source"] != "claude"
        and ai_choice.settings(store)["mode"] == "auto"
        and await asyncio.to_thread(claude_bridge_online)
    ):
        return PlainTextResponse(
            cached["text"],
            headers={"X-DeepGlottt-Cached": "1", "X-DeepGlottt-Source": cached["source"]},
        )
    return StreamingResponse(
        explain_stream(store, word),
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/{lang}/practice/sentence", dependencies=NEEDS_AI)
async def practice_sentence(lang: str, payload: SentenceRequest):
    from deepglottt.language_learning.tutor import check_sentence

    with errors():
        word = _word(lang, payload.lexeme_id)
        return await check_sentence(get_language_store(), word, payload.sentence.strip())


@router.get("/{lang}/progress")
def progress(lang: str, tz: str | None = Query(default=None, max_length=64)):
    from deepglottt.language_learning.analytics import progress as compute

    with errors():
        return compute(get_language_store(), lang, tz)


@router.get("/{lang}/practice")
def practice_history(lang: str, lexeme_id: str = Query(min_length=1, max_length=200)):
    with errors():
        word = _word(lang, lexeme_id)
        return {"items": get_language_store().recent_practice(lang, word["id"])}


@router.get("/mistakes")
def mistakes(
    lang: str | None = Query(default=None, max_length=4), limit: int = Query(50, ge=1, le=200)
):
    store = get_language_store()
    return {"counts": store.mistake_counts(lang), "items": store.mistakes(lang, limit)}


# ---------- setup and intro test ----------


class SetupRequest(BaseModel):
    fluent: list[str] = Field(default_factory=list, max_length=30)
    started: list[str] = Field(default_factory=list, max_length=10)
    want: list[str] = Field(default_factory=list, max_length=10)
    pet_name: str | None = Field(default=None, max_length=40)
    # Show the pet on the desktop (Mac app); None leaves the current choice.
    desktop_pet: bool | None = None
    # {lang: {skill: "weak" | "okay" | "strong"}} for the languages already started
    skills: dict[str, dict[str, str]] = Field(default_factory=dict)


class PlacementAnswer(BaseModel):
    band: int = Field(ge=0, le=20)
    known: bool


class GrammarAnswer(BaseModel):
    index: int = Field(ge=0, le=50)
    choice: str = Field(max_length=100)


class PlacementRequest(BaseModel):
    answers: list[PlacementAnswer] = Field(default_factory=list, max_length=200)
    knows_kana: dict[str, bool] | None = None
    grammar: list[GrammarAnswer] = Field(default_factory=list, max_length=50)
    fast: bool = False  # the fast track back into a dormant language


@router.get("/setup")
def get_setup():
    from deepglottt.language_learning.onboarding import setup_state

    return setup_state(get_language_store())


@router.put("/setup")
def put_setup(payload: SetupRequest):
    from deepglottt.language_learning.onboarding import save_setup

    return save_setup(
        get_language_store(),
        payload.fluent,
        payload.started,
        payload.want,
        payload.pet_name,
        payload.skills,
        payload.desktop_pet,
    )


class PetRequest(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    desktop: bool | None = None


@router.put("/pet")
def put_pet(payload: PetRequest):
    from deepglottt.language_learning.onboarding import update_pet

    return update_pet(get_language_store(), payload.name, payload.desktop)


class NsfwRequest(BaseModel):
    show: bool


@router.put("/nsfw")
def put_nsfw(payload: NsfwRequest):
    """Show crude and explicit words, or keep them (and their progress) out of sight."""
    learner = get_language_store().update_learner({"show_nsfw": payload.show})
    return {"show_nsfw": learner["show_nsfw"]}


@router.get("/{lang}/placement")
def placement(lang: str, fast: bool = False):
    from deepglottt.language_learning import refresh
    from deepglottt.language_learning.onboarding import placement_items

    with errors():
        if fast:
            return refresh.items(get_language_store(), lang)
        return placement_items(get_language_store(), lang)


@router.post("/{lang}/placement")
def submit_placement(lang: str, payload: PlacementRequest):
    from deepglottt.language_learning.onboarding import apply_placement

    with errors():
        if payload.fast:
            from deepglottt.language_learning import refresh

            return refresh.apply(
                get_language_store(), lang,
                [a.model_dump() for a in payload.answers], [g.model_dump() for g in payload.grammar],
            )  # fmt: skip
        return apply_placement(
            get_language_store(),
            lang,
            [a.model_dump() for a in payload.answers],
            payload.knows_kana,
            [g.model_dump() for g in payload.grammar],
        )


@router.delete("/{lang}/fast-track")
def leave_fast_track(lang: str):
    from deepglottt.language_learning import refresh

    with errors():
        require_language(lang)
        refresh.leave(get_language_store(), lang)
        return {"ok": True}


class ComebackRequest(BaseModel):
    keep_new_words: bool


@router.post("/{lang}/comeback")
def set_comeback(lang: str, payload: ComebackRequest):
    """While catching up after a break: keep new words coming, or pause them (the default)."""
    from deepglottt.language_learning import comeback

    with errors():
        require_language(lang)
        comeback.set_new_words(get_language_store(), lang, payload.keep_new_words)
        return {"ok": True}


# ---------- conversation practice ----------


class ChatMessage(BaseModel):
    role: Literal["user", "tutor"]
    content: str = Field(min_length=1, max_length=2000)


class ConversationRequest(BaseModel):
    # a topic, persona, exam:<exam>:<section> or lesson:<lesson id>
    topic: str = Field(default="free", max_length=120)
    messages: list[ChatMessage] = Field(default_factory=list, max_length=60)
    corrections: bool = True  # False: just a conversation, nothing corrected or logged as a mistake


@router.post("/{lang}/conversation", dependencies=NEEDS_AI)
async def conversation(lang: str, payload: ConversationRequest):
    from deepglottt.language_learning.tutor import converse

    with errors():
        store = get_language_store()
        store.ensure_seeded(lang)
        return await converse(
            store, lang, payload.topic, [m.model_dump() for m in payload.messages],
            payload.corrections,
        )  # fmt: skip


@router.get("/{lang}/personas")
def personas(lang: str):
    from deepglottt.language_learning.exams import examiner
    from deepglottt.language_learning.study_plan import exam_goal
    from deepglottt.language_learning.tutor import PERSONAS

    with errors():
        require_language(lang)
        found = list(PERSONAS.get(lang, []))
        goal = exam_goal(get_language_store(), lang)
        if goal:  # the examiner for each writing or speaking section of the learner's exam
            from deepglottt.language_learning.exams import EXAMS

            for part in EXAMS[goal["id"]]["sections"]:
                if role := examiner(lang, f"exam:{goal['id']}:{part['key']}"):
                    found.append(role)
        return {"personas": found}


# ---------- instructor: study plan, calendar, drills ----------


class PlanLanguage(BaseModel):
    code: str = Field(max_length=8)
    priority: str = Field(default="steady", pattern=r"^(focus|steady|maintain|paused)$")
    pace: float | None = Field(
        default=None, ge=0, le=7
    )  # lessons a week; None = the instructor picks
    target: dict | None = None  # {"course_id": ..., "date": "YYYY-MM-DD"}: finish that book by then
    exam: dict | None = None  # {"id": "goethe-b1", "date": "YYYY-MM-DD"}: work back from the exam
    input: str = Field(
        default="balanced", pattern=r"^(balanced|input)$"
    )  # input: mostly reading and listening
    focus: str = Field(default="", max_length=300)  # what the learner wants from this language


class PlanRequest(BaseModel):
    weeks: int = Field(default=4, ge=1, le=8)
    weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4], max_length=7)
    minutes: int = Field(default=45, ge=15, le=180)
    time: str = Field(default="19:00", pattern=r"^\d{1,2}:\d{2}$")
    tz: str = Field(default="UTC", max_length=60)
    languages: list[PlanLanguage] = Field(default_factory=list, max_length=20)


@router.get("/plan/today")
def plan_today(tz: str | None = Query(default=None, max_length=60)):
    from deepglottt.language_learning.study_plan import today_sessions

    return {"sessions": today_sessions(get_language_store(), tz)}


@router.get("/plan/setup")
def plan_setup(tz: str | None = Query(default=None, max_length=60)):
    from deepglottt.language_learning.study_plan import setup_info

    return setup_info(get_language_store(), tz)


@router.get("/plan")
def get_shared_plan(tz: str | None = Query(default=None, max_length=60)):
    from deepglottt.language_learning.study_plan import plan_view

    return plan_view(get_language_store(), tz)


@router.post("/plan")
async def make_shared_plan(payload: PlanRequest):
    from deepglottt.language_learning.study_plan import create_plan

    with errors():
        return await create_plan(get_language_store(), payload.model_dump())


@router.delete("/plan")
def delete_shared_plan(tz: str | None = Query(default=None, max_length=60)):
    from deepglottt.language_learning.study_plan import clear_plan

    clear_plan(get_language_store(), tz)
    return {"deleted": True}


@router.get("/{lang}/plan")
def get_plan(lang: str, tz: str | None = Query(default=None, max_length=60)):
    """The shared plan as seen from one language: its sessions and its textbooks."""
    from deepglottt.language_learning.study_plan import plan_view

    with errors():
        require_language(lang)
        return plan_view(get_language_store(), tz, lang)


class DoneRequest(BaseModel):
    done: bool


@router.post("/plan/sessions/{session_id}/done")
@router.post("/{lang}/plan/sessions/{session_id}/done")
def plan_session_done(session_id: str, payload: DoneRequest, lang: str | None = None):
    from deepglottt.language_learning.instructor import set_done

    result = set_done(get_language_store(), session_id, payload.done)
    if result is None:
        raise HTTPException(404, "Session not found")
    return result


class DrillRequest(BaseModel):
    topic: str | None = Field(default=None, max_length=200)
    session_id: str | None = Field(default=None, max_length=40)
    # A mix-up to drill: a language name from the mix-up list, or "lookalikes".
    mixup: str | None = Field(default=None, max_length=40)


@router.get("/{lang}/drills")
def drills(lang: str):
    from deepglottt.language_learning.instructor import recent_drills

    with errors():
        require_language(lang)
        return {"drills": recent_drills(get_language_store(), lang)}


@router.post("/{lang}/drills", dependencies=NEEDS_AI)
async def new_drill(lang: str, payload: DrillRequest):
    from deepglottt.language_learning.instructor import make_drill

    with errors():
        store = get_language_store()
        store.ensure_seeded(lang)
        return await make_drill(store, lang, payload.topic, payload.session_id, payload.mixup)


@router.get("/{lang}/mixups")
def mixups(lang: str):
    from deepglottt.language_learning.mixups import mixups as find

    with errors():
        return find(get_language_store(), lang)


@router.get("/{lang}/drills/{drill_id}")
def drill(lang: str, drill_id: str):
    from deepglottt.language_learning.instructor import get_drill

    found = get_drill(get_language_store(), drill_id)
    if found is None or found["lang"] != lang:
        raise HTTPException(404, "Drill not found")
    return found


class DrillCheck(BaseModel):
    answers: list[dict] = Field(default_factory=list, max_length=20)


@router.post("/{lang}/drills/{drill_id}/check")
def check_drill(lang: str, drill_id: str, payload: DrillCheck):
    from deepglottt.language_learning.instructor import check_drill as score

    result = score(get_language_store(), drill_id, payload.answers)
    if result is None:
        raise HTTPException(404, "Drill not found")
    return result


# ---------- forms trainer ----------


@router.get("/{lang}/forms")
def forms_overview(lang: str):
    from deepglottt.language_learning import inflection

    with errors():
        require_language(lang)
        store = get_language_store()
        store.ensure_seeded(lang)
        return inflection.overview(store, lang)


class FormSetRequest(BaseModel):
    paradigm: str = Field(min_length=1, max_length=40)
    word: str | None = Field(default=None, max_length=100)


@router.post("/{lang}/forms")
def forms_set(lang: str, payload: FormSetRequest):
    from deepglottt.language_learning import inflection

    with errors():
        require_language(lang)
        return inflection.make_set(get_language_store(), lang, payload.paradigm, word=payload.word)


class FormCheck(BaseModel):
    paradigm: str = Field(min_length=1, max_length=40)
    answers: list[dict] = Field(default_factory=list, max_length=40)


@router.post("/{lang}/forms/check")
def forms_check(lang: str, payload: FormCheck):
    from deepglottt.language_learning import inflection

    with errors():
        require_language(lang)
        return inflection.check(get_language_store(), lang, payload.paradigm, payload.answers)


@router.get("/{lang}/forms/table")
def forms_table(lang: str, word: str = Query(min_length=1, max_length=100)):
    from deepglottt.language_learning import inflection

    with errors():
        require_language(lang)
        return {"word": word, "tables": inflection.table(lang, word)}


# ---------- Japanese script track ----------


def _japanese_only(lang: str) -> None:
    require_language(lang)
    if lang != "ja":
        raise ValueError("The script track is for Japanese.")


@router.get("/{lang}/script")
def script_overview(lang: str):
    from deepglottt.language_learning import script_track

    with errors():
        _japanese_only(lang)
        return script_track.overview(get_language_store())


@router.get("/{lang}/script/char")
def script_character(lang: str, c: str = Query(min_length=1, max_length=2)):
    from deepglottt.language_learning import script_track

    with errors():
        _japanese_only(lang)
        return script_track.character(get_language_store(), c)


class ScriptPractice(BaseModel):
    char: str = Field(min_length=1, max_length=2)
    mistakes: int = Field(ge=0, le=200)


@router.post("/{lang}/script/practice")
def script_practice(lang: str, payload: ScriptPractice):
    from deepglottt.language_learning import script_track

    with errors():
        _japanese_only(lang)
        return script_track.record(get_language_store(), payload.char, payload.mistakes)


# ---------- your own material (Kindle, pasted texts, subtitles) ----------

MAX_UPLOAD = 50 * 1024 * 1024


class MaterialText(BaseModel):
    text: str = Field(min_length=1, max_length=60_000)
    title: str = Field(default="", max_length=120)
    keep: bool = False  # also keep the text as a reading


@router.post("/{lang}/material/text")
def material_text(lang: str, payload: MaterialText):
    from deepglottt.language_learning import own_material

    with errors():
        require_language(lang)
        store = get_language_store()
        result = own_material.analyze(store, lang, payload.text)
        if payload.keep:
            result["reading_id"] = own_material.keep_as_reading(
                store, lang, payload.title, payload.text, result["words"]
            )
        return result


class MaterialWords(BaseModel):
    words: list[dict] = Field(default_factory=list, max_length=200)
    source: str = Field(default="", max_length=120)


@router.post("/{lang}/material/add")
def material_add(lang: str, payload: MaterialWords):
    from deepglottt.language_learning import own_material

    with errors():
        require_language(lang)
        return own_material.add_words(get_language_store(), lang, payload.words, payload.source)


# The upload routes are plain functions: reading and matching a whole file takes seconds, so it
# happens on a worker thread and other requests go on.
def _read_upload(file: UploadFile) -> bytes:
    blob = file.file.read(MAX_UPLOAD + 1)
    if len(blob) > MAX_UPLOAD:
        raise HTTPException(413, "That file is too large.")
    return blob


@router.post("/{lang}/material/kindle")
def material_kindle(lang: str, file: UploadFile = File(...)):
    from deepglottt.language_learning import own_material

    blob = _read_upload(file)
    with errors():
        require_language(lang)
        return own_material.lookups(get_language_store(), lang, blob)


@router.post("/{lang}/material/subtitles")
def material_subtitles(lang: str, file: UploadFile = File(...)):
    from deepglottt.language_learning import own_material

    blob = _read_upload(file)
    with errors():
        require_language(lang)
        text = own_material.decode_subtitles(blob, lang)
        return {
            "file": file.filename or "",
            **own_material.subtitles(get_language_store(), lang, text),
        }


# ---------- Anki decks ----------


@router.post("/{lang}/anki/preview")
def anki_preview(lang: str, file: UploadFile = File(...)):
    from deepglottt.language_learning import anki

    blob = _read_upload(file)
    with errors():
        return anki.preview(get_language_store(), lang, blob, file.filename or "")


class AnkiImport(BaseModel):
    token: str = Field(min_length=8, max_length=64)


@router.post("/{lang}/anki/import")
def anki_import(lang: str, payload: AnkiImport):
    from deepglottt.language_learning import anki

    with errors():
        return anki.apply(get_language_store(), lang, payload.token)


@router.get("/{lang}/anki/export")
def anki_export(lang: str):
    from fastapi.responses import Response

    from deepglottt.language_learning import anki
    from deepglottt.language_learning.languages import LANGUAGES

    with errors():
        require_language(lang)
        blob, _count = anki.export(
            get_language_store(), lang, f"DeepGlottt::{LANGUAGES[lang].name}"
        )
    return Response(
        blob,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="deepglottt-{lang}.apkg"'},
    )


# ---------- writing journal ----------


class JournalEntry(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


@router.get("/{lang}/journal")
def journal_entries(lang: str):
    from deepglottt.language_learning import journal

    with errors():
        require_language(lang)
        return {"entries": journal.entries(get_language_store(), lang)}


@router.post("/{lang}/journal")
async def journal_write(lang: str, payload: JournalEntry):
    from deepglottt.language_learning import journal

    with errors():
        return await journal.write(get_language_store(), lang, payload.text)


@router.post("/{lang}/journal/{entry_id}/correct", dependencies=NEEDS_AI)
async def journal_correct(lang: str, entry_id: str):
    from deepglottt.language_learning import journal

    with errors():
        require_language(lang)
        return await journal.recorrect(get_language_store(), entry_id)


# ---------- lesson tests ----------


class LessonTestRequest(BaseModel):
    scope: Literal["lesson", "so_far"] = "so_far"
    lesson_id: str | None = Field(default=None, max_length=80)
    session_id: str | None = Field(default=None, max_length=40)


@router.get("/{lang}/tests")
def lesson_tests(lang: str):
    from deepglottt.language_learning import lesson_tests as tests

    with errors():
        require_language(lang)
        store = get_language_store()
        return {
            "tests": tests.recent_tests(store, lang),
            "queued": tests.waiting_tests(store, lang),
            **tests.overview(store, lang),
        }


@router.post("/{lang}/tests", dependencies=NEEDS_AI)
async def new_lesson_test(lang: str, payload: LessonTestRequest):
    from deepglottt.language_learning.lesson_tests import make_test

    with errors():
        return await make_test(
            get_language_store(), lang, payload.scope, payload.lesson_id, payload.session_id
        )


@router.get("/{lang}/tests/{test_id}")
def lesson_test(lang: str, test_id: str):
    from deepglottt.language_learning.lesson_tests import get_test

    found = get_test(get_language_store(), test_id)
    if found is None or found["lang"] != lang:
        raise HTTPException(404, "Test not found")
    return found


@router.post("/{lang}/tests/{test_id}/check")
async def check_lesson_test(lang: str, test_id: str, payload: DrillCheck):
    from deepglottt.language_learning.lesson_tests import check_test, get_test

    store = get_language_store()
    found = get_test(store, test_id)
    if found is None or found["lang"] != lang:
        raise HTTPException(404, "Test not found")
    return await check_test(store, test_id, payload.answers)


# ---------- graded reading ----------


class ReadingRequest(BaseModel):
    topic: str | None = Field(default=None, max_length=200)
    session_id: str | None = Field(default=None, max_length=40)
    continue_from: str | None = Field(default=None, max_length=40)  # the next part of its series


@router.get("/{lang}/readings")
def readings(lang: str):
    from deepglottt.language_learning.graded_reading import recent_readings

    with errors():
        require_language(lang)
        return {"readings": recent_readings(get_language_store(), lang)}


@router.post("/{lang}/readings", dependencies=NEEDS_AI)
async def new_reading(lang: str, payload: ReadingRequest):
    from deepglottt.language_learning.graded_reading import make_reading

    with errors():
        store = get_language_store()
        store.ensure_seeded(lang)
        return await make_reading(
            store, lang, payload.topic, payload.session_id, payload.continue_from
        )


@router.get("/{lang}/readings/{reading_id}")
def reading(lang: str, reading_id: str):
    from deepglottt.language_learning.graded_reading import get_reading

    found = get_reading(get_language_store(), reading_id)
    if found is None or found["lang"] != lang:
        raise HTTPException(404, "Reading not found")
    return found


@router.post("/{lang}/readings/{reading_id}/check")
def check_reading(lang: str, reading_id: str, payload: DrillCheck):
    from deepglottt.language_learning.graded_reading import check_reading as score

    result = score(get_language_store(), reading_id, payload.answers)
    if result is None:
        raise HTTPException(404, "Reading not found")
    return result


# ---------- listening ----------


class ListeningRequest(BaseModel):
    focus: str | None = Field(default=None, max_length=200)


class ListeningAnswer(BaseModel):
    index: int = Field(ge=0, le=50)
    answer: str = Field(default="", max_length=500)


@router.get("/{lang}/listening")
def listening_sets(lang: str):
    from deepglottt.language_learning.listening import recent_sets

    with errors():
        return {"sets": recent_sets(get_language_store(), lang)}


@router.post("/{lang}/listening")
async def new_listening(lang: str, payload: ListeningRequest):
    from deepglottt.language_learning.listening import make_set

    with errors():
        store = get_language_store()
        store.ensure_seeded(lang)
        return await make_set(store, lang, payload.focus)


@router.get("/{lang}/listening/{set_id}")
def listening_set(lang: str, set_id: str):
    from deepglottt.language_learning.listening import get_set

    found = get_set(get_language_store(), set_id)
    if found is None or found["lang"] != lang:
        raise HTTPException(404, "Listening set not found")
    return found


@router.post("/{lang}/listening/{set_id}/check")
def check_listening(lang: str, set_id: str, payload: ListeningAnswer):
    from deepglottt.language_learning.listening import check

    with errors():
        result = check(get_language_store(), set_id, payload.index, payload.answer)
    if result is None:
        raise HTTPException(404, "Listening set not found")
    return result


class QueueWords(BaseModel):
    lexeme_ids: list[str] = Field(default_factory=list, max_length=40)


@router.post("/{lang}/readings/queue")
def queue_reading_words(lang: str, payload: QueueWords):
    from deepglottt.language_learning.graded_reading import queue_words

    with errors():
        require_language(lang)
        return {"queued": queue_words(get_language_store(), lang, payload.lexeme_ids)}


# ---------- speaking ----------


@router.get("/speech/status")
def speech_status():
    from deepglottt.language_learning import speech

    speech.warm_up()  # the first visit to a speaking screen loads (or downloads) the model
    return speech.status()


@router.post("/{lang}/speech")
def recognize_speech(
    lang: str,
    audio: UploadFile = File(...),
    expected: str | None = Form(default=None, max_length=4000),
):
    from deepglottt.language_learning import speech

    with errors():
        data = audio.file.read(speech.MAX_BYTES + 1)
        try:
            result = speech.transcribe(data, lang)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        if expected:
            result["comparison"] = speech.compare(expected, result["text"], lang)
        return result


@router.post("/speech/command")
def speech_command(
    audio: UploadFile = File(...),
    language: str = Form(min_length=2, max_length=5),
    words: str = Form(max_length=4000),
):
    """A spoken grade for hands-free review; ``words`` is JSON {command: [words, ...]}."""
    import json

    from deepglottt.language_learning import speech

    with errors():
        try:
            vocabulary = json.loads(words)
        except ValueError as exc:
            raise ValueError("Bad command words.") from exc
        if not isinstance(vocabulary, dict):
            raise ValueError("Bad command words.")
        vocabulary = {
            str(k): [str(w)[:40] for w in v][:8]
            for k, v in vocabulary.items()
            if isinstance(v, list)
        }
        data = audio.file.read(speech.MAX_BYTES + 1)
        try:
            return speech.command(data, language.split("-")[0].lower(), vocabulary)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc


# ---------- ears and mouth: shadowing, minimal pairs ----------


@router.get("/{lang}/shadowing")
def shadowing(lang: str):
    from deepglottt.language_learning import ears

    with errors():
        return ears.shadowing(get_language_store(), lang)


class ShadowResult(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    score: float = Field(ge=0, le=1)


@router.post("/{lang}/shadowing")
def shadowing_result(lang: str, payload: ShadowResult):
    from deepglottt.language_learning import ears

    with errors():
        return ears.record_shadowing(get_language_store(), lang, payload.text, payload.score)


@router.get("/{lang}/pairs")
def pair_contrasts(lang: str):
    from deepglottt.language_learning import ears

    with errors():
        return {"contrasts": ears.contrasts(get_language_store(), lang)}


@router.get("/{lang}/pairs/set")
def pair_set(lang: str, contrast: str | None = Query(default=None, max_length=40)):
    from deepglottt.language_learning import ears

    with errors():
        return ears.pair_set(get_language_store(), lang, contrast)


class PairAnswers(BaseModel):
    contrast: str = Field(min_length=1, max_length=40)
    answers: list[dict] = Field(default_factory=list, max_length=50)


@router.post("/{lang}/pairs")
def pair_answers(lang: str, payload: PairAnswers):
    from deepglottt.language_learning import ears

    with errors():
        return ears.record_pairs(get_language_store(), lang, payload.contrast, payload.answers)


# ---------- concepts ----------


class ConceptRequest(BaseModel):
    concept: str = Field(min_length=1, max_length=60)


@router.get("/concepts")
def concepts(
    q: str = Query(default="", max_length=60),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=40, ge=1, le=100),
):
    return service.concepts(get_language_store(), q, offset, limit)


@router.get("/concepts/review")
def concept_review(limit: int = Query(default=10, ge=1, le=50)):
    return service.concept_review(get_language_store(), limit)


@router.post("/concepts/study")
def study_concept(payload: ConceptRequest):
    with errors():
        return service.study_concept(get_language_store(), payload.concept)


# ---------- textbook courses (v0.5) ----------

MAX_PDF_BYTES = 1024 * 1024 * 1024  # textbooks with many pictures run to hundreds of MB
PDF_CHUNK = 8 * 1024 * 1024


class LessonEdit(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=600)
    objectives: list[str] | None = Field(default=None, max_length=10)
    vocabulary: list[dict] | None = Field(default=None, max_length=60)


class ExerciseAnswer(BaseModel):
    index: int = Field(ge=0, le=50)
    answer: str | None = Field(default=None, max_length=400)
    self: bool | None = None


class ExerciseRequest(BaseModel):
    answers: list[ExerciseAnswer] = Field(default_factory=list, max_length=20)


def _courses_folder():
    from deepglottt.services.path_service import get_path_service

    return get_path_service().get_workspace_dir() / "languages" / "courses"


def _course_or_404(course_id: str) -> dict:
    course = get_language_store().course(course_id)
    if course is None:
        raise HTTPException(404, "Course not found.")
    return course


def _lesson_or_404(course_id: str, lesson_id: str) -> dict:
    lesson = get_language_store().lesson(lesson_id)
    if lesson is None or lesson["course_id"] != course_id:
        raise HTTPException(404, "Lesson not found.")
    return lesson


@router.get("/weekly-review")
async def weekly_review(
    week: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    tz: str | None = Query(default=None, max_length=64),
):
    """The instructor's review of one Monday–Sunday week (default: the last finished one)."""
    from datetime import date

    from deepglottt.language_learning.weekly_review import weekly_review as review

    try:
        day = date.fromisoformat(week) if week else None
    except ValueError as exc:
        raise HTTPException(422, "Not a date.") from exc
    return await review(get_language_store(), tz, day)


@router.get("/textbook-progress")
def textbook_progress():
    """Per studied language: the textbook in progress, lessons done and the next lesson."""
    from deepglottt.language_learning.textbook_progress import textbook_progress as compute

    return compute(get_language_store())


@router.post("/{lang}/courses", dependencies=NEEDS_AI)
async def upload_course(lang: str, file: UploadFile = File(...)):
    import uuid

    from deepglottt.language_learning.courses import ensure_processing
    from deepglottt.language_learning.languages import require_language

    with errors():
        require_language(lang)
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Upload a PDF textbook.")
    course_id = uuid.uuid4().hex[:12]
    folder = _courses_folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{course_id}.pdf"
    # Copied to disk in pieces, so a large book never sits in memory whole.
    size = 0
    try:
        with path.open("wb") as out:
            while chunk := await file.read(PDF_CHUNK):
                if size == 0 and not chunk.startswith(b"%PDF"):
                    raise HTTPException(400, "That file isn't a PDF.")
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise HTTPException(413, "That PDF is larger than 1 GB.")
                out.write(chunk)
        if size == 0:
            raise HTTPException(400, "That file isn't a PDF.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    title = (file.filename or "Textbook").rsplit(".", 1)[0][:120]
    store = get_language_store()
    course = store.create_course(course_id, lang, title, str(path))
    ensure_processing(store, course_id)
    return {k: v for k, v in course.items() if k != "path"}


@router.get("/{lang}/courses")
async def list_courses(lang: str):
    from deepglottt.language_learning.courses import ensure_processing

    store = get_language_store()
    rows = store.courses(lang)
    for row in rows:
        ensure_processing(store, row["id"])  # resume after a restart
    return {"courses": rows}


@router.get("/courses/{course_id}")
def get_course(course_id: str):
    course = _course_or_404(course_id)
    store = get_language_store()
    lessons = store.lessons(course_id)
    statuses = store.statuses(
        [
            v["lexeme_id"]
            for row in lessons
            for v in ((row["data"] or {}).get("vocabulary") or [])
            if v.get("lexeme_id")
        ]
    )
    for lesson in lessons:
        for item in (lesson["data"] or {}).get("vocabulary") or []:
            item["status"] = statuses.get(item.get("lexeme_id"), "new")
    return {"course": {k: v for k, v in course.items() if k != "path"}, "lessons": lessons}


@router.delete("/courses/{course_id}")
def delete_course(course_id: str):
    from pathlib import Path

    from deepglottt.language_learning import courses as course_module

    course = _course_or_404(course_id)
    course_module.cancel_course(course_id)
    get_language_store().delete_course(course_id)
    # Only ever a file in the courses folder: a restored backup could name any path.
    (_courses_folder() / Path(course["path"]).name).unlink(missing_ok=True)
    return {"deleted": course_id}


@router.put("/courses/{course_id}/lessons/{lesson_id}")
def edit_lesson(course_id: str, lesson_id: str, payload: LessonEdit):
    from deepglottt.language_learning.courses import link_vocabulary

    lesson = _lesson_or_404(course_id, lesson_id)
    course = _course_or_404(course_id)
    data = dict(lesson["data"] or {})
    changes = payload.model_dump(exclude_unset=True)
    if "vocabulary" in changes:
        items = [
            {
                "word": str(v.get("word", "")).strip()[:60],
                "meaning": str(v.get("meaning", "")).strip()[:160],
            }
            for v in changes.pop("vocabulary") or []
            if str(v.get("word", "")).strip()
        ]
        data["vocabulary"] = link_vocabulary(get_language_store(), course["lang"], course_id, items)
    data.update({k: v for k, v in changes.items() if v is not None})
    get_language_store().update_lesson(
        lesson_id, data=data, title=data.get("title", lesson["title"])
    )
    return get_language_store().lesson(lesson_id)


@router.get("/courses/{course_id}/lessons/{lesson_id}/compare")
async def compare_lesson_grammar(course_id: str, lesson_id: str):
    """The lesson's grammar compared with the learner's other languages (WALS facts)."""
    from deepglottt.language_learning.grammar_compare import lesson_comparison

    lesson = _lesson_or_404(course_id, lesson_id)
    course = _course_or_404(course_id)
    return await lesson_comparison(get_language_store(), lesson, course["lang"])


@router.post("/courses/{course_id}/lessons/{lesson_id}/study")
def study_lesson(course_id: str, lesson_id: str):
    lesson = _lesson_or_404(course_id, lesson_id)
    ids = [
        v["lexeme_id"] for v in (lesson["data"] or {}).get("vocabulary") or [] if v.get("lexeme_id")
    ]
    return {"queued": get_language_store().queue(ids)}


@router.post("/courses/{course_id}/lessons/{lesson_id}/retry")
async def retry_lesson(course_id: str, lesson_id: str):  # async: the worker needs the loop
    from deepglottt.language_learning.courses import ensure_processing

    _lesson_or_404(course_id, lesson_id)
    store = get_language_store()
    store.update_lesson(lesson_id, status="pending", error=None)
    store.update_course(course_id, status="extracting", error=None)
    ensure_processing(store, course_id)
    return {"retrying": lesson_id}


@router.post("/courses/{course_id}/lessons/{lesson_id}/check")
def check_exercises(course_id: str, lesson_id: str, payload: ExerciseRequest):
    from datetime import UTC, datetime

    from deepglottt.language_learning.courses import score_exercises

    lesson = _lesson_or_404(course_id, lesson_id)
    if not lesson["data"]:
        raise HTTPException(409, "This lesson isn't ready yet.")
    result = score_exercises(lesson, [a.model_dump() for a in payload.answers])
    best = max(result["score"], (lesson["progress"] or {}).get("score", 0))
    progress = {
        "score": best,
        "passed": best >= 0.8,
        "attempts": (lesson["progress"] or {}).get("attempts", 0) + 1,
        "at": datetime.now(UTC).isoformat(),
    }
    get_language_store().update_lesson(lesson_id, progress=progress)
    return {**result, "progress": progress}
