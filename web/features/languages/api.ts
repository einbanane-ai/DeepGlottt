import { apiFetch, apiUrl } from '@/shared/api/client'

/** Wire contract for `/api/languages` (deepglottt/api/routers/languages.py). */

export type LangCode = 'de' | 'fr' | 'pl' | 'ja' | 'nl'
export type Level = 'A0' | 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2'
export type Mode = 'foundation' | 'reactivation'
export type Rating = 1 | 2 | 3 | 4
export type WordStatus = 'learning' | 'known' | 'skipped'

export const LEVELS: Level[] = ['A0', 'A1', 'A2', 'B1', 'B2', 'C1', 'C2']

export interface Profile {
  lang: LangCode
  active: boolean
  level: Level
  mode: Mode
  daily_new: number
  goal: string
}

export interface Counts {
  total_words: number
  due: number
  learning: number
  mature: number
  known: number
  skipped: number
  new_today: number
  reviews_today: number
  correct_today: number
  unseen: number
  new_available: number
}

export type LinkKind = 'false_friend' | 'borrowed' | 'cognate' | 'shared' | 'root' | 'look_alike'
/** Word-list filter: a link kind, or English cognates with the same meaning. */
export type LinkFilter = '' | LinkKind | 'cognate_same'

/** A cross-language connection (Polyglott): built from Wiktionary etymologies. */
export interface WordLink {
  kind: LinkKind
  /** en, de, fr, pl, ja, la, grc */
  lang: string
  term: string
  gloss?: string
  /** For false friends: what the word really means. */
  means?: string
  /** Cognate with the same meaning in English. */
  same?: boolean
  /** Lexeme id when the related word is in one of your decks. */
  target?: string
  /** Your progress on that related word. */
  status?: 'new' | 'learning' | 'mature' | 'known' | 'skipped'
}

export interface LanguageSummary {
  code: LangCode
  name: string
  native_name: string
  has_gender: boolean
  needs_reading: boolean
  articles: Record<string, string>
  profile: Profile
  counts: Counts
  due_later_today: number
  due_tomorrow: number
  next_due: string | null
  /** The study plan's daily new-word limit for this language (null: no plan, the profile's setting holds). */
  plan_new_limit?: number | null
  /** Beginner phase: new words that look and mean the same as in English come early. */
  easy_start?: boolean
  /** Back into a dormant language: offered in refresher mode; on once the fast-track test is taken. */
  fast_track?: { offered: boolean; on: boolean; level?: Level; at?: string }
  /** Words per connection kind (+ cognate_same). */
  links: Partial<Record<LinkKind | 'cognate_same', number>>
  /** Back after a break: the pile of due cards, and whether new words pause while it's cleared. */
  comeback?: Comeback
}

export interface Comeback {
  /** Days since the last review, when a week or more; else null. */
  away_days: number | null
  due: number
  minutes: number
  backlog_limit: number
  catching_up: boolean
  days_to_clear: number
  keep_new_words: boolean
  new_paused: boolean
}

export type BadgeRank = 'plain' | 'bronze' | 'silver' | 'gold' | 'diamond'

/** A flag stripe the pet wears: one per language studied, its border from the best streak in it. */
export interface Badge {
  code: LangCode
  streak: number
  best: number
  rank: BadgeRank
  next: { rank: BadgeRank; days: number } | null
}

export interface Overview {
  badges?: Badge[]
  /** desktop_pet: the pet on the Mac desktop; null until setup has asked. */
  learner: { onboarded: boolean; pet_name: string; fluent: string[]; desktop_pet?: boolean | null; desktop_pet_offered?: boolean; show_nsfw?: boolean }
  languages: LanguageSummary[]
  totals: { due: number; new_available: number; reviews_today: number }
  activity: { days: { date: string; by_lang: Partial<Record<LangCode, number>> }[]; streak: number; studied_today: boolean }
}

export interface Gloss {
  text: string
  tags: string[]
  pos: string
}

/** Furigana segments: [kanji, reading]. */
export type Ruby = [string, string][]

export interface Example {
  text: string
  en: string
  roman?: string
  ruby?: Ruby
}

export interface Word {
  id: string
  lang: LangCode
  word: string
  rank: number
  pos: string
  parts_of_speech?: string[]
  glosses: Gloss[]
  gender?: string
  ipa?: string
  audio?: string
  reading?: string
  ruby?: Ruby
  romanization?: string
  forms?: { form: string; tags: string[] }[]
  examples?: Example[]
  /** Sentences it was met in: Kindle lookups, pasted texts, subtitles. */
  contexts?: { text: string; source: string }[]
  etymology?: string
  alt_spellings?: string[]
  links?: WordLink[]
  card: {
    status: WordStatus
    state: string | null
    stability: number | null
    difficulty: number | null
    due: string | null
    last_review: string | null
    reps: number
    lapses: number
  } | null
}

export interface QueueCard extends Word {
  is_new: boolean
  /** Pulled forward in the beginner phase because it looks and means the same as in English. */
  looks_english?: boolean
  /** Seconds until due again for each rating. */
  previews: Record<'1' | '2' | '3' | '4', number>
}

export interface ReviewResult {
  word: QueueCard
  due: string
  due_in_seconds: number
  repeat_in_session: boolean
}

const endpoint = '/api/languages'

export function browserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(`${endpoint}${path}`, {
    cache: 'no-store',
    ...init,
    // Uploads (FormData) set their own multipart type.
    headers: typeof init?.body === 'string' ? { 'Content-Type': 'application/json', ...init.headers } : init?.headers,
  })
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      /* keep the generic message */
    }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

export function getOverview(signal?: AbortSignal): Promise<Overview> {
  return json(`/overview?tz=${encodeURIComponent(browserTimeZone())}`, { signal })
}

export function getQueue(lang: LangCode, signal?: AbortSignal): Promise<{ language: LanguageSummary; cards: QueueCard[] }> {
  return json(`/${lang}/queue?tz=${encodeURIComponent(browserTimeZone())}`, { signal })
}

/** `reviewedAt` marks a repeat of a call whose answer was lost: the server skips it if the first one arrived. */
export function reviewWord(lang: LangCode, lexemeId: string, rating: Rating, durationMs?: number, reviewedAt?: string): Promise<ReviewResult> {
  return json(`/${lang}/review`, {
    method: 'POST',
    body: JSON.stringify({ lexeme_id: lexemeId, rating, duration_ms: durationMs, reviewed_at: reviewedAt }),
  })
}

