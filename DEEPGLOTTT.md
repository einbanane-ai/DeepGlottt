# DeepGlottt

DeepGlottt is a self-hosted, multilingual language-learning platform. Its learning concept
follows [Polyglott](https://github.com/AGFarms/polyglott) (MIT): you learn a new language through
*all* the languages you already know, using cognate networks, grammar bridges and false-friend warnings.

Language-learning code lives in `deepglottt/language_learning/` (backend) and
`web/features/languages/` (pages).

## Example learner profile (what the app was designed around)

| Language | Level | Starting mode |
|---|---|---|
| English | Native | Main language for explanations and the base for cognates |
| German | Semi-fluent but rusty (~B1–B2) | **Reactivation**: diagnostic test first, then fill grammar gaps (cases, word order), speaking/writing practice |
| French | Used to be fluent, dormant for years | **Reactivation**: recognition comes back fast; focus on production, verb tenses/moods and idiom recall |
| Polish | Beginner | **Foundation**: pronunciation/orthography, cases from zero; bridge through German (shared loanwords, cases as a familiar idea) |
| Japanese | Beginner | **Foundation**: kana → kanji; bridge through English loanwords written in katakana (gairaigo) and German/French ones (アルバイト, アンケート) |

The cross-language links that matter most for this learner: English↔French (Latin/Norman
vocabulary), English↔German (Germanic core), German→Polish (loanwords, a case system already
learned), and English/German/French→Japanese gairaigo. These four pairs set which cognate data
v0.4 seeds first.

## Repository layout

| Path | What it is |
|---|---|
| `deepglottt/` | Backend: FastAPI app, agent runtime, module system |
| `deepglottt/language_learning/` | Decks, FSRS review, tutor, intro test, courses, instructor |
| `web/` | Next.js frontend; language pages in `web/features/languages/` |
| `apps/desktop/` | DeepGlottt for Mac (Tauri): the whole app on one computer, set up by a few questions |
| `apps/mac/` | DeepGlottt.app (companion for a server): the app window, the model + Claude bridge while it's open, and Glotti, the desktop pet (stays when the window closes, if it's on) |
| `deploy/pi/` | Docker Compose for the Raspberry Pi |
| `docs/` | The website, served by GitHub Pages from `main` |
| `third_party/polyglott/` | The Polyglott spec, kept under its MIT license |

Git: public repo `einbanane-ai/DeepGlottt`, one branch, `main`.

## Roadmap

Revised 2026-11-19: build the daily habit first, on checked dictionary data, and add the AI
tutor on top. Everything before v0.4 works without an LLM.

### v0.1: Foundation *(done)*
- [x] Backend (Python 3.14 venv) and frontend (`npm run build`), own branding in the UI and all 13 locales
- [x] Polyglott spec copied in with attribution
- [x] Private GitHub repo, arm64 Docker image running on the Pi (see *Deploying to the Pi*)

### v0.2: Vocabulary + FSRS review *(done)*
- [x] `languages` module (`deepglottt/modules/manifests/languages.json`) mounted at `/api/languages`
- [x] Seed decks: ~3,000 most frequent words per language from Wiktionary + wordfreq,
      with gender, IPA, audio links, word forms, examples and etymology. Japanese adds readings,
      furigana, and a 92-card kana deck first. (`scripts/build_language_seed.py`)
- [x] FSRS scheduling (`fsrs` 6.x, 90% target retention); per-language profile (level,
      beginner/refresher mode, new words per day, goal)
- [x] `/languages` dashboard (now the home page): due/new counts, progress, streak, 4-week activity
- [x] `/languages/<code>`: review session (Space to reveal, 1–4 to rate, "I already know this",
      skip), word browser with search and filters, and profile settings
- [x] Deployed on the Pi: http://raspberrypi.local:8486 (and over Tailscale on the same port)

### v0.3: Cognate cards (Polyglott) *(done)*
Each word carries `links`, built at seed time from Wiktionary etymologies (templates and links)
by `link_decks()` in `scripts/build_language_seed.py`:
- [x] **Borrowed from** a language you know or learn (Polish *kuchnia* ← German *Küche*, Japanese
      カメラ ← English *camera*), linked to that word when it's in your deck
- [x] **English cognates**: same meaning (*Mutter* = mother) or a related memory hook (*Zeit* ~ tide,
      *klein* ~ clean)
- [x] **False friends**: look-alikes with another meaning (*bekommen* ≠ become, *Kind* ≠ kind,
      French *pain* ≠ pain, Polish *data* ≠ data, マンション ≠ mansion)
- [x] **Shared with your other languages**: same ancestor (*Mutter* ~ *mère* ~ *matka*,
      *Nacht* ~ *nuit* ~ *noc*), with your progress on each related word
- [x] **Look-alikes between your decks** that are unrelated, and the **Latin/Greek root** (*eau* ← *aqua*)
- [x] Card "connections" section, word-list filters (false friends, same in English, borrowed,
      in your other languages, look-alikes), dashboard counts
