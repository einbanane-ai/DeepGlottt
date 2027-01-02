<p align="center">
  <img src="assets/brand/color-full.png" alt="DeepGlottt" width="440">
</p>

<p align="center">
  <b>Learn new languages through the ones you already know.</b><br>
  A free, open-source language-learning platform with spaced repetition, cross-language connections,
  and an AI tutor that runs on your own hardware.
</p>

<p align="center">
  <b>Learn:</b> 🇩🇪 German · 🇫🇷 French · 🇵🇱 Polish · 🇯🇵 Japanese · 🇳🇱 Dutch
</p>

<p align="center">
  <a href="https://einbanane-ai.github.io/DeepGlottt/"><b>Website and live demo</b></a>
</p>

<p align="center">
  <img alt="Version 3.9" src="https://img.shields.io/badge/version-3.9-6084D2">
  <img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-blue">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Next.js 16" src="https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="Runs on Raspberry Pi 5" src="https://img.shields.io/badge/runs%20on-Raspberry%20Pi%205-C51A4A?logo=raspberrypi&logoColor=white">
  <a href="#languages-you-can-learn"><img alt="5 languages to learn" src="https://img.shields.io/badge/learn-5%20languages-2E9E6B"></a>
  <img alt="Interface in 13 languages" src="https://img.shields.io/badge/interface%20in-13%20languages-D4A72C">
</p>

<p align="center">
  <a href="#languages-you-can-learn">Languages</a> ·
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#development">Development</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="DEEPGLOTTT.md">Design notes</a>
</p>

<p align="center">
  <img src="assets/screenshots/dashboard.png" alt="The language dashboard" width="860">
</p>

---

## Why DeepGlottt

Most language apps assume one native language and one target. DeepGlottt is built for someone
learning several at once, and it uses everything you already know to speed that up.

Three ideas shape the project:

1. **Every language you know is a head start.** *Mutter*, *mère* and *matka* are one word in three
   costumes. Polish *kuchnia* is German *Küche*; Japanese アルバイト is German *Arbeit*. DeepGlottt
   shows these links on every card, and warns you about the traps: German *Kind* isn't English
   "kind", French *pain* isn't "pain", Polish *data* means "date".
2. **Review is the daily habit.** Words come back just before you'd forget them (FSRS), drawn from the
   ~3,000 most common words of each language, so the time goes to vocabulary you'll actually meet.
3. **Your data and your AI stay at home.** It runs as an app on your Mac, or on a Raspberry Pi for
   the whole household, with a local model if you like. No subscriptions, no accounts, free forever.

## Languages you can learn

| Language | What's special about it in DeepGlottt |
|---|---|
| 🇩🇪 **German** (Deutsch) | Genders, cases and verb-second word order; links to English and Dutch |
| 🇫🇷 **French** (Français) | Genders and tenses; the many words it shares with English, and the traps among them |
| 🇵🇱 **Polish** (Polski) | Cases and the *sz/ś* sounds; bridges from German |
| 🇯🇵 **Japanese** (日本語) | Kana first, then kanji with stroke order; borrowings from English, German and French |
| 🇳🇱 **Dutch** (Nederlands) | *De* or *het* and word order; bridges from German and English, and their false friends |

Each has a deck of about 3,000 common words, trainers for its forms and sounds, and the same tutor,
readings and textbook lessons. Start from zero, or pick up a language you once knew: a refresher
skips what you still know and finds the gaps. Learn one, or all five on one plan. Word meanings are
in English.

## Features

### Vocabulary
- **Daily review across every language** with FSRS scheduling at 90% target retention, keyboard
  shortcuts (Space to reveal, 1–4 to rate), "I already know this" for refresher languages, a streak
  and four weeks of activity.
- **Review timing that learns your memory:** after 400 spaced reviews in a language, the FSRS
  optimizer fits the schedule to you (kept only when it predicts your recall better than the defaults).