export function setWordStatus(lang: LangCode, lexemeId: string, status: WordStatus | 'reset'): Promise<Word> {
  return json(`/${lang}/status`, { method: 'POST', body: JSON.stringify({ lexeme_id: lexemeId, status }) })
}

export function updateProfile(lang: LangCode, changes: Partial<Omit<Profile, 'lang'>>): Promise<Profile> {
  return json(`/${lang}/profile`, { method: 'PUT', body: JSON.stringify(changes) })
}

export function listWords(
  lang: LangCode,
  params: { q?: string; status?: '' | 'new' | WordStatus; link?: LinkFilter; offset?: number; limit?: number },
  signal?: AbortSignal,
): Promise<{ words: Word[]; total: number; offset: number; limit: number }> {
  const search = new URLSearchParams()
  if (params.q) search.set('q', params.q)
  if (params.status) search.set('status', params.status)
  if (params.link) search.set('link', params.link)
  search.set('offset', String(params.offset ?? 0))
  search.set('limit', String(params.limit ?? 50))
  return json(`/${lang}/words?${search}`, { signal })
}

export function isLangCode(value: string): value is LangCode {
  return value === 'de' || value === 'fr' || value === 'pl' || value === 'ja' || value === 'nl'
}

/** "10m", "1d", "3.5mo": compact interval label for the rating buttons. */
export function formatInterval(seconds: number): string {
  const minutes = seconds / 60
  if (minutes < 1) return '<1m'
  if (minutes < 60) return `${Math.round(minutes)}m`
  const hours = minutes / 60
  if (hours < 24) return `${Math.round(hours)}h`
  const days = hours / 24
  if (days < 30) return `${Math.round(days)}d`
  const months = days / 30.4
  if (months < 12) return `${months < 10 ? months.toFixed(1).replace(/\.0$/, '') : Math.round(months)}mo`
  const years = days / 365
  return `${years.toFixed(1).replace(/\.0$/, '')}y`
}

/** Accent colour per language (matches the dashboard cards). */
export const LANGUAGE_ACCENT: Record<LangCode, string> = {
  de: '#d4a72c',
  fr: '#4f7fd6',
  pl: '#d9534f',
  ja: '#c2477a',
  nl: '#e8772e',
}

/** A language's accent as text: mixed toward the theme's text colour so it stays readable
 *  (4.5:1) on its own tinted badge in every theme. */
export function accentText(accent: string): string {
  return `color-mix(in srgb, ${accent} 45%, var(--foreground))`
}

/** Language names for link chips (keys are translated in the UI catalogs). */
export const LINK_LANGUAGE: Record<string, string> = {
  en: 'English',
  de: 'German',
  fr: 'French',
  pl: 'Polish',
  ja: 'Japanese',
  nl: 'Dutch',
  la: 'Latin',
  grc: 'Ancient Greek',
}

export interface AiStatus {
  active: 'mac' | 'pi' | 'offline' | 'unconfigured'
  mac: { online: boolean; model: string } | null
  pi: { online: boolean; model: string } | null
  /** Claude through DeepGlottt.app on the Mac (accurate explanations and grading). */
  claude?: { online: boolean } | null
  /** The learner's AI tutor choice (v2.5). */
  tutor?: TutorStatus
}

export type TutorMode = 'auto' | 'model' | 'off'

export interface TutorStatus {
  mode: TutorMode
  /** null: decided by where the model runs (cloud yes, local no). */
  hard_tasks: boolean | null
  hard_tasks_on_model: boolean
  /** Whether Claude through DeepGlottt.app on a Mac is set up on this server. */
  claude_available: boolean
  model: { configured: boolean; name: string | null; provider: string | null; local: boolean; error: string | null }
}

export function setAiTutor(body: { mode?: TutorMode; hard_tasks?: boolean; reset_hard_tasks?: boolean }): Promise<TutorStatus> {
  return json('/ai-tutor', { method: 'PUT', body: JSON.stringify(body) })
}

export function testAiTutor(): Promise<{ ok: boolean; seconds: number | null; error: string | null }> {
  return json('/ai-tutor/test', { method: 'POST' })
}

export function getAiStatus(signal?: AbortSignal): Promise<AiStatus> {
  return json('/ai-status', { signal })
}

// ---------- setup + intro test ----------

export interface SetupState {
  onboarded: boolean
  fluent: string[]
  started?: string[]
  want?: string[]
  pet_name: string
  desktop_pet?: boolean | null
  /** false in DeepGlottt for Mac, which has no desktop pet */
  desktop_pet_offered?: boolean
  skills?: Partial<Record<LangCode, Partial<Record<Skill, SkillRating>>>>
  fluent_choices: Record<string, string>
  deck_languages: Record<LangCode, string>
  profiles: Profile[]
  placement?: Partial<Record<LangCode, { estimate: number; level: Level; marked_known: number }>>
}

export function getSetup(signal?: AbortSignal): Promise<SetupState> {
  return json('/setup', { signal })
}

export const SKILLS = ['vocabulary', 'grammar', 'reading', 'listening', 'speaking', 'writing'] as const
export type Skill = (typeof SKILLS)[number]
export type SkillRating = 'weak' | 'okay' | 'strong'
export type SkillRatings = Partial<Record<LangCode, Partial<Record<Skill, SkillRating>>>>

export function saveSetup(body: {
  fluent: string[]
  started: LangCode[]
  want: LangCode[]
  pet_name?: string
  skills?: SkillRatings
  desktop_pet?: boolean
}): Promise<SetupState> {
  return json('/setup', { method: 'PUT', body: JSON.stringify(body) })
}

/** Show crude and explicit words, or hide them everywhere (their progress is kept). */
export function setShowNsfw(show: boolean): Promise<{ show_nsfw: boolean }> {
  return json('/nsfw', { method: 'PUT', body: JSON.stringify({ show }) })
}

/** Rename the pet, or turn the desktop pet (Mac app) on or off. */
export function updatePet(body: { name?: string; desktop?: boolean }): Promise<{ pet_name: string; desktop_pet: boolean | null }> {
  return json('/pet', { method: 'PUT', body: JSON.stringify(body) })
}

export interface PlacementItem {
  id: string
  word: string
  reading?: string | null
  gender?: string | null
  pos?: string
  meaning: string
}

export interface PlacementTest {
  lang: LangCode
  bands: { band: number; ranks: [number, number]; items: PlacementItem[] }[]
  kana_check: boolean
  grammar?: { index: number; level: Level; prompt: string; choices: string[] }[]
}