- Rules that keep the noise down: a shared Proto-Indo-European root, or an ancestor only mentioned
  in a page link, counts only when the meanings overlap. A cognate is a *false friend* only when its
  spelling is close (≥ 0.7). Spelling look-alikes must be common English words (zipf ≥ 3.9) and not
  far more frequent in the source language (drops *der*/*und*). Accented words and first names are skipped.
- Later: ~~false friends *between* target languages based on meaning~~ (v1.3); teach
  same-in-English words first for beginners.

### v0.4: AI tutor (local models, see *Local AI*)
- [x] Local model stack: Mac Gemma 4 12B + Pi Gemma 4 E2B/EmbeddingGemma, gateway with fallback,
      AI status chip
- [x] **Claude tier** (2026-11-19): DeepGlottt.app runs `apps/mac/claude_bridge.py` while it's open;
      the Pi sends explanations and sentence checks to one tool-free `claude -p --model haiku` per request
      (the Mac's Claude Code login: subscription, not API credits), local models as fallback. Reason: Gemma 4
      E2B on the Pi got grammar facts wrong (*bekommen* "separable", 食べる "godan"); Claude got them right in
      ~2–12 s. Explanations record their source and a local one is replaced by Claude's when the bridge is up.
      The Mac's Claude sign-in expires periodically (`claude auth login` renews it).
- [x] **Explain** and **Practice** on every card; **Mistakes** tab (by type, by interfering language, recent fixes)
- [x] **Setup questions** (`/languages/welcome`): fluent (any of 27), started (with an intro test), want to
      learn; pet name. The dashboard redirects there until setup is done.
- [x] **Intro test**: vocabulary bands of the 3,000-word deck, "know it?" + reveal, stops when two bands go
      badly; sets the level, marks known bands (without using up the daily new-word budget); kana check
      for Japanese. No AI needed.
- [x] **Companion pet** on the home screen: fed by reviews (20/day), moods follow the streak, scarf at 7
      days, crown at 30
- [x] **Talk** tab: topic → the tutor opens, replies at your level with translation (romaji for Japanese) and
      corrects each message (logged to Mistakes); Claude first, local main model as fallback
- [x] **Concepts** (`/languages/concepts`): ~400 ideas grouped across the four decks by exact English meaning;
      "Study together" queues the words ahead of frequency order
- [x] Concept cleanup: exact first meaning only, grouped by part of speech (no reminders outside the app: not wanted)

### Polyglott, point by point
| Polyglott spec | DeepGlottt |
|---|---|
| Pick your known languages from a dropdown | Setup question 1 (27 languages) |
| Pick a target | Setup questions 2–3 (languages with a deck) |
| Each word shows its cognates in every language you speak | Cards show cognates in your fluent languages (decks keep cognates for 23 languages) plus your other decks |
| False-friend warnings | ✓ English look-alikes, unrelated look-alikes between your decks |
| Short etymology line with the shared root | Origin line + Latin/Greek root on each card |
| "I knew this / I didn't", Leitner 32-day queue | FSRS (its successor), plus "I already know this" |
| Concept-based decks | ✓ Concepts page + "Study together" |
| Data from Wiktionary, WALS, PanLex | Wiktionary ✓; WALS ✓ (grammar notes); PanLex not used yet |

### v0.5: Textbook → course *(done)*
`deepglottt/language_learning/courses.py`, **Course** tab on each language page. Turns an existing textbook into lessons cheaply.
- [x] Upload a PDF; split into lessons without AI (the PDF outline, then "Lesson 3 / Lekcja 3 / 第3課"
      headings, then 8-page chunks); scanned PDFs without a text layer are rejected with a clear message
- [x] One lean prompt per lesson (Claude via the Mac bridge, local main model as fallback), in the
      background, resumed after restarts: summary, objectives, grammar points, vocabulary, 6 exercises
- [x] Vocabulary links to the deck; new words become textbook cards (kept by seed refreshes, removed
      with the course); "Study these words" queues them
- [x] Exercises: choice and fill-in checked, translations self-marked; best score, pass at 80%; lessons editable
- Measured: a 6-page, 3-lesson demo book was ready in 46 s with Claude; lesson content was accurate and
  grounded in the text (Polish *mieć* + accusative), 9 of 11 vocabulary words matched the existing deck.

### v0.6: Instructor mode *(done)*
`deepglottt/language_learning/instructor.py`, **Instructor** tab on each language page, **Today's plan** on the dashboard.
- [x] The tutor is now the **instructor**. Pick study days, minutes per day, a start time, weeks and an optional
      focus; it reads your levels (vocabulary and grammar), skill ratings, mistake log and open textbook lessons
      and writes a week-by-week plan (Claude, else the local main model, else a rule-based plan)
- [x] Each study day = a 10-minute review + one activity: a textbook lesson, a Talk session (topic or persona),
      or a grammar drill. Every session goes on a per-language calendar ("German study plan") with a link that
      opens it; sessions tick themselves off (10+ reviews that day, lesson passed, a conversation that day,
      drill passed) and the calendar event gets a ✓. Replanning replaces only future, unfinished sessions
- [x] **Grammar drills**: six exercises (choice, fill-in, translation) on one point, from the plan, from a
      mistake type ("Drill" in the Mistakes tab), or any topic you type
- [x] **Talk personas**: role-play partners per language (a baker in Hamburg, a barista in Kraków, an
      innkeeper in Kyoto, …) who stay in character
- [x] **Graded reading** (`graded_reading.py`, **Read** tab): a short text at your level (≈60 words at A0 up to
      ≈300 at C2) written from the words you've started plus the next 5 from your deck, with an English
      translation (romaji for Japanese), a glossary behind every highlighted word (tap: meaning, your progress,
      "Add to my reviews") and 3 comprehension questions (2 right = understood). The instructor schedules
      reading days too

### Textbooks: scanned books and smarter splitting (2026-11-22)
- PDFs up to 1 GB, copied to disk in pieces.
- Scanned books (pages that are only pictures): OCR with PyMuPDF's built-in Tesseract engine and the
  `tesseract-ocr-*` language files from the Docker image, in 3 worker programs
  (`python -m deepglottt.language_learning.courses ocr …`; MuPDF can't OCR on two threads). Pages are
  rendered at a fixed 1800 px width, since scans often claim huge page sizes. The course list shows
  "reading scanned pages (40 of 164)". About 1 s per page on a Mac, a few on the Pi.
- Without a PDF outline, Claude (Sonnet, through the Mac bridge) reads the first 500 characters of
  every page and names the lesson openers; it asks up to 3 times and keeps what most answers agree on.
  Offline, the old heading search / page chunks still work.

### Textbooks: book series, workbooks and whole chapters (2026-11-23)
- PDF outlines that are only the publisher's file names (`DO01_3-12-607169_006_077_KB.pdf`) or that
  lump whole books together (an outline "lesson" over 40 pages) are ignored; Claude splits those books.
- After splitting, Claude (Sonnet) labels every part once: course chapter, workbook chapter, review /
  exam unit, or front/back matter. Front matter, grammar appendices, word lists and credits are
  dropped; titles are the printed number and name ("3. In Hamburg"); in a book that bundles a course
  book and its workbook, each workbook chapter ("3. In Hamburg (workbook)") follows its course chapter,
  and review units ("Plattform 2") stay after the chapter they follow. An unusable answer keeps the split.
- Claude gets up to 45k characters per lesson (a whole chapter, including the grammar summary at its
  end); the local fallback model still gets 14k.
- One background worker per database prepares books one at a time, oldest upload first, two lessons at
  a time (the Mac bridge's two slots), so the first book of a series is ready first.

### Dutch (2026-11-23)
- Fifth deck language: `nl` (Nederlands), 3000 words from Wiktionary + wordfreq, `de`/`het` articles
  (Wiktionary's common gender `c` is a `de` word), tutor guidance, four Talk personas, starter grammar,
  ten intro-test grammar items, OCR (`tesseract-ocr-nld`) and "Les 3" / "Hoofdstuk 3" headings.
- All five decks are built in one run so they link to each other (German has ~1,400 links to Dutch).
- Dutch frequency fix: a surface that is itself a function word or adverb keeps its own frequency
  ("in", "maar", "niet" instead of the rare verbs innen, maren, nieten). Dutch only: in German and
  Polish the inflected reading is often the common one.

### v0.7: Speaking (done)
- **Listen:** a speaker button on words without a recording, example sentences, reading paragraphs and
  instructor replies. Uses the device's own voices (`web/features/languages/lib/speech.ts`); press it
  again right after for a slower take.
- **Speak:** the microphone records a short clip and `deepglottt/language_learning/speech.py` turns it
  into text with faster-whisper (`base`, int8, about 2 s per sentence on the Pi; nothing leaves the Pi). Talk uses it to
  answer by voice; Read uses it to read a paragraph aloud, marking each word heard / nearly / missed.
- Browsers only allow the microphone over https, so the Pi also serves the app on the tailnet with
  `tailscale serve --bg --https=8487 http://127.0.0.1:8486` (`DEEPGLOTTT_SECURE_URL`). On plain http
  the microphone offers a link to that address. The model downloads to
  `data/user/workspace/languages/whisper` on first use.

### v1.0: Platform
Analytics (retention, common mistakes, grammar mastery), a polished interface, an installable phone app (PWA).

- **Progress tab** (done): `deepglottt/language_learning/analytics.py`, `GET /api/languages/{lang}/progress`,
  `web/features/languages/components/Progress.tsx`. Computed from what is already recorded, nothing new
  is stored:
  - *Activity:* reviews per day for 12 weeks, streak and best streak, study time (each card counts at
    most a minute, so an idle card isn't an hour of study).
  - *Retention:* share of memory tests passed (rating above "Again"). A memory test is a review that
    isn't a card's first showing and comes at least 20 h after the previous one; it is "mature" when
    the gap was 21 days or more. Weekly line with the 90% target.
  - *Vocabulary growth* (words started per week, running total) and a 14-day *forecast* of due cards.
  - *Grammar mastery:* every grammar point from ready textbook lessons and drills, with the best score
    (mastered ≥ 90%, solid ≥ 80%, practising below, or not practised yet), plus grammar mistake types
    this month against the month before.
  - *Recurring mistakes:* the same correction needed more than once.
- **Listen tab** (done): `deepglottt/language_learning/listening.py`, `/api/languages/{lang}/listening`.
  Sets of 8 sentences at the learner's level, mostly from started words (Claude, else the local model,
  else sentences from the learner's graded readings). The device voice reads each one; the typed or
  spoken answer is marked word by word with `speech.compare` (Japanese also accepts kana). Results live
  in the `listening` table and show on Progress.
- **Mix-ups** (done): `deepglottt/language_learning/mixups.py`, `GET /api/languages/{lang}/mixups`.
  Mistakes the tutor traced to another language, grouped by that language, and look-alike words
  (deck links `false_friend` / `look_alike` to a language the learner speaks or studies; content words
  of 4+ letters). Both become drills (`POST /drills` with `mixup`), from the Mistakes tab.
- **Lesson tests** (done): `deepglottt/language_learning/lesson_tests.py`, `/api/languages/{lang}/tests`.
  Tests on the current textbook lesson or the last (up to 8) lessons so far, written from the lessons'
  grammar, examples and vocabulary, by Claude only (through the Mac bridge; the Pi's model wrote wrong
  questions, so with the Mac app closed no test is written and the learner is asked to open it). Every question names its lesson and grammar point. Choice/fill answers are
  checked exactly; typed translations are marked by Claude (any correct translation counts); with the Mac off the
  learner compares with the model answer and marks them, never the Pi's model. Results give a score per grammar point (weak points
  link to a drill), feed the Progress grammar list, and the first attempt's errors go to the mistake log.
  The study plan now sees each lesson's grammar and words, builds drills/talks/readings around the latest
  lesson, and schedules `test` sessions after every two or three lessons (`?tab=course&test=<session>`).
- **First-run tour** (done): `web/features/languages/tour.ts` + `components/Tour.tsx`; 19 steps across
  the app, started once after the welcome setup, replayable from the guide.
- **Installable app** (done): `web/app/manifest.ts`, icons in `web/public/pwa/`, `web/public/sw.js`
  (caches only the build's static files and an offline page; pages and `/api` always come live from the
  Pi), registered by `web/components/ServiceWorker.tsx` on https only. On a phone the Languages page shows
  how to install it (`InstallApp.tsx`): Android's install prompt, iPhone's Share → Add to Home Screen,
  or a link to the https address (`DEEPGLOTTT_SECURE_URL`) when opened over plain http.

### v1.1: Smarter and lighter *(done, 2026-11-24)*
- **Personal review timing:** `deepglottt/language_learning/srs_tuning.py`. After 400 long-term
  reviews in a language (a review on a later day than the one before; refit every 200 more), the
  `fsrs-rs-python` optimizer (Rust, no PyTorch) fits that learner's 21 FSRS parameters on a worker
  thread, triggered from the review endpoint. They are stored in `srs_tuning` and used only when their
  log loss on the same history beats the defaults. Progress shows whether timing is personal yet.
- **Offline review:** `web/features/languages/offline.ts`. The Review tab saves a pack per language
  (`GET /{lang}/offline-pack`: due within 24 h + today's new words). The offline page
  (`OfflineReview.tsx`) reviews it; ratings wait in an outbox with their time and are sent as
  `POST /{lang}/review` with `reviewed_at` (applied at that time; skipped if the card was reviewed
  since; refused after 14 days). `sw.js` re-caches the offline page every 6 h so new builds reach it.
- **Queued lesson tests:** asked for while the Claude bridge is down, a test goes into
  `queued_tests`; a worker started with the app checks every minute and writes waiting tests once
  Claude answers. The Course tab says a test is waiting and refreshes.
- **Language-aware chat starters:** `deepglottt/language_learning/starters.py` feeds the next textbook
  lesson, recent mistakes and slipping words into the chat's starter suggestion.
- **Lighter language page:** tabs and the markdown renderer load on demand (page JS 688 → 410 KB);
  `web/scripts/route_budgets.mjs` (`npm run perf:check`) guards the real pages.
- **Pi task model stays loaded:** the gateway loads `gemma4:e2b` at startup
  (`DEEPGLOTTT_PI_WARM_MODELS`) and Ollama keeps it (`OLLAMA_KEEP_ALIVE=-1`). A cold load from disk
  took over 25 s, longer than title/hint/suggestion timeouts, and a timed-out call aborted the load.
- Unreachable code removed (old label-protocol loop, unused LLM helpers, knowledge-base upload routes).

### v1.2: One plan for all your languages *(done, 2026-12-15)*
Today each language has its own plan (`instructor.py`: own days, minutes, 19:00 default, own calendar),
made without knowing about the others: four languages mean four sessions at the same hour and no limit
on total time. Rework it into one plan for the learner, with lesson and course plans inside it.
- [x] **One weekly time budget**, split across languages by a priority the learner sets (e.g. German
      40 %, Polish 30 %, Japanese 20 %, French 10 %). Each language is *focus*, *steady* or *maintain*
      (review plus an occasional talk or reading, for a strong or dormant language), or paused.
- [x] **One calendar** ("DeepGlottt study plan"), sessions back to back without overlaps: all reviews
      first, then the day's activities. The per-language calendars are replaced.
- [x] **Review load across languages:** daily new words per language are set from the FSRS forecast
      so the total review time stays inside the budget; a language whose retention slips gets more time.
- [x] **Interference rules:** close pairs (German/Dutch, and any pair the mix-up log shows the learner
      confusing) don't get new grammar on the same day or back to back, unless the session is a planned comparison.
- [x] **Course plans:** every textbook gets a pace (lessons per week) or a target date ("Book A1.2
      by March"), shown on one timeline of all courses; lesson tests are scheduled per course.
- [x] **Rebalance weekly** from what happened (missed sessions, scores, retention) without rewriting
      finished days; the weekly review (v1.4) explains the changes.
- [x] Migration: existing per-language plans and their calendar events become the new plan.

Built (`deepglottt/language_learning/study_plan.py`, page `/languages/plan`):
- One `study_plan` row (settings, per-language priority/share/new-word limit/review minutes, warnings,
  change log) over the existing `plan_sessions` table, which gained `start_time`. Endpoints:
  `GET/POST/DELETE /api/languages/plan`, `GET /plan/setup`, `GET /plan/today`,
  `POST /plan/sessions/{id}/done`; `GET /{lang}/plan` is the shared plan seen from one language.
- Review load: `due_per_day` (cards due in the next 14 days) and the learner's median seconds per card
  (default 10 s until 30 reviews); each daily new word counts as 6 cards a day. Reviews may take half
  the day; the language with the most new words for its priority weight gives one up until they fit.
  The limit is applied where new cards are handed out (`service.language_summary`), never above the
  learner's own setting. Maintain and paused languages get no new words.
- Activities: what's left of the day is split into 15–25 min sessions, shared by weight (focus 3,
  steady 2, maintain 1) with largest remainders; a textbook pace or target date claims its lesson
  sessions (plus a test per two lessons) first and reports a `pace_short` warning when time runs out.
- Interference: German/Dutch plus any pair with 3+ mix-up mistakes. Days are assigned so those pairs
  avoid sharing a day; if both still have grammar (lesson/drill) on one day, the lower-priority
  language swaps it with its own later talk/reading. Within a day they are never back to back.
- Activities are still written per language by the instructor (Claude → local → rules), two at a
  time; maintain languages get alternating talks and readings without an AI call.
- Weekly rebalance (on reading the plan, 7+ days after the last): missed lessons/tests move into the
  language's next talk/reading/drill slot; retention below 80% over 20+ memory tests cuts new words
  by 30%, 92%+ gives 2 back (up to the setting). Finished and past days are never rewritten.
- Migration: old per-language plans merge once on first read (source `merged`, all steady); their
  events move to the "DeepGlottt study plan" calendar and empty "<Language> study plan" calendars
  are deleted. Checked on a copy of the Pi data (1 German plan, 40 sessions) before deploying.

### v1.3: Between languages *(done 2026-12-17; PanLex waits)*
The learner studies four or five languages at once; this milestone uses that instead of treating each
deck alone. Mostly built from data the decks already hold.
- [x] **False friends between target languages, by meaning:** pairs across the learner's decks that
      look related (shared root, close spelling) but whose main meanings differ (Polish *dywan* "carpet"
      vs German *Diwan* "sofa"). Shown on both cards and offered as mix-up drills. Closes the v0.3 "Later" note.
      *Done 2026-12-15.* `false_friends.py` finds candidates in the German, French, Polish and Dutch
      decks: the builder's same-spelling look-alikes, relatives whose glosses share no word, and close
      spellings (same part of speech, `SequenceMatcher` ≥ 0.75, and the same `skeleton` or one edit
      apart: sound-alike spellings merged, double letters and infinitive endings dropped). 978 pairs
      were judged once by Claude (`data/cross_false_friend_audit.json`: 304 false friends, 96 same,
      578 unlike); `scripts/audit_false_friends.py ask-cross` asks about new candidates after a
      rebuild and `apply` writes them. Each word gets at most 3 (closest spelling first) as
      `false_friend` links naming the other deck, replacing a look-alike/relative link to the same
      word. Cards say "False friend in Dutch: gedicht · poem"; mix-up drills list checked false
      friends before unchecked look-alikes. (*dywan*/*Diwan* itself isn't in the 3000-word decks.)
- [x] **English look-alikes first for beginners:** in a new language (below the first few bands), the
      new-word order pulls forward words whose meaning and spelling match English (Dutch *water*,
      German *Hand*), so the first week feels easy. Off once the learner passes A1.
      *Done:* `easy_start.py`. A look-alike has an English cognate link that is spelled alike
      (similarity ≥ 0.7, 3+ letters), appears in the word's first gloss, and has no English
      false-friend link (the seeds' `same` flag isn't trusted: *met* "with" ≠ *meat*). From the top
      2000 words: 139 German, 188 French, 45 Polish and 121 Dutch. While English is a fluent
      language, the level is A0/A1 and fewer than 300 words are started or known, new words
      alternate between frequency order and look-alikes; queued words still come first. Cards show
      "New · Looks like English"; the language page explains the easy start.
- [x] **Grammar compared across your languages:** a short note on grammar points and lessons, e.g.
      "like Polish, German has cases, but only four". Feature facts come from WALS (word order, case,
      gender, articles) for the languages the learner speaks or studies; Claude writes the note from
      those facts only.
      *Done:* `scripts/build_wals_facts.py` → `data/wals_facts.json` (26 languages × 7 topics: case,
      gender, articles, word order, aspect, polite "you", yes/no questions; plain labels; hand-checked
      supplements where WALS is missing or misleads learners, e.g. English "three genders" = he/she/it,
      German/Dutch verb-second). `grammar_compare.py` matches a lesson's grammar point names to up to
      three topics and compares with the learner's fluent + active languages;
      `GET /courses/{id}/lessons/{id}/compare`. Claude's note is cached on the lesson (keyed by the
      facts); without Claude the note is built from the facts (never a local model). Lesson view:
      "Compared with your languages" with the facts and the WALS credit.