- **Coming back after a break:** while the pile of due cards is bigger than a couple of your usual
  days, new words pause (unless you keep them coming) and the words you still most likely remember
  come first, so the fewest are lost; the review tab says how many waited and about how long they take.
- **Review offline:** the app keeps the cards due in the next 24 hours on your device; when the server
  can't be reached you can still review them, and the ratings sync when it's back.
- **Cards built from Wiktionary:** meanings, gender-coloured articles (*der/die/das*, *le/la*), IPA,
  native-speaker audio, word forms, example sentences with translations and word origins. Japanese
  adds furigana, romaji and a 92-card hiragana/katakana starter deck.
- **Connections on every card:** English cognates, borrowings, relatives in your other languages,
  Latin roots and **false friends** (each one checked), linked to the related word in your other decks.
- **False friends between your languages:** German *Gericht* (court) and Dutch *gedicht* (poem),
  German *hier* and French *hier* (yesterday), Polish *list* (letter) and German *Liste*: about 300
  checked pairs, warned about on both cards and practised in the mix-up drills.
- **An easy start in a new language:** while you're a beginner, common words that look and mean the
  same as in English (Dutch *water*, German *Hand*, French *question*) come early in your new words,
  until you have 300 words or reach A2.
- **One concept, every language:** recall *water* as *Wasser*, *eau* and *water* in a row, for every
  meaning you're learning in two or more languages; each answer rates that language's card.
- **Textbook progress on the dashboard:** for each language, the book you're on ("Coursebook A1.2,
  book 2 of 6"), lessons done, your last test score and the next lesson with its grammar.
- **A weekly review** from your instructor: time studied, memory, words that slipped, recurring
  mistakes and what the plan changes next week, one page per week.
- **More input:** readings aimed at about 97% words you know (each shows its coverage), story
  series with the same characters part after part, an input-first plan mix with listening sessions,
  Talk without corrections, and reading and listening counted in the weekly review.
- **Your textbook at the centre:** each language has five tabs. Textbook opens on the lesson you are
  on; Learn (vocabulary, grammar, alphabet) and Practice (tests, speaking, listening, reading,
  writing) support it, and a talk or a reading can be about that very lesson.
- **Forms trainer:** the pattern and a few model words first, then verb tenses, noun cases and adjective endings drilled one gap at a time in a
  short frame ("dem ___", "nie ma ___", "que tu ___"), from your own words first; the full table of
  any word is one click away, and mistakes go to your log and Progress.
- **Japanese script:** kana, then the kanji of the words you learn, each with animated stroke order,
  its parts and radical, readings, and a pad to write it with your finger.
- **Anki and backups:** bring in an Anki deck with your progress (well-known cards count as known),
  export your words to Anki, and download or restore a backup of all your language data in one
  click.
- **Word of the day and quick cards:** one word a day from the languages you study (the same all
  day, on the dashboard and on the Mac, languages taking turns), and on the Mac a quick card from
  Glotti's menu: space shows the answer, 1–4 grade it, without opening the app.
- **Ears and mouth:** shadowing (hear a sentence, say it straight after, see which words came
  through), sound pairs from real words (Polish *sz/ś/s*, French *u/ou*, German *ü/u*, Dutch
  *ui/ou*, Japanese long vowels and small っ), and hands-free review that reads each word and its
  meaning and listens for "again" or "good".