export interface PlacementResult {
  lang: LangCode
  estimate: number
  level: Level
  vocabulary_level?: Level
  grammar_level?: Level | null
  marked_known: number
  /** The fast-track test: on the fast track now, or sent to the full intro test instead. */
  fast_track?: boolean
  full_test?: boolean
}

export function getPlacement(lang: LangCode, fast = false): Promise<PlacementTest> {
  return json(`/${lang}/placement${fast ? '?fast=true' : ''}`)
}

export function setComebackNewWords(lang: LangCode, keep: boolean): Promise<{ ok: boolean }> {
  return json(`/${lang}/comeback`, { method: 'POST', body: JSON.stringify({ keep_new_words: keep }) })
}

export function leaveFastTrack(lang: LangCode): Promise<{ ok: boolean }> {
  return json(`/${lang}/fast-track`, { method: 'DELETE' })
}

export function submitPlacement(
  lang: LangCode,
  answers: { band: number; known: boolean }[],
  knowsKana?: { hiragana: boolean; katakana: boolean },
  grammar: { index: number; choice: string }[] = [],
  fast = false,
): Promise<PlacementResult> {
  return json(`/${lang}/placement`, { method: 'POST', body: JSON.stringify({ answers, knows_kana: knowsKana ?? null, grammar, fast }) })
}

// ---------- tutor ----------

/** Stream a word explanation. Calls onText with the text so far; resolves with the source. */
export async function explainWord(
  lang: LangCode,
  lexemeId: string,
  onText: (text: string) => void,
  options: { regenerate?: boolean; signal?: AbortSignal } = {},
): Promise<{ text: string; cached: boolean; source: string | null }> {
  const response = await apiFetch(`${endpoint}/${lang}/explain`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lexeme_id: lexemeId, regenerate: options.regenerate ?? false }),
    signal: options.signal,
  })
  if (!response.ok || !response.body) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      /* keep the generic message */
    }
    throw new Error(detail)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let text = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    text += decoder.decode(value, { stream: true })
    onText(text)
  }
  return { text, cached: response.headers.get('x-deepglottt-cached') === '1', source: response.headers.get('x-deepglottt-source') }
}

export interface SentenceIssue {
  type: string
  wrong: string
  right: string
  why: string
  interference: string | null
}

export interface SentenceFeedback {
  correct: boolean
  corrected: string
  issues: SentenceIssue[]
  note: string
}

export function checkSentence(lang: LangCode, lexemeId: string, sentence: string): Promise<SentenceFeedback> {
  return json(`/${lang}/practice/sentence`, { method: 'POST', body: JSON.stringify({ lexeme_id: lexemeId, sentence }) })
}

export interface MistakeLog {
  counts: {
    by_type: Record<string, number>
    by_interference: Record<string, number>
    practice_total: number
    practice_correct: number
  }
  items: { id: number; lang: LangCode; word: string | null; type: string; wrong: string; right: string; why: string; interference: string | null; created_at: string }[]
}

export function getMistakes(lang?: LangCode): Promise<MistakeLog> {
  return json(`/mistakes${lang ? `?lang=${lang}` : ''}`)
}

/** Localised language name for any code ("nl" -> "Dutch" / "Niederländisch"). */
export function languageName(code: string, locale?: string): string {
  try {
    return new Intl.DisplayNames([locale || 'en'], { type: 'language' }).of(code) ?? code
  } catch {
    return code
  }
}

// ---------- conversation practice ----------

export const TOPICS = ['daily', 'food', 'travel', 'family', 'hobbies', 'free'] as const
export type Topic = (typeof TOPICS)[number]

export interface TutorTurn {
  reply: string
  translation: string
  romaji: string | null
  corrections: SentenceIssue[]
  corrected: string | null
  source: 'claude' | 'local'
}

export function converse(
  lang: LangCode,
  topic: Topic | string,
  messages: { role: 'user' | 'tutor'; content: string }[],
  /** false: just a conversation, nothing corrected or logged as a mistake. */
  corrections = true,
): Promise<TutorTurn> {
  return json(`/${lang}/conversation`, { method: 'POST', body: JSON.stringify({ topic, messages, corrections }) })
}

// ---------- concepts ----------

export interface ConceptWord {
  id: string
  word: string
  reading?: string | null
  gender?: string | null
  pos?: string
  gloss: string
  status: 'new' | 'queued' | 'learning' | 'mature' | 'known' | 'skipped'
}

export interface ConceptRow {
  concept: string
  rank: number
  words: Partial<Record<LangCode, ConceptWord>>
}

export function getConcepts(params: { q?: string; offset?: number; limit?: number }, signal?: AbortSignal): Promise<{ concepts: ConceptRow[]; total: number; languages: LangCode[] }> {
  const search = new URLSearchParams()
  if (params.q) search.set('q', params.q)
  search.set('offset', String(params.offset ?? 0))
  search.set('limit', String(params.limit ?? 40))
  return json(`/concepts?${search}`, { signal })
}

export interface ConceptRound {
  concept: string
  rank: number
  /** The concept's words you're learning, one per active language, in study order. */
  cards: QueueCard[]
}

export function getConceptReview(limit = 10, signal?: AbortSignal): Promise<{ concepts: ConceptRound[]; available: number; languages: LangCode[] }> {
  return json(`/concepts/review?limit=${limit}`, { signal })
}

export function studyConcept(concept: string): Promise<{ concept: string; queued: number }> {
  return json('/concepts/study', { method: 'POST', body: JSON.stringify({ concept }) })
}

// ---------- textbook courses (v0.5) ----------

export function ocrProgress(course: CourseSummary): [number, number] | null {
  try {
    const ocr = course.note ? JSON.parse(course.note)?.ocr : null
    return Array.isArray(ocr) && ocr.length === 2 ? [Number(ocr[0]), Number(ocr[1])] : null
  } catch {
    return null
  }
}

export interface CourseSummary {
  id: string
  lang: LangCode
  title: string
  status: 'parsing' | 'extracting' | 'ready' | 'error'
  error: string | null
  /** JSON progress while the book is read, e.g. {"ocr": [40, 164]} for scanned pages. */
  note?: string | null
  lessons: number
  ready: number | null
  passed: number | null
  created_at: string
}

export interface Exercise {
  type: 'choice' | 'fill' | 'translate'
  prompt: string
  answer: string
  choices?: string[]
}