- [x] **One concept, every language:** a review mode for Concepts: one meaning, recall it in each
      language you study, in a row. Each answer rates that language's card as usual.
      *Done:* `service.concept_review` + `GET /concepts/review`; "Recall in every language" on the
      Concepts page (`ConceptReview.tsx`). A concept takes part once its word is being learned in
      two or more active languages (new words are never introduced here); concepts with a due card
      come first, then those started in the most languages. Answers go through the usual review.
- [ ] ⏸ **PanLex translations** (panlex.org: translations across thousands of languages, grouped by
      meaning) as a second source beside Wiktionary: direct pairs between target languages (Polish ↔
      German without going through English), meanings for the false-friend check above, and cognate
      candidates for more languages. Checked 2026-11-27: the license page says **CC BY-NC-SA 4.0**
      (non-commercial, share-alike, PanLex/Long Now notice required); the snapshot page says "free and
      open" without its own terms; `db.panlex.org` (the snapshot server) did not resolve and the API
      status is unknown; a community mirror exists on Hugging Face (`lbourdois/panlex`). So: don't
      bundle it in the repo; download it at setup as an opt-in extra with the notice shown, keep it out
      of anything commercial, and fall back to Wiktionary when it is absent. Wiktionary stays the
      source for etymology, frequency-ranked words and glosses (PanLex has none of these).
      *Blocked (checked again 2026-12-17):* no source for the translations is reachable.
      `api.panlex.org` and `db.panlex.org` don't resolve, `panlex.org/snapshot/` shows the home page
      with no download, the translator app's script is an empty stub, and the Hugging Face mirror
      (`lbourdois/panlex`, 1.3 GB, labelled CC0 though PanLex says CC BY-NC-SA) holds only
      expressions with their language, no meanings and no translation links. Pick this up again if
      PanLex publishes a snapshot or the API returns.