- **Your own material:** paste an article, upload the words you looked up on your Kindle (KOReader
  or the Kindle's own list) or an episode's subtitles; pick the new words and they join your
  reviews with the sentence they came from. Words past the starter deck come from a 25,000-word
  dictionary per language.
- **A writing journal:** a few sentences a day, corrected by your tutor; mistakes go to your log.
- **Back into a dormant language:** a short high-level test for a language you once knew well; then
  your plan swaps textbook lessons for advanced readings, talks and error hunts.
- **Exam goals:** pick Goethe, DELF/DALF, JLPT, the Polish certificate or CNaVT and a date; the
  plan works back from it and fills the last four weeks with mock sections in the exam's format.
- **Grammar compared across your languages:** each textbook lesson notes how its grammar compares with
  the languages you know ("Like Polish, German has cases, but only four"), from WALS facts.
- **NSFW words are your choice:** swear words and sexual slang are in the decks because they're common,
  but stay hidden until you turn them on.
- **A word browser** to search by word or meaning and filter by progress or kind of connection.

### Learning with an AI tutor
- **Any AI, or none:** use a model on your own computer (Ollama, LM Studio), a key from any
  provider (OpenAI, Anthropic, Google, OpenRouter, Groq, DeepSeek…), Claude with your Claude
  sign-in, or no AI at all. Reviews, words, forms and listening work without one; the AI tools say they're off.
- **Explain and Practice on every card:** write a sentence and get corrections that also flag
  mix-ups between your languages.
- **One study plan for all your languages:** one daily time budget split by priority (focus,
  steady, maintain or paused), every review first and then the day's lessons, talks and readings back
  to back on one calendar. New words per language are set so all reviews fit, close languages
  (German and Dutch, or any pair you keep mixing up) never get new grammar on the same day, and each
  textbook gets a pace or a finish date. Each language has its own goal, so a trip that matters for
  one doesn't shape the others. Once a week the plan moves missed lessons and adjusts new
  words to how well you remember.
- **An instructor** that writes each language's sessions around your level, weak spots and textbook,
  and ticks them off as you study.
- **Textbook courses:** upload a PDF (scanned books too); each lesson becomes objectives, grammar,
  vocabulary and exercises. Book series are worked through in upload order, and bundled workbooks
  are paired with their course-book chapters.
- **Lesson tests** written from the current lesson or every lesson so far, marked per grammar point,
  with a one-click drill for anything weak. Asked for while no capable model is around, a test is
  queued and written as soon as one is.
- **Grammar drills, role-play conversations, graded reading** built from words you know, and
  **mix-up drills** for interference between your languages.

### Speaking and listening
- A speaker on every word, sentence and text.
- Answer by voice in Talk, read a paragraph aloud and see which words came through.
- **Listen** drills: hear a sentence, type or say it, get word-by-word marks.
- Speech recognition runs offline on the server (faster-whisper).

### Everything around it
- **A Mac and Linux app that sets itself up:** download, open, answer two questions (which AI, which
  extras); it downloads only what those need and runs everything on the Mac. One download for
  Apple Silicon and Intel, with the setup in the Mac's language. Phones on the same Wi-Fi join by
  scanning a QR code.
- **Progress:** study time, retention, vocabulary growth, a two-week review forecast, grammar
  mastery and recurring mistakes.
- **Installable phone app (PWA)** that opens full screen with the microphone working.
- **Chat** that knows which language you mean: pick it under the message box, add up to five
  textbook lessons, and choose the language of the answers. It opens with suggested starting points drawn from what you're learning: your next textbook
  lesson, recent mistakes and words that keep slipping.
- **Onboarding** that asks which languages you speak, have started and want to learn, with a short
  placement test, followed by a **guided tour** of the whole app.
- **On-screen keyboards** wherever you type in the language you're learning: German QWERTZ, French
  AZERTY, Polish and Dutch with their accented letters in reach, and a hiragana and katakana chart.
- **Flag stripes for Glotti:** every language you study earns its flag on the pet's chest, in the app
  and on the Mac desktop. The border shows your best streak in that language (cloth, bronze at 7
  days, silver at 30, gold at 100, diamond at 365) and stays yours after a missed day.
- **A companion** on the home screen (and on the Mac desktop) that stays happy while your streak lives.
- **Accounts for a household:** one server, everyone signs in and has their own words, reviews,
  plans, readings and pet; the admin adds people from Admin › Users. Off by default.
- **Interface in 13 languages:** English, Chinese, French, German, Hungarian, Italian, Japanese,
  Korean, Polish, Portuguese, Turkish, Ukrainian and Vietnamese.

## Screenshots

<p align="center">
  <img src="assets/screenshots/textbook.png" alt="A textbook lesson with objectives, grammar and a comparison with the learner's other languages" width="860">
</p>

<p align="center">
  <img src="assets/screenshots/false-friend.png" alt="A card with a false-friend warning and its connections" width="860">
</p>

<p align="center">
  <img src="assets/screenshots/lesson-test.png" alt="A lesson test written from a textbook lesson" width="425">
  <img src="assets/screenshots/instructor.png" alt="The instructor's study plan for Polish, with its own goal" width="425">
</p>

<p align="center">
  <img src="assets/screenshots/japanese.png" alt="Japanese word with reading, romaji and furigana examples" width="425">
  <img src="assets/screenshots/connections-filter.png" alt="Polish words that share roots with your other languages" width="425">
</p>

## Architecture

```mermaid
flowchart LR
  subgraph Server["Raspberry Pi 5 · Docker"]
    UI["DeepGlottt<br/>web UI + API + SQLite"]
    GW["LLM gateway"]
    SM["Small local model<br/>quick answers"]
    STT["Speech recognition"]
  end
  subgraph Mac["Mac · DeepGlottt.app (while open)"]
    BM["Large local model<br/>tutor, grading, conversation"]
    CB["Claude bridge<br/>tests, plans, accuracy-critical answers"]
  end
  Phone["Phone / any browser"] --> UI
  Mac -. "opens the UI" .-> UI
  UI --> GW
  GW -- "Mac available" --> BM
  GW -- "otherwise" --> SM
  UI --> CB
  UI --> STT
```

- **The server** (a Raspberry Pi 5 here) serves the web app and API and keeps all progress in SQLite.
  It is reachable from any device on your home network or a private Tailscale network.
- **DeepGlottt.app** on the Mac shows the same UI in its own window and runs the large model only
  while it's open. Nothing runs at login.
- **Graceful fallback:** when the Mac is asleep or away, the gateway switches to the server's smaller
  model within ~2 seconds. Lesson tests need a more capable model (Claude or a cloud model): until one
  is around they are queued, and the app says so instead of silently degrading.

### Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, SQLite, FSRS scheduling |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS, i18next |
| AI | Gemma 4 via [Ollama](https://ollama.com/), Claude, faster-whisper |
| Data | Wiktionary via kaikki.org, ranked with wordfreq |
| Deployment | A Mac and Linux app (Tauri) that sets itself up; Docker Compose on a Raspberry Pi 5 or any Linux server; a Swift companion app |

### Repository layout

| Path | Contents |
|---|---|
| [`deepglottt/`](deepglottt) | Backend: FastAPI app, agent runtime, module system |
| [`deepglottt/language_learning/`](deepglottt/language_learning) | Decks, FSRS review, tutor, courses, instructor, tests, speech |
| [`web/`](web) | Next.js frontend; language features in `web/features/languages/` |
| [`apps/desktop/`](apps/desktop) | DeepGlottt for Mac and Linux: the whole app on one computer, with a setup that downloads only what you choose |
| [`apps/mac/`](apps/mac) | Companion app for a Mac next to a server, with Glotti, the desktop pet |
| [`deploy/pi/`](deploy/pi) | Docker Compose and model setup for the Raspberry Pi |
| [`scripts/`](scripts) | Seed builders, audits and maintenance tools |
| [`tests/`](tests) | Python test suite |

## Getting started

The features above describe version 3.9. The ready-made apps are a little behind: 3.5 for Mac and 3.4
for Linux. To get everything now, use the [server install](#server).

### On a Mac

Download **DeepGlottt for Mac** from the [latest release](https://github.com/einbanane-ai/DeepGlottt/releases/latest),
open the disk image and drag DeepGlottt into Applications. The app is free and not notarized by
Apple, so macOS blocks the first open: click **Done**, then open System Settings › Privacy & Security
and click **Open Anyway** (on macOS 14 and older, right-click the app and choose **Open**).

The first start asks two questions and then downloads only what the answers need into
`~/Library/Application Support/DeepGlottt` (about 400 MB without a local AI):

- **Which AI the tutor uses:** a model on this Mac (Gemma 4 through Ollama, or the Ollama you
  already have), a cloud AI with your own key (the key is checked and the provider's models are
  listed), Claude with your Claude Code sign-in, or none for now.
- **Pronunciation checks**, and whether **phones on the same Wi-Fi** may open it (the Setup menu
  then shows a QR code).

Everything runs on the Mac while the app is open; change the answers any time under
**Setup › Change setup…**. The setup screens and menus follow your Mac's language (all 13 of the
app's languages), and the app then starts in that language too. macOS 12 or later, on Apple
Silicon or Intel (one download for both; on Intel a local AI model answers slowly, so a cloud key
or Claude suits it better).

### On Linux

Download the `.deb` for your processor from [release 3.4](https://github.com/einbanane-ai/DeepGlottt/releases/tag/v3.4)
(the newest one with Linux packages) and install it (`sudo apt install ./DeepGlottt_*.deb`; Ubuntu 22.04 or newer, Debian 12, Raspberry
Pi OS). It asks the same two questions in your system's language and keeps everything in
`~/.local/share/DeepGlottt`. For a model on the computer, install [Ollama](https://ollama.com) first:
the Linux app uses that Ollama (and can download Gemma 4 into it) instead of bringing its own.

### Updates

DeepGlottt asks GitHub once a day whether a new version is out and says so on the dashboard. It
sends nothing about you and installs nothing by itself: on a Mac or Linux computer, download the new
version and install it over the old one; on a server, run `git pull` and the install script again.
Your words and progress stay. Turn the check on or off under **Settings › About**.

### Server

On a Raspberry Pi 5 (8 GB) or any arm64/x86-64 Linux computer with Docker, every phone and
computer at home can use one shared DeepGlottt. On the server (it needs Docker; the script tells you how to get it if it's missing):

```bash
git clone https://github.com/einbanane-ai/DeepGlottt deepglottt && cd deepglottt
./deploy/install.sh
```

It asks a few questions, builds and starts the app (the first build takes 10–20 minutes), and
prints the address to open (`http://<host>:8486`):

- **Which AI the tutor uses.** *Local* runs models on the machine itself (private and free; a
  ~3.5 GB download and 8 GB of memory). *Cloud* downloads nothing: afterwards you add a key from
  OpenAI, Anthropic, Google, OpenRouter, Groq or another provider under Settings › Providers.
  *None* runs the app alone; reviews, words, forms and listening work without AI.
- **Pronunciation checks** (speech recognition). Saying no makes the app ~300 MB smaller.
- **Time zone** and **accounts** (several people, one server).

Without local AI only the app's container runs: it uses about 300 MB of memory, against ~5 GB
more for the local models. Run the script again to update; it keeps your settings and data.
`--yes` skips the questions (local AI, no accounts), `--ai local|cloud|none` and `--no-speech`
answer them, `--accounts <name>` turns accounts on with `<name>` as the admin.

To connect a Mac or enable https for the microphone, fill in the addresses in `deploy/pi/.env`
(see [`.env.example`](deploy/pi/.env.example)) and run the script again.

### Accounts (several people, one server)

With accounts on, everyone signs in and keeps their own words, reviews, plans, readings, journal
and pet. The first account is the admin: it keeps whatever the server already had, and adds the
others under **Admin › Users** (they choose their own password the first time they sign in).
Logins last a month. Turn accounts on or off at any time; nobody's data is deleted:

```bash
docker exec -it -u deepglottt deepglottt python /app/scripts/accounts.py on --admin <name>   # or: off, status
docker restart deepglottt
```

Every account shares the server's AI models and speech recognition.

### Companion app for a Mac next to the server (optional)

Opens the server's DeepGlottt in its own window, runs a bigger model and the Claude bridge for it,
and carries Glotti:

```bash
cp apps/mac/local.env.example apps/mac/local.env   # fill in your Tailscale addresses
apps/mac/build.sh   # installs ~/Applications/DeepGlottt.app (Glotti included)
```

With accounts on, sign in once in the app's window: Glotti and its quick card use that login.

### Vocabulary decks

The decks ship prebuilt. To rebuild them from Wiktionary extracts:

```bash
python scripts/build_language_seed.py --cache ../data-cache --size 3000 de fr pl ja
```

## Development

```bash
# Backend
python -m venv .venv && .venv/bin/pip install -e ".[dev]" pytest-xdist pytest-timeout
.venv/bin/python -m pytest -q tests -n 8 --timeout 60

# Frontend
cd web && npm ci
npm run dev                      # development server
npx tsc --noEmit -p tsconfig.json && npx vitest run && npm run test:node
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for conventions (translations, routers, code style).

## Roadmap

| | Milestone |
|---|---|
| ✅ | **v0.1 Foundation:** own UI, runs on the Pi |
| ✅ | **v0.2 Vocabulary:** 4 decks, FSRS review, dashboard, word browser |
| ✅ | **v0.3 Connections:** cognates, borrowings, false friends, shared roots |
| ✅ | **v0.4 AI tutor:** local models + Claude, setup and placement test, explain-a-word, sentence practice with a mistake log, companion, conversation practice, concept decks |
| ✅ | **v0.5 Textbook courses:** upload a PDF; each lesson becomes objectives, grammar, vocabulary and exercises |
| ✅ | **v0.6 Instructor mode:** an AI instructor writes your study plan onto the calendar, with grammar drills and role-play partners |
| ✅ | **v0.7 Speaking:** text-to-speech and offline speech recognition |
| ✅ | **v1.0 Platform:** progress analytics, installable phone app, listening drills, mix-up drills, lesson tests, guided tour |
| ✅ | **v1.1 Smarter and lighter:** personal review timing, offline review, queued lesson tests, language-aware chat starters, a lighter language page |
| ✅ | **v1.2 One plan for all your languages:** one weekly time budget split by priority (focus, steady, maintain), one calendar without overlaps, review load balanced across languages, no new German and Dutch grammar on the same day, a pace or target date per textbook, a weekly rebalance |
| ✅ | **v1.3 Between languages:** false friends between your target languages by meaning, English look-alikes first for beginners, grammar compared across your languages, one concept recalled in every language (PanLex translations wait until PanLex offers its data again) |
| ✅ | **v1.4 Textbooks and coaching:** textbook progress on the dashboard, a weekly review from the instructor, exam goals (Goethe, DELF, JLPT, Polish and Dutch certificates), a fast track back into a dormant language |
| ✅ | **v1.5 More input:** readings aimed at the words you know, reading series with recurring characters, an input-first plan with listening sessions, talk without corrections, input in the weekly review |
| ✅ | **v1.6 Forms and scripts:** conjugation and declension trainer from Wiktionary tables, a Japanese kana and kanji track with parts, stroke order and handwriting |
| ✅ | **v1.7 Learn from your own material:** Kindle (KOReader) vocabulary import, words mined from articles you paste, subtitles that pre-teach an episode, a writing journal |
| ✅ | **v1.8 Ears and mouth:** shadowing, minimal-pair listening (Polish *sz/ś*, French *u/ou*, Dutch *ui/ou*), hands-free audio review |
| ✅ | **v1.9 Your data, in and out:** Anki decks in (progress kept) and out, one-click backup and restore |
| ✅ | **v2.0 Glotti on your desk:** a quick card from Glotti's menu, a word of the day (dashboard and Glotti, who says it) |
| ✅ | **v2.1 Share it:** a one-command install, and accounts so a household can share one server |
| ✅ | **v2.2 Polish pass:** every page checked on desktop and phone; quieter background tabs, roomier phone layout |
| ✅ | **v2.3 Coming back:** after a break, new words pause while you catch up, the words you'd lose first come first, and a welcome back says how long it takes |
| ✅ | **v2.4 Accessible:** no automated accessibility failures on any page (structure, contrast in every theme), keyboard focus everywhere, Korean filled in |
| ✅ | **Open source:** public repository and a [website](https://einbanane-ai.github.io/DeepGlottt/) with a live review demo |
| ✅ | **v2.5 Any AI:** choose the tutor in Settings: your own model (local or any cloud key), Claude on a Mac, or none; hard tasks no longer need Claude |
| ✅ | **v2.6 Lean install:** the installer asks which AI (local, cloud or none) and whether to check pronunciation; without local AI one small container runs, ~300 MB smaller without speech |
| ✅ | **v3.0 DeepGlottt for Mac:** download and open; the setup asks which AI and which extras and downloads only those; phones on the same Wi-Fi via a QR code |
| ✅ | **v3.1 Every Mac, every language:** one download for Apple Silicon and Intel; the setup, menus and messages in all 13 languages, and the app starts in the Mac's language; Korean is kept as the interface language |
| ✅ | **v3.2 Linux app:** the same app and setup on Linux as a `.deb`, using the Ollama already on the computer |
| ✅ | **v3.3 Keyboards and stripes:** an on-screen keyboard for each language, and a flag stripe on Glotti's chest for every language you study, with a border for your best streak in it |
| ✅ | **v3.4 Update notice:** the dashboard says when a new version is out, with the download or the steps; links to other sites open in your browser from the Mac and Linux apps |
| ✅ | **v3.5 Checkup:** a review of the code: the review queue opens about 30 times faster, deleting, backups and Anki export work in the Mac and Linux apps, PDFs can be attached in chat again, and many smaller fixes |
| ✅ | **v3.6 Taught first:** the forms trainer explains a pattern and shows its tables before it asks, a Language menu in chat (what to talk about, which lessons, which language to answer in), Dutch as an answer language, and short review sessions tick themselves off in the study plan |
| ✅ | **v3.7 One clear path:** five tabs instead of thirteen, with the textbook lessons as the core, talks and readings about your current lesson, an alphabet page for German, French, Polish and Dutch, and study plans that always include textbook lessons |
| ✅ | **v3.8 A goal per language:** the study plan asks what you want from each language, so a trip that matters for one no longer shapes the others |
| ✅ | **v3.9 Cleaner decks:** current meanings and decent example sentences on about 1,100 cards, and an NSFW setting: swear words and sexual slang stay hidden until you turn them on |

Details, decisions and measured performance are in [DEEPGLOTTT.md](DEEPGLOTTT.md).

## License and credits

DeepGlottt is free and open source under the [Apache License 2.0](LICENSE). It is based on
Apache-2.0 software by the Data Intelligence Lab, The University of Hong Kong, substantially modified
(see [NOTICE](NOTICE)). Third-party components are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

- The learning concept follows [Polyglott](https://github.com/AGFarms/polyglott) (MIT).
- Vocabulary: [Wiktionary](https://en.wiktionary.org/) via [kaikki.org](https://kaikki.org/)
  (CC BY-SA 4.0), ranked with [wordfreq](https://github.com/rspeer/wordfreq).
- Models: Google's Gemma 4 served by [Ollama](https://ollama.com/), Claude by Anthropic, and
  [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech.
- Wordmark: [Nunito](https://github.com/googlefonts/nunito) (SIL Open Font License).