export interface LessonData {
  title: string
  summary: string
  objectives: string[]
  grammar: { point: string; explanation: string; example: string }[]
  vocabulary: { word: string; meaning: string; lexeme_id?: string; status?: string }[]
  exercises: Exercise[]
}

export interface Lesson {
  id: string
  course_id: string
  position: number
  title: string
  page_start: number
  page_end: number
  status: 'pending' | 'ready' | 'error'
  source: 'claude' | 'local' | null
  error: string | null
  data: LessonData | null
  progress: { score: number; passed: boolean; attempts: number } | null
}

export interface GrammarComparisonTopic {
  topic: string
  label: string
  lang: string
  name: string
  value: string
  others: { lang: string; name: string; label: string }[]
}

export interface GrammarComparison {
  topics: GrammarComparisonTopic[]
  note: string | null
  /** claude: Claude wrote the note from the facts; facts: built from the facts directly. */
  source: 'claude' | 'facts' | null
}

export function compareLessonGrammar(courseId: string, lessonId: string, signal?: AbortSignal): Promise<GrammarComparison> {
  return json(`/courses/${courseId}/lessons/${lessonId}/compare`, { signal })
}

export interface TextbookLesson {
  id: string
  title: string
  /** The lesson's first grammar points, or its summary's first sentence. */
  topic: string
}

export interface TextbookProgress {
  lang: LangCode
  course_id: string
  title: string
  /** Which book of the language's series is in progress (1-based), out of `books`. */
  book: number
  books: number
  total: number
  done: number
  preparing: number
  finished: boolean
  current: TextbookLesson | null
  next: TextbookLesson | null
  last_test: { score: number; at: string } | null
}

export function getTextbookProgress(signal?: AbortSignal): Promise<{ textbooks: TextbookProgress[] }> {
  return json('/textbook-progress', { signal })
}

export interface WeekLanguage {
  lang: LangCode
  name: string
  minutes: number
  days: number
  reviews: number
  new_words: number
  /** Share of memory tests passed (null: no tests this week). */
  retention: number | null
  memory_tests: number
  slipped: { word: string; times: number }[]
  mistakes: { type: string; count: number; example: { wrong: string; right: string }; from: string | null }[]
  sessions: { planned: number; done: number; by_kind: Record<string, { planned: number; done: number }> }
  /** Input: texts read and their words (characters in Japanese), listening sentences, talk turns. */
  input?: { texts: number; words: number; listening: number; talk_turns: number }
}

export interface WeeklyReview {
  week: string
  end: string
  languages: WeekLanguage[]
  plan_changes: PlanChange[]
  note: string | null
  /** claude: the instructor's review; facts: a summary built from the numbers. */
  source: 'claude' | 'facts' | null
  previous: string
  next: string | null
  current: boolean
}

export function getWeeklyReview(week?: string, signal?: AbortSignal): Promise<WeeklyReview> {
  const search = new URLSearchParams({ tz: browserTimeZone() })
  if (week) search.set('week', week)
  return json(`/weekly-review?${search}`, { signal })
}

export function listCourses(lang: LangCode): Promise<{ courses: CourseSummary[] }> {
  return json(`/${lang}/courses`)
}

export async function uploadCourse(lang: LangCode, file: File): Promise<CourseSummary> {
  const body = new FormData()
  body.append('file', file)
  const response = await apiFetch(`${endpoint}/${lang}/courses`, { method: 'POST', body })
  if (!response.ok) {
    let detail = `Upload failed (${response.status})`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') detail = data.detail
    } catch {
      /* keep the generic message */
    }
    throw new Error(detail)
  }
  return response.json()
}

export function getCourse(id: string): Promise<{ course: CourseSummary; lessons: Lesson[] }> {
  return json(`/courses/${id}`)
}

export function deleteCourse(id: string): Promise<unknown> {
  return json(`/courses/${id}`, { method: 'DELETE' })
}

export function editLesson(courseId: string, lessonId: string, changes: Partial<Pick<LessonData, 'title' | 'summary' | 'objectives' | 'vocabulary'>>): Promise<Lesson> {
  return json(`/courses/${courseId}/lessons/${lessonId}`, { method: 'PUT', body: JSON.stringify(changes) })
}

export function studyLesson(courseId: string, lessonId: string): Promise<{ queued: number }> {
  return json(`/courses/${courseId}/lessons/${lessonId}/study`, { method: 'POST' })
}

export function retryLesson(courseId: string, lessonId: string): Promise<unknown> {
  return json(`/courses/${courseId}/lessons/${lessonId}/retry`, { method: 'POST' })
}

export function checkLesson(
  courseId: string,
  lessonId: string,
  answers: { index: number; answer?: string; self?: boolean }[],
): Promise<{ score: number; passed: boolean; results: { index: number; correct: boolean; answer: string }[] }> {
  return json(`/courses/${courseId}/lessons/${lessonId}/check`, { method: 'POST', body: JSON.stringify({ answers }) })
}

// ---------- instructor: study plan, drills, personas ----------

export type SessionKind = 'review' | 'lesson' | 'talk' | 'drill' | 'forms' | 'reading' | 'listening' | 'test' | 'mock'

/** balanced, or input: most activities reading and listening. */
export type InputMix = 'balanced' | 'input'

export interface PlanSession {
  id: string
  lang: LangCode
  day: string
  week: number
  kind: SessionKind
  title: string
  detail: string
  minutes: number
  /** HH:MM the session starts; the day's sessions run back to back. */
  start: string | null
  target: string | null
  done: boolean
  link: string
  on_calendar: boolean
}

export type PlanPriority = 'focus' | 'steady' | 'maintain' | 'paused'

export interface PlanLanguageSettings {
  code: LangCode
  priority: PlanPriority
  /** Textbook lessons a week; null lets the instructor choose. */
  pace: number | null
  /** Finish this book by this date (the pace follows from it). from_exam: worked out from the exam goal. */
  target: { course_id: string; date: string; from_exam?: boolean } | null
  /** An exam to work back from; its last weeks get mock sections. */
  exam?: { id: string; date: string } | null
  input?: InputMix
  /** What the learner wants from this language, in their own words. */
  focus?: string
}

export interface ExamGoal {
  id: string
  date: string
  name: string
  level: string
  sections: string[]
}

export interface PlanSettings {
  weeks: number
  weekdays: number[]
  minutes: number
  time: string
  tz: string
  start?: string
  languages: PlanLanguageSettings[]
}