### v1.4: Textbooks and coaching *(done 2026-12-17)*
- [x] **Textbook progress on the dashboard:** per course, the current lesson, lessons done/total, last
      test score and the next lesson's topic.
      *Done:* `textbook_progress.py`, `GET /textbook-progress`, "Your textbooks" on the dashboard.
      Per studied language, the first book (upload order) with lessons left: "book 2 of 6", lessons
      done/total, the next lesson (linked) with its first grammar points, the one after, and the
      last test score on that book. Done = exercises passed or the lesson's own test passed. Book
      titles are shortened from file names ("Coursebook A1.1").
- [x] **Weekly review:** a page (not a notification) the instructor writes from the past week:
      time studied, retention, words that slipped, recurring mistakes, and how next week's plan changes.
      *Done:* `weekly_review.py`, `GET /weekly-review?week=`, page `/languages/week` (dashboard button
      "Your week"). Monday–Sunday weeks, default the last finished one; per language: minutes (60 s
      cap per card), days, reviews, new words, memory (tests ≥ 20 h apart, as on Progress), slipped
      words, top mistake types with an example and the interfering language, plan sessions done; plus
      the rebalance changes stamped the following week (the page runs the weekly rebalance first).
      Claude (Sonnet) writes the review from these facts only, saved per week (`weekly_reviews`,
      keyed by the facts); without Claude, or for the week still running, a summary built from the
      facts.
- [x] **Exam goals:** pick an exam and a date (Goethe-Zertifikat, DELF/DALF, JLPT, the Polish state
      certificate, CNaVT); the plan works back from the date and adds mock sections in the exam's format.
      *Done:* `exams.py` (catalog: Goethe A1–C1, DELF A1–B2 + DALF C1, JLPT N5–N1, the Polish
      certificate A1–C1 with grammar from B1, CNaVT A2–C1; sections with skill and format). The study
      plan form takes an exam + date per language. Without a target or pace of its own, the plan aims
      to finish the last book at or below the exam's level (level read from the title) when the 4
      mock weeks start; in those weeks talks, readings and drills become `mock` sessions, sections in
      turn, lessons and tests untouched. Reading/language sections: an exam-format drill (scored);
      listening: the Listen tab; writing/speaking: Talk with an examiner persona
      (`exam:<exam>:<section>`). Mock sessions tick off like their tools do. Plan summary: the exam,
      days left and when mocks start.
- [x] **Back into a dormant language:** for a language the learner once knew well (French), a short
      high-level placement, then advanced readings, talks and error hunting instead of A1 lessons.
      *Done:* `refresh.py`. Offered for refresher-mode languages (a banner while the level is A0–A2,
      and in Settings). The fast-track test is the intro test's bands 601–3000 plus grammar from B1
      (new C1 items for de/fr/nl); the first 600 words count as known as far as the first tested band
      suggests, and A1–A2 grammar counts as known. Under 50% on the first band sends the learner back
      to the full test. On the fast track (and without a textbook pace or target of their own) the
      study plan gives talk, reading and error hunt in turn, no lessons. Error hunts are drills
      (target `hunt`): 8 sentences with one mistake each, from the learner's mistake log and the
      grammar missed in the test; "which part is wrong?" plus "fix the bracketed part".

### v1.5: More input *(done 2026-12-17)*
Large amounts of input you mostly understand drive acquisition (comprehensible input). Explicit
study still helps adults, so this tilts the balance instead of replacing drills and textbooks.
- [x] **Reading at your known words:** texts aimed at about 95–98% words you already know (from your
      cards); each reading shows its coverage.
      *Done:* the writer gets up to 300 started words (by level) and new words at 1.5% of the text's
      length, and is told to aim at 97% familiar running words. Coverage = running words minus the
      glossary words without a learning/known card (Japanese: characters); stored when written and
      recomputed on opening (`coverage_now`).
- [x] **Narrow reading:** series of texts with the same characters and setting, so words come back
      across parts; "next part" continues a series.
      *Done:* `readings.series/part`; topic `series` continues the newest series with room (8 parts)
      or starts one; `continue_from` continues a given one. The prompt carries the last three parts
      and asks to reuse their still-unknown glossary words.
- [x] **Input share in the plan:** per language, balanced or input-first (most sessions reading and
      listening); listening becomes a plan session; the fast track leans on input.
      *Done:* plan entry `input` (balanced | input). Input-first: `tilt_to_input` turns drills, then
      talks (one of each kept) into readings, story-series readings and listening until 2/3 of the
      free sessions are input; lessons, tests and mocks untouched. `listening` is a plan kind (Listen
      tab; ticked off by a listening set that day). The fast track rotates reading, talk, listening,
      series reading and error hunt.