/** What the plan decided for one language. Null fields: a plan merged from the old per-language plans. */
export interface PlanLanguage {
  code: LangCode
  priority: PlanPriority
  share: number | null
  sessions: number | null
  review_minutes: number | null
  card_seconds: number | null
  daily_new: number | null
  new_limit: number | null
  lessons: number | null
  pace: number | null
  target?: { course_id: string; date: string; from_exam?: boolean } | null
  exam?: ExamGoal | null
  /** Mock exam sections in this plan. */
  mocks?: number
  /** Back into a dormant language: readings, talks and error hunts instead of textbook lessons. */
  fast_track?: boolean
  input?: InputMix
  /** Reading and listening sessions in this plan. */
  input_sessions?: number
  overview: string
  weeks: { week: number; goal: string }[]
  source: 'claude' | 'local' | 'rules' | null
}

export type PlanWarning =
  | { type: 'reviews_fill_day'; minutes: number }
  | { type: 'pace_short'; lang: LangCode; sessions: number }

export type PlanChange =
  | { type: 'merged'; at: string; count: number }
  | { type: 'on_track'; at: string }
  | { type: 'moved'; at: string; lang: LangCode; count: number }
  | { type: 'missed'; at: string; lang: LangCode; count: number }
  | { type: 'new_words'; at: string; lang: LangCode; from: number; to: number; retention: number }

export interface PlanCourse {
  id: string
  title: string
  status: string
  total: number
  ready: number
  passed: number
  /** Projected finish day, 'done', or null when the plan has no lessons for it. */
  finish: string | null
}

export interface PlanView {
  plan: {
    created_at: string
    settings: PlanSettings
    languages: PlanLanguage[]
    warnings: PlanWarning[]
    changes: PlanChange[]
    source: 'claude' | 'local' | 'rules' | 'merged'
    done: number
    total: number
  } | null
  sessions: PlanSession[]
  today?: PlanSession[]
  courses?: Partial<Record<LangCode, PlanCourse[]>>
}

export interface PlanSetup {
  languages: {
    code: LangCode
    level: string
    daily_new: number
    due_per_day: number
    card_seconds: number
    review_minutes: number
    courses: Omit<PlanCourse, 'finish'>[]
    exams?: { id: string; name: string; level: string }[]
  }[]
  close_pairs: LangCode[][]
  limits: { min_minutes: number; max_minutes: number; max_weeks: number; review_share: number }
}

export type CheckResult = { score: number; passed: boolean; results: { index: number; correct: boolean; answer: string }[] }

export interface Drill {
  id: string
  lang: LangCode
  topic: string
  session_id: string | null
  exercises: Exercise[]
  source: string
  best: number | null
  passed: boolean
  created_at: string
}

export interface Persona {
  id: string
  name: string
  role: string
  scene: string
}

const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone

/** The shared plan as seen from one language. */
export function getPlan(lang: LangCode, signal?: AbortSignal): Promise<PlanView> {
  return json(`/${lang}/plan?tz=${encodeURIComponent(browserZone())}`, { signal })
}

/** The one study plan for every language. */
export function getStudyPlan(signal?: AbortSignal): Promise<PlanView> {
  return json(`/plan?tz=${encodeURIComponent(browserZone())}`, { signal })
}

export function getPlanSetup(signal?: AbortSignal): Promise<PlanSetup> {
  return json(`/plan/setup?tz=${encodeURIComponent(browserZone())}`, { signal })
}

export function createStudyPlan(settings: Omit<PlanSettings, 'tz' | 'start'>): Promise<PlanView> {
  return json('/plan', { method: 'POST', body: JSON.stringify({ ...settings, tz: browserZone() }) })
}

export function deleteStudyPlan(): Promise<{ deleted: boolean }> {
  return json(`/plan?tz=${encodeURIComponent(browserZone())}`, { method: 'DELETE' })
}

export function setSessionDone(sessionId: string, done: boolean): Promise<{ id: string; done: boolean }> {
  return json(`/plan/sessions/${sessionId}/done`, { method: 'POST', body: JSON.stringify({ done }) })
}

export function getTodayPlan(signal?: AbortSignal): Promise<{ sessions: PlanSession[] }> {
  return json(`/plan/today?tz=${encodeURIComponent(browserZone())}`, { signal })
}

export function listDrills(lang: LangCode): Promise<{ drills: Drill[] }> {
  return json(`/${lang}/drills`)
}

export function newDrill(lang: LangCode, body: { topic?: string; session_id?: string; mixup?: string }): Promise<Drill> {
  return json(`/${lang}/drills`, { method: 'POST', body: JSON.stringify(body) })
}

export function checkDrill(
  lang: LangCode,
  drillId: string,
  answers: { index: number; answer?: string; self?: boolean }[],
): Promise<CheckResult & { best: number }> {
  return json(`/${lang}/drills/${drillId}/check`, { method: 'POST', body: JSON.stringify({ answers }) })
}

export function getPersonas(lang: LangCode): Promise<{ personas: Persona[] }> {
  return json(`/${lang}/personas`)
}

// ---------- lesson tests ----------

export type TestScope = 'lesson' | 'so_far'

export interface TestExercise extends Exercise {
  lesson: string
  point: string
}

export interface TestResultItem {
  index: number
  correct: boolean
  answer: string
  given: string
  note: string
  lesson: string | null
  point: string
}

export interface TestPoint {
  point: string
  right: number
  total: number
  score: number
}

export interface TestResult {
  score: number
  passed: boolean
  best: number
  results: TestResultItem[]
  points: TestPoint[]
}

export interface LessonTest {
  id: string
  lang: LangCode
  scope: TestScope
  lessons: { id: string; title: string }[]
  session_id: string | null
  exercises: TestExercise[]
  source: 'claude'
  best: number | null
  attempts: number
  passed: boolean
  last: Omit<TestResult, 'passed' | 'best'> | null
  created_at: string
}

/** A test asked for while Claude (the Mac) was unreachable; written once it is back. */
export interface QueuedTest {
  id: string
  lang: LangCode
  scope: TestScope
  lesson_id: string | null
  session_id: string | null
  status: 'waiting' | 'done' | 'failed'
  created_at: string
}

export interface TestOverview {
  tests: Omit<LessonTest, 'exercises'>[]
  queued: QueuedTest[]
  current: { id: string; title: string } | null
  so_far: number
}

export function listTests(lang: LangCode): Promise<TestOverview> {
  return json(`/${lang}/tests`)
}