- [x] **Talk without corrections:** an option to just converse, with no corrections and nothing
      logged as mistakes.
      *Done:* a Corrections checkbox in Talk (kept per device). Off: the tutor never corrects (it may
      reuse the right form naturally); turns are logged as `conversation_free`, which ticks off talk
      sessions but stays out of mistakes and accuracy.
- [x] **Input in the weekly review:** texts and words read and listening done per language.
      *Done:* per language: texts and running words read (characters in Japanese), listening
      sentences tried, conversation turns; in the facts note and the instructor's prompt.

### v1.6: Forms and scripts *(done 2026-12-17)*
- [x] **Conjugation and declension trainer:** the inflection tables in the Wiktionary extracts
      (`forms` in the kaikki data) become drills: Polish cases, German adjective endings, French verb
      tenses, Dutch strong verbs. Mistakes feed the log and Progress grammar mastery.
      *Done:* `scripts/build_form_tables.py` reads the full tables from the kaikki extracts (the seed
      keeps only 14 forms a word) into `data/forms/<code>.json.gz` for the starter words: German
      present, perfect, preterite, imperative, noun cases, strong/weak/mixed adjective endings;
      French présent, passé composé (aux + participle), imparfait, futur, conditionnel, subjonctif,
      adjective agreement, irregular plurals; Polish present (perfective future), past by gender,
      noun and adjective cases (Polish rows carry no person tags: persons come from row order);
      Dutch present, past (strong flag), participle, plural and diminutive, adjective degrees.
      Japanese keeps the verb class and reading; `inflection.conjugate` makes ます/ません/ました,
      ない/た/なかった, て and い-adjective forms (kanji and kana both accepted). The Forms tab
      (`/{lang}/forms`) lists paradigms (level, own words, best); a set is 10 gaps in a frame
      ("dem ___", "nie ma ___", "que tu ___") from the learner's cards first, then common words for
      the level. Graded on the server (case and spacing ignored, accents named); wrong cells go to
      the mistake log as verb_form / case / agreement; `form_scores` keeps each paradigm's best,
      shown in Progress grammar points (seen in "forms"). Lookup shows a word's whole table. The plan
      has a `forms` session kind (rules plan: every other drill; target = paradigm; ticked off by a
      set of that paradigm that day; counts as practice in input-first).
- [x] **Japanese kana and kanji track:** kana first, then kanji from the learner's own words, taught
      through their parts (radicals), with stroke order (KanjiVG, CC BY-SA) and drawing on the phone.
      *Done:* `scripts/build_script_data.py` joins KanjiVG (strokes, stroke types, parts with the
      radical marked) and KANJIDIC2 (meanings, on/kun, grade, old JLPT level) into
      `data/script/ja.json.gz`: the 92 kana and the 1,203 kanji of the deck plus the kanji they are
      built from (1,477). Radicals in combining shapes (亻, 氵, 辶...) get names. The Script tab
      (Japanese only): kana grids coloured by card status; "your kanji" in the order the learner met
      them, with the words they come from; "coming up" from the next new words. A character opens
      with an animated stroke order (numbered), meanings, readings, parts, words, and a drawing pad
      (trace or from memory): each stroke is resampled and compared with the model (mean distance,
      direction); a wrong stroke counts, two in a row show the next one dotted. Writing results are
      kept per character (`script_practice`).

### v1.7: Learn from your own material *(done 2026-12-18)*
Shared core (`own_material.py`): text → words (Japanese: longest known word first, conjugations
undone by a small de-inflector) → dictionary word (deck, then the deck's form tables, then the
look-up dictionary `data/dict/<code>.json.gz` from `scripts/build_dictionary.py`: the seed
builder run to 30,000 words, keeping ~25,000 words past the deck with meaning, gender and reading,
plus a surface-form → word index limited to forms wordfreq has seen; about 1 MB a language). Words
the learner doesn't know are listed most useful first ("at your level" = rank within reach of the
level), each with its first sentence. "Add" queues them (they lead the new words); a word past the
deck gets its own card (`<code>:own:<word>`). The sentence is kept in `word_contexts` and shown on
the card back as "From your reading". All of it lives in the Your material tab.
- [x] **Kindle import:** KOReader's vocabulary builder (words looked up while reading) → cards with the
      sentence they came from.
      *Done:* upload `koreader/settings/vocabulary_builder.sqlite3` (vocabulary + title tables; the
      sentence is cut from prev/next context) or the Kindle's own `system/vocabulary/vocab.db`
      (WORDS stem + LOOKUPS usage, filtered by language). Words already known are left out.
- [x] **Words from what you paste:** an article or text → its unknown words at your level, one click to
      add them, the text kept as a reading.
      *Done:* shows the share of the text already known; "keep in Read" stores it as a reading
      (topic/source `own`) with the unknown words as its glossary.
- [x] **Subtitles:** upload an episode's `.srt`; the app pre-teaches its most useful unknown words before
      you watch.
      *Done:* .srt/.vtt cues (tags stripped) → up to 20 pre-teach words (common or repeated in the
      episode) picked first, the rest listed below.
- [x] **Writing journal:** a few sentences a day, corrected by Claude, mistakes go to the log.
      *Done:* Journal tab (`journal.py`): the entry is saved first, then corrected (Claude, else the
      local model; minimal changes, the learner's meaning kept, level-aware). Issues go to the
      mistake log (practice kind `journal`). If no tutor is reachable the entry waits with
      "Correct now".

### v1.8: Ears and mouth *(done 2026-12-18)*
All three live in `ears.py` and the web app; the device's own voice speaks, Whisper on the server
listens.
- [x] **Shadowing:** listen to a sentence, repeat it, get word marks (reuses `speech.compare`).
      *Done:* Listen tab › Shadowing. Sentences are examples on the learner's started words (length
      by level) plus up to a third from their own material (`word_contexts`); a sentence shadowed
      in the last 7 days isn't offered again. The text can be hidden. Scores are logged as practice
      kind `shadowing`.
- [x] **Minimal pairs:** listening drills for sounds that blur together (Polish *sz/ś/s*, French *u/ou*,
      nasal vowels, Dutch *g/ch*, German *ü/u*).
      *Done:* Listen tab › Sound pairs. `scripts/build_minimal_pairs.py` finds real pairs on the
      Wiktionary IPA (same segments but one, swapped within a contrast) in the 20,000 most frequent
      words: German u/ü, i/ü, o/ö, e/ö, long/short a; French u/ou, u/i, an/on, in/an, on/o, an/a;
      Polish sz/ś/s, ż/ź/z, cz/ć/c, y/i; Dutch aa/a, ui/ou, ij/ee, uu/oe; Japanese short/long
      vowels and small っ (from kana readings; the voice reads the kana so 様 isn't misread).
      Left out: names, interjections, affixes, vulgar words and loans more common in English.
      Dutch *g/ch* is not there: standard Dutch (and the voices) mostly merge them, so the IPA gives
      no reliable pairs. Each contrast keeps the last 20 answers (`pair_scores`); the weakest comes
      first. Practice kind `pairs` keeps which word was heard and which was picked.
- [x] **Hands-free review:** on the phone, the app says the word, pauses, says the answer and listens
      for "again/good"; for walking or cooking.
      *Done:* Review › Hands-free. Word (kana reading in Japanese) → pause (2, 3 or 5 s) → first
      meaning → listening with voice detection in the browser (nothing is uploaded when nothing
      is said) → `POST /speech/command`: Whisper in the interface language, primed with that
      language's command words (`handsfree.words.*` in the locales: again, hard, good, easy,
      repeat, stop). Not understood twice → pauses for a tap. Keeps the screen awake; without a
      microphone, grading is by buttons.

### v1.9: Your data, in and out *(done 2026-12-18)*
- [x] **Anki import:** an `.apkg` from any Anki version (`collection.anki21b` zstd, `anki21`,
      `anki2`; `zstandard` added to the languages module). Fields are cleaned (HTML, sound tags,
      cloze, furigana brackets); per note type the field whose entries resolve best as words of
      the language is used (articles taken off: *der Hund* → Hund). Progress carries over: an
      interval of 21 days or more → known, learning or review → started, new → queued, suspended
      → left out. A sentence field containing the word becomes its context. Words past the starter
      deck get their own cards. A preview (counts, sample, unmatched notes) comes first; nothing is
      written until the learner confirms. Your material tab › Anki deck.