export function newTest(lang: LangCode, body: { scope?: TestScope; lesson_id?: string; session_id?: string }): Promise<LessonTest | { queued: QueuedTest }> {
  return json(`/${lang}/tests`, { method: 'POST', body: JSON.stringify(body) })
}

export function getTest(lang: LangCode, testId: string): Promise<LessonTest> {
  return json(`/${lang}/tests/${testId}`)
}

/** Claude couldn't mark these translations (the Mac is off): the learner compares and decides. */
export type NeedsSelf = { needs_self: { index: number; answer: string }[] }

export function checkTest(
  lang: LangCode,
  testId: string,
  answers: { index: number; answer: string; self?: boolean }[],
): Promise<TestResult | NeedsSelf> {
  return json(`/${lang}/tests/${testId}/check`, { method: 'POST', body: JSON.stringify({ answers }) })
}

// ---------- graded reading ----------

export interface GlossaryEntry {
  form: string
  lemma: string
  meaning: string
  reading?: string
  lexeme_id: string | null
  status: 'learning' | 'known' | 'skipped' | 'queued' | null
}

export interface ReadingSummary {
  id: string
  lang: LangCode
  topic: string
  level: Level
  session_id: string | null
  title: string
  title_en: string
  source: string
  best: number | null
  passed: boolean
  created_at: string
  /** A story series: its first part's id, and this part's number. */
  series?: string | null
  part?: number | null
  /** Share of the running words the learner knew when it was written (0–1). */
  coverage?: number | null
}

export interface Reading extends ReadingSummary {
  text: string
  translation: string
  romaji: string
  glossary: GlossaryEntry[]
  questions: Exercise[]
  /** The same share now, with the words learned since. */
  coverage_now?: number | null
}

export function listReadings(lang: LangCode): Promise<{ readings: ReadingSummary[] }> {
  return json(`/${lang}/readings`)
}

/** topic 'series': the next part of the newest series (or part 1); continue_from: that reading's series. */
export function newReading(lang: LangCode, body: { topic?: string; session_id?: string; continue_from?: string }): Promise<Reading> {
  return json(`/${lang}/readings`, { method: 'POST', body: JSON.stringify(body) })
}

export function getReading(lang: LangCode, id: string): Promise<Reading> {
  return json(`/${lang}/readings/${id}`)
}

export function checkReading(
  lang: LangCode,
  id: string,
  answers: { index: number; answer?: string; self?: boolean }[],
): Promise<CheckResult & { best: number }> {
  return json(`/${lang}/readings/${id}/check`, { method: 'POST', body: JSON.stringify({ answers }) })
}

export function queueReadingWords(lang: LangCode, lexemeIds: string[]): Promise<{ queued: number }> {
  return json(`/${lang}/readings/queue`, { method: 'POST', body: JSON.stringify({ lexeme_ids: lexemeIds }) })
}

// ---------- speaking ----------

export interface SpeechStatus {
  available: boolean
  model: string
  ready: boolean
  loading: boolean
  error: string | null
  /** The https address of this app (the microphone needs it). */
  secure_url: string | null
}

export type WordMark = 'ok' | 'close' | 'missed'

export interface SpeechResult {
  text: string
  seconds: number
  /** Present when the clip was a read-aloud of known text. */
  comparison?: { words: { text: string; mark: WordMark }[]; score: number }
}

export function getSpeechStatus(): Promise<SpeechStatus> {
  return json('/speech/status')
}

export async function recognizeSpeech(lang: LangCode, audio: Blob, expected?: string): Promise<SpeechResult> {
  const body = new FormData()
  const extension = audio.type.includes('mp4') ? 'm4a' : audio.type.includes('ogg') ? 'ogg' : 'webm'
  body.append('audio', audio, `speech.${extension}`)
  if (expected) body.append('expected', expected)
  const response = await apiFetch(`${endpoint}/${lang}/speech`, { method: 'POST', body })
  if (!response.ok) {
    let detail = `Speech recognition failed (${response.status})`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') detail = data.detail
    } catch {
      /* keep the generic message */
    }
    throw new Error(detail)
  }
  return response.json()
}

// ---------- progress analytics (deepglottt/language_learning/analytics.py) ----------

export interface Rate {
  passed: number
  total: number
  /** null when there was nothing to measure */
  rate: number | null
}

export type MasteryStatus = 'mastered' | 'solid' | 'practising' | 'new'

export interface ProgressReport {
  activity: {
    days: { date: string; reviews: number; new: number; minutes: number }[]
    streak: number
    studied_today: boolean
    best_streak: number
    study_days: number
    reviews_total: number
    minutes_total: number
  }
  retention: {
    target: number
    recent: Rate
    young: Rate
    mature: Rate
    weeks: ({ week: string } & Rate)[]
  }
  growth: {
    weeks: { week: string; words: number }[]
    words: number
    known: number
    learning: number
    mature: number
  }
  forecast: { days: { date: string; due: number }[]; due_now: number }
  grammar: {
    points: { point: string; score: number | null; seen_in: string[]; status: MasteryStatus }[]
    counts: Partial<Record<MasteryStatus, number>>
    areas: { type: string; recent: number; earlier: number; total: number }[]
  }
  /** Listening sentences answered in the last 30 days. */
  listening: { sentences: number; caught: number; average: number | null }
  /** Whether review timing is fitted to this learner yet (deepglottt/language_learning/srs_tuning.py). */
  schedule: { personal: boolean; reviews: number; needed: number; fitted_reviews: number; fitted_at: string | null }
  mistakes: {
    weeks: { week: string; mistakes: number; checked: number }[]
    total: number
    repeated: { right: string; type: string; wrong: string[]; count: number; last: string }[]
  }
}

export function getProgress(lang: LangCode, signal?: AbortSignal): Promise<ProgressReport> {
  return json(`/${lang}/progress?tz=${encodeURIComponent(browserTimeZone())}`, { signal })
}

// ---------- listening (deepglottt/language_learning/listening.py) ----------

export interface ListeningItem {
  text: string
  translation: string
  /** Japanese: the sentence in hiragana. */
  reading?: string
}

export interface ListeningSet {
  id: string
  lang: LangCode
  level: Level
  focus: string | null
  source: 'claude' | 'local' | 'readings'
  created_at: string
  best: number | null
  /** Best score per sentence; null until tried. */
  results: (number | null)[]
  items: ListeningItem[]
}

export interface ListeningSummary {
  id: string
  created_at: string
  focus: string | null
  best: number | null
  count: number
  done: number
}

export interface ListeningCheck {
  words: { text: string; mark: WordMark }[]
  score: number
  passed: boolean
  text: string
  translation: string
  reading?: string | null
  answer: string
  set_best: number | null
}

export function getListeningSets(lang: LangCode): Promise<{ sets: ListeningSummary[] }> {
  return json(`/${lang}/listening`)
}

export function newListeningSet(lang: LangCode, focus?: string): Promise<ListeningSet> {
  return json(`/${lang}/listening`, { method: 'POST', body: JSON.stringify({ focus: focus || null }) })
}

export function getListeningSet(lang: LangCode, id: string): Promise<ListeningSet> {
  return json(`/${lang}/listening/${id}`)
}

export function checkListening(lang: LangCode, id: string, index: number, answer: string): Promise<ListeningCheck> {
  return json(`/${lang}/listening/${id}/check`, { method: 'POST', body: JSON.stringify({ index, answer }) })
}

// ---------- mix-ups between languages (deepglottt/language_learning/mixups.py) ----------

export interface MixupGroup {
  /** The language the mistakes came from, e.g. "English". */
  source: string
  count: number
  /** In the last 30 days. */
  recent: number
  examples: { type: string; wrong: string; right: string; why: string }[]
}

export interface Lookalike {
  lexeme_id: string
  word: string
  meaning: string
  started: boolean
  kind: 'false_friend' | 'look_alike'
  other_lang: string
  other_name: string
  term: string
  other_meaning: string | null
}

export interface Mixups {
  groups: MixupGroup[]
  lookalikes: Lookalike[]
  others: { code: string; name: string }[]
}

export function getMixups(lang: LangCode): Promise<Mixups> {
  return json(`/${lang}/mixups`)
}

// ---------- forms trainer (deepglottt/language_learning/inflection.py) ----------

export interface FormParadigm {
  key: string
  name: string
  pos: 'verb' | 'noun' | 'adj'
  level: string
  /** At or below the learner's level. */
  suggested: boolean
  /** How many of the learner's own words have this table. */
  own_words: number
  best: number | null
  last: number | null
  sets: number
}

export interface FormItem {
  word: string
  gloss: string
  cell: string
  /** Accepted answers, the form itself first. */
  answers: string[]
  before: string
  after: string
  label: string
}

export interface FormSet {
  paradigm: string
  name: string
  items: FormItem[]
  /** The pattern and the words' tables, taught before the gaps until the paradigm is learned. */
  lesson: { tip: string; words: { word: string; gloss: string; rows: FormTable['rows'] }[] } | null
}

export interface FormCheck {
  results: { word: string; cell: string; given: string; answer: string; correct: boolean; close: boolean }[]
  right: number
  total: number
  score: number
  best: number
  sets: number
  new_best: boolean
}

export interface FormTable {
  paradigm: string
  name: string
  rows: { cell: string; forms: string[]; before: string; after: string; label: string }[]
}

export function getFormParadigms(lang: LangCode): Promise<{ paradigms: FormParadigm[] }> {
  return json(`/${lang}/forms`)
}

export function newFormSet(lang: LangCode, paradigm: string, word?: string): Promise<FormSet> {
  return json(`/${lang}/forms`, { method: 'POST', body: JSON.stringify({ paradigm, word: word || null }) })
}

export function checkForms(lang: LangCode, paradigm: string, answers: { word: string; cell: string; given: string }[]): Promise<FormCheck> {
  return json(`/${lang}/forms/check`, { method: 'POST', body: JSON.stringify({ paradigm, answers }) })
}

export function getFormTable(lang: LangCode, word: string): Promise<{ word: string; tables: FormTable[] }> {
  return json(`/${lang}/forms/table?word=${encodeURIComponent(word)}`)
}

// ---------- Japanese script track (deepglottt/language_learning/script_track.py) ----------

export interface ScriptPracticeStats {
  drawn: number
  clean: number
  last_at?: string
}

export interface KanaCell extends ScriptPracticeStats {
  char: string
  romaji: string
  script: 'hiragana' | 'katakana'
  strokes: number
  status: WordStatus | null
}

export interface KanjiCell extends ScriptPracticeStats {
  char: string
  meanings: string[]
  strokes: number
  /** The learner's words it's in (up to three). */
  words: string[]
  known: boolean
}

export interface ScriptOverview {
  kana: KanaCell[]
  kana_learned: number
  kanji: KanjiCell[]
  coming: { char: string; meanings: string[]; strokes: number; word: string }[]
}

export interface ScriptStroke {
  d: string
  type?: string
}

export interface ScriptCharacter {
  char: string
  kind: 'kana' | 'kanji'
  strokes: ScriptStroke[]
  practice: ScriptPracticeStats
  romaji?: string
  script?: string
  parts?: { char: string; radical: boolean; position: string; meanings?: string[] }[]
  meanings?: string[]
  on?: string[]
  kun?: string[]
  grade?: number | null
  jlpt?: number | null
  words?: { word: string; reading: string; gloss: string; status: string | null }[]
}

export function getScript(): Promise<ScriptOverview> {
  return json('/ja/script')
}

export function getScriptCharacter(char: string): Promise<ScriptCharacter> {
  return json(`/ja/script/char?c=${encodeURIComponent(char)}`)
}

export function recordScriptPractice(char: string, mistakes: number): Promise<ScriptPracticeStats> {
  return json('/ja/script/practice', { method: 'POST', body: JSON.stringify({ char, mistakes }) })
}

// ---------- your own material (deepglottt/language_learning/own_material.py) ----------

export interface MaterialWord {
  word: string
  lexeme_id: string | null
  /** In the starter deck; otherwise a word from the bigger dictionary. */
  in_deck: boolean
  rank: number
  pos: string
  meaning: string
  reading: string
  count: number
  /** Forms it appeared in ("ging" for gehen). */
  seen_as: string[]
  sentence: string
  at_level: boolean
  book?: string
}

export interface MaterialAnalysis {
  words: MaterialWord[]
  unknown: number
  tokens: number
  known_share: number | null
  level: string
  reading_id?: string
}

export interface KindleLookups {
  kind: 'koreader' | 'kindle'
  looked_up: number
  unmatched: number
  words: MaterialWord[]
}

export interface SubtitleWords extends MaterialAnalysis {
  file: string
  lines: number
  preteach: MaterialWord[]
}

export function analyzeText(lang: LangCode, text: string, title = '', keep = false): Promise<MaterialAnalysis> {
  return json(`/${lang}/material/text`, { method: 'POST', body: JSON.stringify({ text, title, keep }) })
}