- [x] **Anki export:** started and known words as a legacy `.apkg` (collection.anki2, read by every
      Anki version) with note type "DeepGlottt word" (word, reading, meaning, gender, example,
      translation), as new cards so Anki schedules them afresh.
- [x] **One-click backup:** the dashboard's Your data panel downloads the language database (a
      consistent SQLite backup-API copy; textbook PDFs aren't in it). Restore checks the file, keeps
      the current data as `languages.db.before-restore-<time>` next to it, copies the backup in
      and brings it up to today's schema.

### v2.0: Glotti on your desk *(done 2026-12-20)*
- [x] **Word of the day** (`desk.py`, `GET /languages/word-of-the-day?tz=`): the same word all
      local day on every device, the active languages taking turns by date; picked from started
      words that carry a picture of their own (no articles, pronouns, particles, numbers…),
      preferring ones with an example sentence; before anything is started, one of the next new
      words ("coming up soon"). A card on the dashboard with a listen button; on the Mac, Glotti
      shows it in a bubble the first time it sees each day's word, and the pet menu's "Say today's
      word" shows it again and plays the dictionary recording (else a Mac voice).
- [x] **Quick card** (`GET /languages/quick-card?tz=`): the most overdue card of the language with
      the most cards due, in the small desk format (word with article, reading, meaning, example
      or own-material sentence, rating previews). Pet menu › Quick card opens a small window next
      to Glotti: space shows the answer (and says the word), 1–4 grade it, Esc closes; grades go through the normal
      review endpoint; the next card follows until nothing is due. New words stay in the app,
      which introduces them properly. Code in `apps/mac/Desk.swift`.

### v2.1: Share it *(done 2026-12-20)*
- [x] **Accounts per person** on one server (a household), using the app's built-in accounts
      (auth): each account's language data is its own workspace (`data/user/…` for the admin,
      who keeps the pre-accounts data; `data/users/<id>/user/…` for the others). Requests found
      the right database already; what didn't follow the account was fixed:
      `language_learning/accounts.py` lists the accounts and runs startup work (textbook
      processing, queued lesson tests) once per account, as that account; queued-test workers
      are per database and also start when a test is queued; FSRS tuning runs per database;
      Anki import previews belong to the account that uploaded them; the Whisper model is one
      shared copy. AI models are the admin's for everyone (no grants needed).
- [x] **`scripts/accounts.py on --admin <name> | off | status`**: Docker reads auth from
      `data/user/settings/auth.json` (env vars are ignored there), so the switch writes it and
      makes the admin account in one go (nobody else on the network can claim admin first);
      logins last 30 days instead of 1, since Glotti borrows the app's login. A restart applies it.