export function addMaterialWords(lang: LangCode, words: { word: string; sentence: string }[], source: string): Promise<{ added: number; queued: number }> {
  return json(`/${lang}/material/add`, { method: 'POST', body: JSON.stringify({ words, source }) })
}

function upload<T>(path: string, file: File): Promise<T> {
  const form = new FormData()
  form.append('file', file)
  return json(path, { method: 'POST', body: form })
}

export function importKindle(lang: LangCode, file: File): Promise<KindleLookups> {
  return upload(`/${lang}/material/kindle`, file)
}

export function importSubtitles(lang: LangCode, file: File): Promise<SubtitleWords> {
  return upload(`/${lang}/material/subtitles`, file)
}

// ---------- writing journal (deepglottt/language_learning/journal.py) ----------

export interface JournalFeedback {
  correct: boolean
  corrected: string
  issues: { type: string; wrong: string; right: string; why: string; interference: string | null }[]
  note: string
}

export interface JournalEntry {
  id: string
  lang: LangCode
  text: string
  feedback: JournalFeedback | null
  created_at: string
  /** The tutor couldn't be reached; the entry is saved. */
  pending?: boolean
}

export function getJournal(lang: LangCode): Promise<{ entries: JournalEntry[] }> {
  return json(`/${lang}/journal`)
}

export function writeJournal(lang: LangCode, text: string): Promise<JournalEntry> {
  return json(`/${lang}/journal`, { method: 'POST', body: JSON.stringify({ text }) })
}

export function correctJournal(lang: LangCode, id: string): Promise<JournalEntry> {
  return json(`/${lang}/journal/${id}/correct`, { method: 'POST' })
}

// ---------- ears and mouth (deepglottt/language_learning/ears.py) ----------

export interface ShadowItem {
  text: string
  translation: string
  ruby: Ruby | null
  /** "examples" (a card's example) or where the learner's own sentence came from. */
  source: string
  word: string
}

export function getShadowing(lang: LangCode): Promise<{ items: ShadowItem[]; level: string; pass: number }> {
  return json(`/${lang}/shadowing`)
}

export function saveShadowing(lang: LangCode, text: string, score: number): Promise<{ ok: boolean }> {
  return json(`/${lang}/shadowing`, { method: 'POST', body: JSON.stringify({ text, score }) })
}

export interface SoundContrast {
  id: string
  label: string
  sounds: string[]
  pairs: number
  seen: number
  /** Share right over the last 20 answers; null before the first set. */
  accuracy: number | null
}

export interface PairOption {
  word: string
  meaning: string
  sound: string
  /** What the voice reads (the kana reading in Japanese). */
  say: string
}

export interface PairSet {
  contrast: string
  label: string
  sounds: string[]
  items: { options: [PairOption, PairOption]; answer: 0 | 1 }[]
}

export function getContrasts(lang: LangCode): Promise<{ contrasts: SoundContrast[] }> {
  return json(`/${lang}/pairs`)
}

export function getPairSet(lang: LangCode, contrast?: string): Promise<PairSet> {
  const query = contrast ? `?contrast=${encodeURIComponent(contrast)}` : ''
  return json(`/${lang}/pairs/set${query}`)
}

export function savePairs(lang: LangCode, contrast: string, answers: { heard: string; picked: string }[]): Promise<{ right: number; total: number; accuracy: number | null }> {
  return json(`/${lang}/pairs`, { method: 'POST', body: JSON.stringify({ contrast, answers }) })
}

export type VoiceCommand = 'again' | 'hard' | 'good' | 'easy' | 'repeat' | 'stop'

/** A spoken grade for hands-free review, in the interface language. */
export async function recognizeCommand(audio: Blob, language: string, words: Record<VoiceCommand, string[]>): Promise<{ text: string; command: VoiceCommand | null }> {
  const body = new FormData()
  const extension = audio.type.includes('mp4') ? 'm4a' : audio.type.includes('ogg') ? 'ogg' : 'webm'
  body.append('audio', audio, `command.${extension}`)
  body.append('language', language)
  body.append('words', JSON.stringify(words))
  return json('/speech/command', { method: 'POST', body })
}

// ---------- Anki decks and backups (anki.py, backup.py) ----------

export interface AnkiPreview {
  token: string
  decks: string[]
  notes: number
  /** The note fields the words were read from. */
  fields: string[]
  matched: number
  /** Words past the starter deck (they get their own cards). */
  past_deck: number
  counts: { known: number; learning: number; new: number }
  unmatched: number
  unmatched_sample: string[]
  sample: { word: string; meaning: string; progress: 'known' | 'learning' | 'new' }[]
}

export function previewAnki(lang: LangCode, file: File): Promise<AnkiPreview> {
  return upload(`/${lang}/anki/preview`, file)
}

export function importAnki(lang: LangCode, token: string): Promise<{ known: number; learning: number; queued: number; kept: number }> {
  return json(`/${lang}/anki/import`, { method: 'POST', body: JSON.stringify({ token }) })
}

/** Download links (the session cookie goes along). */
export function ankiExportHref(lang: LangCode): string {
  return apiUrl(`${endpoint}/${lang}/anki/export`)
}

/** One word in the small format of the desk: the word of the day and Glotti's quick card. */
export interface DeskWord {
  id: string
  lang: LangCode
  language: string
  word: string
  article: string | null
  reading: string | null
  romanization: string | null
  ipa: string | null
  audio: string | null
  pos: string | null
  meaning: string
  example: string | null
  translation: string | null
  context: string | null
  is_new: boolean
}

export function getWordOfTheDay(signal?: AbortSignal): Promise<{ date: string; word: DeskWord | null }> {
  return json(`/word-of-the-day?tz=${encodeURIComponent(browserTimeZone())}`, { signal })
}

export function backupHref(): string {
  return apiUrl(`${endpoint}/backup`)
}

export function restoreBackup(file: File): Promise<{ words: number; reviews: number; languages: LangCode[]; kept: string }> {
  return upload('/backup/restore', file)
}

// ---------- the chat's Language menu (deepglottt/language_learning/chat_focus.py) ----------

export interface ChatFocusLanguage {
  code: LangCode
  native_name: string
  level: string
  lessons: { id: string; title: string; passed: boolean; current: boolean }[]
}

export function getChatFocus(signal?: AbortSignal): Promise<{ languages: ChatFocusLanguage[] }> {
  return json('/chat-focus', { signal })
}