- [x] **Glotti with accounts:** the pet and quick card send the `dt_token` cookie of the app's own
      window (shared WebKit store, only for the app's hosts); signed out, Glotti asks for a
      sign-in (click → the app's login), and keeps showing if it showed before.
- [x] **Login page:** no "Create one" link (only the first account registers itself; the page
      says to ask whoever runs the server), DeepGlottt's own tagline, no auto-capitalised usernames.
- [x] **`deploy/install.sh`:** one command on the server: checks Docker, writes `deploy/pi/.env`
      (time zone detected; `TZ` is now `DEEPGLOTTT_TZ`, UTC by default), builds and starts,
      pulls the models, waits for the app, points it at the local models, optionally turns
      accounts on, prints the address. Safe to run again (updates). `--yes`, `--accounts`,
      `--no-models`, `--dry-run`.

### v2.2: Polish pass *(done 2026-12-20)*
Every page and every language tab crawled on the live server at desktop and phone width
(load time, console errors, horizontal overflow, requests left open), then the phone
screenshots read by eye. No errors, no overflow, every page under 8 s. Fixed:
- [x] **No live streams in hidden tabs:** the task-board and calendar update streams stayed
      open on every page, also in a background tab or a locked phone. They now close while the
      page is hidden and reopen, catching up, when it's back (`lib/visible-event-source.ts`).
- [x] **Roomier language page on phones:** the fast-track offer showed on every tab and filled
      a third of a phone screen; it now shows on the review tab only and has a "Not now"
      (remembered per language, in the browser).
- [x] **Word list meanings:** bracketed usage notes ("(with a predicate adjective) to be") pushed
      the meaning out of a phone-width row; the list shows meanings without them, the open row
      still shows everything.

### v2.3: Coming back *(done 2026-12-20)*
A week or more away leaves a pile of due cards, and new words kept arriving on top of it: the
pile is what makes people give up. `language_learning/comeback.py`, per language:
- [x] **Catching up** while more cards are due than two of the learner's usual days of reviews
      (reviews per studied day over the last 30 studied days; 7 per daily new word before there's
      history; never under 50). While catching up, **new words pause** (`new_available` is 0, so
      the queue, study plan and dashboard all follow).
- [x] **The words most likely still remembered come first** (FSRS retrievability, high to low):
      they're the cheapest to keep, while a word already forgotten costs the same relearning
      now or later, so the fewest words are lost.
- [x] **Welcome back** on the review tab after 7+ days away, or while catching up: days away,
      cards waiting and about how long they take (median of the learner's own review times,
      capped at a minute a card; 8 s before there's history).
- [x] **Keep new words coming** (`POST /languages/{lang}/comeback`, learner setting `comeback`):
      for whoever would rather not wait; new words then get their room in the queue even when
      the pile alone would fill it.
- [x] **No false "all caught up":** one queue holds at most 100 cards; when a session empties it,
      the review tab asks for more once before saying everything is done.

### v2.4: Accessible *(done 2026-12-20)*
axe-core (WCAG 2 A/AA rules) on every page and language tab, desktop dark and light and phone,
then a keyboard pass (Tab through the main pages: every focused control shows a focus ring).
Before: 7 rule failures on up to 68 pages; after: none.
- [x] **Structure:** tooltips' hidden describing copy no longer carries `role="tooltip"` (it broke
      tab lists and menus); one `<main>` per page (calendar, settings and memory had their own
      inside the shell's); card headings go h1 → h2 → h3 without skipping; the calendar's icon-only
      "New event" button on phones has a name.
- [x] **Contrast (4.5:1):** the light theme's secondary grey is `#6b6a66`; language colours as text
      go through `accentText()` (45% accent, rest text colour), readable on their own badges in
      every theme; good/needs-work text uses theme variables `--dt-good` / `--dt-warn` instead of
      fixed green and orange; dimmed counts, key hints, past events and other months' days are
      dimmed less.
- [x] **Translations:** Korean had 158 strings missing on pages people use (review, calendar,
      sign-in, sidebar), now translated; German, Polish and Ukrainian had two navigation strings
      in English.

### v2.5: Any AI *(done 2026-12-20)*
The tutor no longer depends on Claude on a Mac: each learner chooses in Settings → Languages & pet
→ AI tutor (also from the dashboard's AI chip). `deepglottt/language_learning/ai_choice.py`.
- [x] **Three choices:** *Automatic* (Claude through DeepGlottt.app when it's set up and open, else
      your model; only offered when a Mac bridge is configured), *Your model* (whatever Settings →
      Language models names: any cloud key or a local server) and *No AI*.
- [x] **Hard tasks without Claude:** lesson tests, splitting textbooks into lessons, weekly review
      notes and grammar notes used to wait for Claude. `tutor.claude_complete` is now the accurate
      tier: Claude when allowed, else the learner's model if it runs in the cloud (a small local
      model is left out by default; a checkbox overrides either way). Queued lesson tests are
      written as soon as either can.
- [x] **No AI:** nothing is sent anywhere. Routes that only an AI can answer (explain, sentence
      check, talk, drills, readings, lesson tests, textbook import, journal re-correction) return
      409 with a clear message; the card's tutor buttons disappear and those pages say the tutor is
      off. Study plans fall back to rules, listening uses your own texts, journal entries are kept
      for correction later.
- [x] **Setup help:** the panel names the active model and where it runs, a *Test* button times one
      tiny request, and with no model set up it links to the model settings with free options
      (Ollama, or free keys from Groq, Google, OpenRouter).
- On the Pi nothing changes: *Automatic* is the default and its model (the gateway) is local, so
  hard tasks still go to Claude only.

### v2.6: Lean install *(done 2026-12-20)*
For people without a big server. Measured on the Pi: the app container uses ~305 MB of memory,
Ollama ~5.1 GB; the image is 1.91 GB, 763 MB of it Python packages.
- [x] **The installer asks which AI** (`deploy/install.sh`, or `--ai local|cloud|none`): *local*
      runs Ollama and the gateway (compose profile `local-ai`) and downloads the models; *cloud*
      and *none* run the app container alone, download no models and set the tutor's starting
      choice (`DEEPGLOTTT_TUTOR_DEFAULT`: model / off). Switching away stops the local-AI
      containers; the models stay on disk. An older `.env` without the answer keeps local AI.
- [x] **Pronunciation checks are optional** (`--no-speech`, build arg `DEEPGLOTTT_SPEECH=0`):
      faster-whisper and its audio/ML libraries (148 MB) are left out and the microphone buttons
      disappear.
- [x] **PyMuPDF without its add-ons:** PyMuPDF 2.x requires its layout-analysis packages
      (onnxruntime, numpy, networkx: 157 MB). DeepGlottt only reads text, renders pages and runs
      OCR, so it's installed with `--no-deps`. With speech on, faster-whisper still needs numpy and
      onnxruntime; with speech off the two together make the image ~300 MB smaller.
- Startup stays light: importing the app takes ~1 s and 114 MB; heavy libraries load on first use.

### v3.0: DeepGlottt for Mac *(done 2026-12-20)*
For people who just want to download an app. `apps/desktop/` (Tauri 2, Rust + a plain HTML setup).
- [x] **Small download, parts on demand:** the bundle carries only the DeepGlottt code and the built
      web interface (~100 MB). Setup downloads into `~/Library/Application Support/DeepGlottt`: uv
      (which fetches Python 3.11 and the packages), Node.js for the web interface, the text
      recognition data for scanned textbooks, and, if chosen, Ollama and a model. Every download
      is pinned and checked against its SHA-256; every step skips what's already there, so "Try
      again" and "Change setup" re-run the same code.
- [x] **The questions:** which AI (a model on this Mac: Gemma 4 E2B or 12B by memory, or a model
      from an Ollama that's already running; a cloud key, checked against the provider's model
      list, which also fills the model menu; Claude through the learner's Claude Code sign-in via
      the `claude_code` provider; or none), pronunciation checks, and phones on the same Wi-Fi.
      Languages are not asked here: the app's own welcome asks them once.
- [x] **Running:** the server listens on 127.0.0.1 only; the web interface (which proxies the API)
      listens on the network only when phones are allowed. Ports 8606/3806, or the next free ones.
      Quitting the app stops everything it started; an Ollama the learner already runs is left
      alone. The key reaches curl on stdin and the app's model settings through the environment,
      never a command line. `apps/desktop/configure.py` owns one model profile and leaves the
      learner's own profiles alone.
- [x] **Fits the app:** no desktop-pet question in the Mac app (`DEEPGLOTTT_DESKTOP=1`), Setup menu
      with Change setup…, Use on your phone… (QR code) and Show logs.
- Tested end to end without windows (`cargo run --example headless`): first install with AI off,
  re-run with speech and phones on against a read-only bundle, our own Ollama with a model, the
  Claude sign-in; and key checks against OpenAI, Anthropic, Gemini and OpenRouter.
- Not notarized (no paid Apple developer account): the first open needs System Settings › Privacy & Security › Open Anyway (right-click › Open on macOS 14 and older).

### v3.1: Every Mac, every language *(done 2026-12-21)*
- [x] **Apple Silicon and Intel in one download:** `build.sh` builds `universal-apple-darwin`.
      The desktop web build turns Next's image optimizer off (`DEEPGLOTTT_DESKTOP_BUILD=1`), so
      sharp's single-processor native code is left out, and `build.sh` refuses a payload that
      still carries native code. Setup installs ready-built packages only (`--only-binary :all:`):
      cryptography 51 and bcrypt 5.1 stopped publishing Intel Mac builds, and a learner's Mac has
      no compilers. Tested under Rosetta: a full Intel setup and start.
- [x] **The Mac's language:** setup screens, the menu bar (the standard Mac menus too), step
      progress and error messages in all 13 languages, from `apps/desktop/ui/locales/*.json`
      (shared by the Rust side and the screens; a test checks every language has every message
      with the same placeholders). The language is the first of the Mac's preferred languages
      DeepGlottt speaks (`DEEPGLOTTT_LANG` overrides it); the first setup also starts the app and
      the tutor's replies in it. On Intel the AI question says local models answer slowly.
- [x] **Korean kept:** the settings API refused Korean as the interface language and read it back
      as English; it's accepted now.
- [x] A failed setup step shows uv's error line, not its trailing hint.

### v3.2: Linux app *(done 2026-12-21)*
- [x] **The same app on Linux, as a `.deb`:** `apps/desktop/linux/build.sh` builds it in an
      Ubuntu 22.04 container (glibc 2.35, WebKitGTK 4.1) for the processor of the machine running
      Docker; the payload is staged anywhere with `apps/desktop/build.sh --stage` (it has no native
      code). The package depends on curl and tar, which setup uses.
- [x] **What differs on Linux:** data in `~/.local/share/DeepGlottt`; pinned uv and Node.js
      builds for Linux; memory from /proc/meminfo; the phone address from the route a UDP socket
      would take (nothing is sent); the system language from LANGUAGE/LC_ALL/LC_MESSAGES/LANG;
      one in-window menu (Setup, with Quit). No bundled Ollama (1.8 GB as .tar.zst for Linux, and
      most people install it from ollama.com): the local-AI choice uses the Ollama already
      running and can download Gemma 4 into it; without one, the choice is greyed out with a
      pointer to ollama.com.
- [x] **Words:** messages that say "Mac" have a `key@linux` version ("this computer") in every
      language, used only on Linux; a test checks none of them still says Mac.

### v3.3: Keyboards and stripes *(done 2026-12-22)*
- [x] **On-screen keyboard** (`web/features/languages/lib/keyboards.ts`, `KeyboardDock.tsx`): one
      dock for every field that carries the target language's `lang` (or `data-keyboard`, for the
      word search, which also takes English). National layouts for German and French; Polish and
      Dutch are QWERTY plus a row of accented letters; Japanese is a kana chart with a katakana
      switch and one key that steps through ゛, ゜ and small kana. No kanji conversion: that needs the
      system's Japanese input. The dock is a row of the app layout, so the page gets shorter
      instead of being covered; on phones the system keyboard stays away while it's open
      (`inputmode="none"`). Whether it's open is remembered per device.
- [x] **Glotti's stripes** (`badges.py`, `badges` in `GET /languages/overview`): one flag per
      language with any reviews. The border follows the best run of days in a row in *that*
      language: cloth 1, bronze 7, silver 30, gold 100, diamond 365. Best rather than current, like
      a medal: a study plan rarely has every language every day, and losing rank for that would
      punish following it. Worn on the chest by the web pet and the Mac desktop pet (same shapes
      in `Stripes.tsx` and `Pet.swift`), and listed beside the web pet with streak, best and next border.
- The 7-day scarf (days in a row over all languages) sat where the stripes go; it's a cap now. The
  30-day crown is unchanged.

### v3.4: Update notice *(done 2026-12-23)*
- [x] **"DeepGlottt 3.5 is out" on the dashboard** (`UpdateNotice.tsx`), for whoever runs the
      install, until they dismiss that version. The Mac and Linux apps link to the download; a server
      links to Settings › About, which shows the command. Nothing installs itself.
- [x] **The check is real:** `app_update.py` had reported the running build as the latest since
      before there were releases. It asks GitHub for the latest release at most once a day (15
      minutes after a failure), sends nothing about the learner, and reads tags like `v3.4`. On for
      new installs; an install that already saved "off" stays off. Settings › About switches it.
- [x] **Links in the Mac and Linux apps:** links to other sites did nothing, because the app's
      pages had no permission to open them. `capabilities/links.json` allows opening a web address
      in the browser, and only that, to the pages served on this computer.
- [x] **Clean packages:** the web build carried the building computer's folder names and local
      addresses. `build.sh` removes them and stops if any are left.
- 3.3 had no download of its own; these are the first packages with keyboards and stripes.

### v3.5: Checkup *(done 2026-12-27)*
A review of the code, no new features.
- [x] **Faster reviews:** the FSRS library sleeps a millisecond for every card built without an
      id. `srs.py` gives it one: a queue of 100 cards went from 690 to 21 ms, ordering 2,000 cards
      after a break from 2 s to 43 ms. The link counts and schedulers are cached.
- [x] **The Mac and Linux apps** showed no confirm dialog, dropped downloads, and could leave the
      server running when closed during startup. Deleting asks in the page now (`confirm.ts`),
      backups and Anki decks land in Downloads, and closing waits for what was starting. An app
      update that needs other packages installs them on the next start.
- [x] **Broken since modules were removed:** PDFs attached in chat, memory in the native chat
      engine, the setup assistant's overview, and settings pages for books and document parsers.
      The leftovers are gone.
- [x] **Learning data:** Anki imports keep the schedule of words in review; ratings made offline
      stay on the device when the server says "signed out" or "slow down"; a rating repeated after a
      lost answer counts once; search ignores case in every alphabet; French articles know h aspiré.
- [x] **Pages:** late answers no longer overwrite newer ones, the microphone switches off when
      its page closes, failed actions say so, and Space or Enter on a focused button presses that
      button. The language pages are back under their size budgets.

### v3.6: Taught first *(done 2026-12-29)*

- [x] **Forms are taught before they are asked** (`form_lessons.py`): each paradigm has a short
  explanation and model words; a set shows them, then asks only for those forms. Lessons stop once
  every group of words was shown and the last score was 80% or better.
- [x] **Language menu in chat** (`chat_focus.py`, `LanguageMenu.tsx`): the conversation's language, up
  to five textbook lessons, and the answer language. Saved on the conversation as `study_focus`.
- [x] **A small review pile counts as done** when it is cleared; before, a plan's review needed ten
  ratings, more than the plan itself hands out on a light day.
- [x] The "Solve" chat starter is gone; Dutch joined the answer languages.

### v3.7: One clear path *(done 2026-12-29)*

- [x] **Five tabs** (`lib/tabs.ts`, `LanguageTabs.tsx`): Instructor, Textbook, Learn (vocabulary,
  grammar, alphabet), Practice (tests, speaking, listening, reading, writing, your material) and
  Progress (with mistakes). Every old `?tab=` link still works.
- [x] **The textbook is the core:** its tab opens on the current lesson, Learn and Practice show that
  lesson, and a lesson ends with ways to practise it and the next lesson. Talk and Read take
  `lesson:<id>` as a topic. A plan without a pace keeps at least a third of its sessions for lessons
  (`CORE_SHARE`).
- [x] **Alphabet page** (`lib/alphabets.ts`) for de, fr, pl and nl; Japanese keeps its script track.

### v3.8: A goal per language *(done 2026-12-29)*

- [x] **The plan's focus is per language** (`settings.languages[].focus`), shown on the Instructor tab.
  One shared text used to go into every language's prompt. `split_focus` moves a saved shared text to
  the languages or countries it names, or to all of them when it names none.

### v3.9: Cleaner decks *(done 2027-01-01)*

- [x] **Content audit** (`data/content_audit.json`, applied by `scripts/build_language_seed.py`): outdated
  meanings, slurs and crude example sentences left the decks.
- [x] **NSFW setting** (`learner.show_nsfw`, off by default; a switch on the dashboard). Crude words and
  crude side meanings are flagged in the decks. Code that picks or shows words reads the views
  `shown_words`, `shown_cards` and `deck_words` (`store.py`), not the tables. Progress on hidden words
  is kept, and words the learner added themselves stay visible.

### Ideas (not scheduled)
- Never: phone notifications or reminders outside the app (the learner doesn't want them).

## Local AI (no API keys, no credits)

| Role | Model | Where | Used for |
|---|---|---|---|
| **main** (`llm`) | Gemma 4 12B | Mac (Ollama, Metal) over Tailscale | chat, tutor, heavy agents |
| fallback for main | Gemma 4 E2B, thinking off | Pi (`deepglottt-ollama`) | when the Mac is asleep or away |
| **task** | Gemma 4 E2B, thinking off | Pi (always loaded) | titles, suggestions, lookups |

- `deepglottt/language_learning/llm_gateway.py` (container `deepglottt-llm-gateway`) is the
  main-model endpoint: Mac first (2 s connect timeout, a failed Mac is skipped for 30 s), then the
  Pi with `reasoning_effort: none`. Both serve the alias `deepglottt-main`.
- `scripts/configure_local_models.py` writes the three profiles into `model_catalog.json`
  (thinking off by default; a conversation can still ask for more).
- The dashboard chip (`GET /api/languages/ai-status`) shows whether the Mac or the Pi is answering.
- **The Mac model only runs while DeepGlottt is in use; nothing starts at login.**
  `apps/mac/build.sh` builds `~/Applications/DeepGlottt.app` (Swift, ~110 KB). Network addresses
  live in gitignored files: `apps/mac/local.env` (written into the apps' Info.plist at build time)
  and `deploy/pi/.env` (read by Docker Compose); each has a `.example` next to it.
  - Opened normally: a window with the UI (from the Pi over Tailscale) and the model on.
    Closing the window or quitting turns the model off.
  - Opened by `deepglottt://start` (the web UI's "Use this Mac" button, shown in Mac browsers, with an
    optional "start automatically" box): no window, only a menu-bar brain icon. It quits itself 15 min
    after the model was last loaded (Ollama unloads it 10 min after the last request).
  - Ollama listens on the Tailscale IP only; its log is `~/Library/Logs/deepglottt-ollama.log`.
- Pi models: `./deploy/pi/setup-models.sh`.

**Measured speeds (2026-11-19):**
- *Generation:* Mac 20–23 tok/s, Pi 8–9 tok/s.
- *Prompt reading (prefill):* the bottleneck. The Mac (base M4) reads about 100 tok/s, both in
  MLX and in GGUF Q4_0; the Pi is slower still. A repeated prompt prefix is cached and instant.
- *Short, focused prompts:* a few seconds on the Mac, 1–2 s on the Pi.
- *The general chat agent* sends 6–16k tokens of instructions and tools per turn: about 1–1.5
  minutes on the Mac, ~1–4 minutes on the Pi.
- *Consequence for v0.4:* the language tutor uses its own lean prompts (no big tool list) and sends
  quick checks to the Pi and conversations/grading to the Mac.

## Deploying to the Pi

The Pi (Raspberry Pi 5, arm64) builds the image itself; the build takes about 15 minutes.

```bash
# from the Mac, in the repo root (the leading slash on /data keeps the seed data dirs;
# /ollama holds the Pi's models, which aren't in the repo)
rsync -az --delete --exclude .venv --exclude web/node_modules --exclude web/.next --exclude web/dist \
  --exclude /data --exclude /ollama --exclude __pycache__ --exclude .pytest_cache ./ user@raspberrypi.local:deepglottt/
ssh user@raspberrypi.local 'cd ~/deepglottt && docker compose -f deploy/pi/compose.yaml up -d --build'
```

- Container `deepglottt`, port **8486**, data in `~/deepglottt/data` on the Pi (bind mount, survives rebuilds).
- It appears on the pi-home start page (tile, status check, on/off switch, code pie).
- Everything on the Pi is down 03:00–08:00 ET (nightly halt).

## Licensing

- The application code is under the Apache License 2.0 (`LICENSE`).
- Polyglott material in `third_party/polyglott/` keeps its MIT `LICENSE` file.
- Seed vocabulary (`deepglottt/language_learning/data/seed/`) is derived from Wiktionary and is CC BY-SA 4.0;
  see `deepglottt/language_learning/data/README.md`.
- Grammar facts (`deepglottt/language_learning/data/wals_facts.json`) come from WALS Online (Dryer &
  Haspelmath 2013), CC BY 4.0; the lesson view credits it.
- Wordmark font: Nunito (SIL Open Font License).
