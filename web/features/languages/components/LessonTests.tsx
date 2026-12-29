'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Check, ClipboardCheck, Clock, RotateCcw, X } from 'lucide-react'
import {
  checkTest,
  getTest,
  LANGUAGE_ACCENT,
  listTests,
  newTest,
  type LangCode,
  type LessonTest,
  type TestOverview,
  type TestResult,
  type TestScope,
} from '../api'
import { TutorOffNote } from './AiTutor'
import KeyboardButton from './KeyboardButton'

const card = 'rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4'
const small = 'rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'
const primary = 'rounded-lg bg-[var(--primary)] px-4 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'
const field = 'w-full max-w-md rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-[13.5px] outline-none focus:border-[var(--primary)]'
const VOCABULARY = 'vocabulary'

type Translate = (key: string, vars?: Record<string, unknown>) => string

export function testTitle(t: Translate, test: Pick<LessonTest, 'scope' | 'lessons'>): string {
  const last = test.lessons[test.lessons.length - 1]?.title ?? ''
  return test.scope === 'lesson' || test.lessons.length < 2
    ? t('test.titleLesson', { title: last })
    : t('test.titleSoFar', { count: test.lessons.length, title: last })
}

const percent = (score: number) => Math.round(score * 100)

/** One test: answer every question, hand it in, see what was right and which points need work. */
export function TestRunner({ lang, test, onBack, onRetake }: {
  lang: LangCode
  test: LessonTest
  onBack: () => void
  onRetake?: () => void
}) {
  const { t } = useTranslation()
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [result, setResult] = useState<TestResult | null>(null)
  // Translations Claude couldn't mark (Mac off): the expected answer, and the learner's verdict.
  const [toMark, setToMark] = useState<Record<number, string>>({})
  const [selfMarks, setSelfMarks] = useState<Record<number, boolean>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lessonTitle = (id: string) => test.lessons.find(l => l.id === id)?.title
  const showLesson = test.lessons.length > 1

  async function handIn() {
    setBusy(true)
    setError(null)
    try {
      const outcome = await checkTest(
        lang,
        test.id,
        test.exercises.map((_e, index) => (index in selfMarks ? { index, answer: answers[index] ?? '', self: selfMarks[index] } : { index, answer: answers[index] ?? '' })),
      )
      if ('needs_self' in outcome) setToMark(Object.fromEntries(outcome.needs_self.map(item => [item.index, item.answer])))
      else setResult(outcome)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  function again() {
    setAnswers({})
    setResult(null)
    setToMark({})
    setSelfMarks({})
  }

  const waitingForMarks = Object.keys(toMark).some(index => !(Number(index) in selfMarks))

  const weak = (result?.points ?? []).filter(p => p.score < 0.8)
  return (
    <div className="flex flex-col gap-3">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('test.back')}
      </button>
      <header>
        <h2 className="text-[19px] font-semibold">{testTitle(t, test)}</h2>
        <p className="text-[12px] text-[var(--muted-foreground)]">
          {t('test.intro')}
        </p>
      </header>
      <section className={card}>
        <ol className="flex flex-col gap-5">
          {test.exercises.map((exercise, index) => {
            const outcome = result?.results[index]
            return (
              <li key={index} className="flex flex-col gap-2">
                <p className="text-[14px]">
                  <span className="mr-2 text-[12px] text-[var(--muted-foreground)]">{index + 1}.</span>
                  {exercise.type === 'translate' ? <>{t('course.translate')}: <i>{exercise.prompt}</i></> : <span lang={lang}>{exercise.prompt}</span>}
                </p>
                {showLesson && lessonTitle(exercise.lesson) && (
                  <p className="-mt-1 text-[11.5px] text-[var(--muted-foreground)]">{t('test.fromLesson', { title: lessonTitle(exercise.lesson) })}</p>
                )}
                {exercise.type === 'choice' ? (
                  <div className="flex flex-wrap gap-2">
                    {exercise.choices?.map(choice => (
                      <button
                        key={choice}
                        type="button"
                        lang={lang}
                        disabled={Boolean(result)}
                        onClick={() => setAnswers(a => ({ ...a, [index]: choice }))}
                        className={`rounded-lg border px-3 py-1.5 text-[13px] ${answers[index] === choice ? 'border-[var(--primary)] bg-[var(--primary)]/10' : 'border-[var(--border)] hover:bg-[var(--muted)]'}`}
                      >
                        {choice}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                  <input
                    lang={lang}
                    value={answers[index] ?? ''}
                    disabled={Boolean(result) || index in toMark}
                    placeholder={exercise.type === 'translate' ? t('test.typeTranslation') : undefined}
                    aria-label={exercise.type === 'translate' ? t('test.typeTranslation') : t('test.typeAnswer')}
                    onChange={e => setAnswers(a => ({ ...a, [index]: e.target.value }))}
                    className={exercise.type === 'fill' ? `${field} max-w-64` : field}
                  />
                  {!result && !(index in toMark) && <KeyboardButton />}
                  </div>
                )}
                {!result && index in toMark && (
                  <div className="flex flex-col gap-1.5 rounded-lg bg-[var(--secondary)] px-3 py-2 text-[12.5px]">
                    <span className="text-[var(--muted-foreground)]">{t('test.selfCheck')}</span>
                    <span lang={lang} className="font-medium text-[var(--dt-good)]">{toMark[index]}</span>
                    <div className="flex gap-2">
                      <button type="button" onClick={() => setSelfMarks(m => ({ ...m, [index]: true }))} className={`${small} ${selfMarks[index] === true ? 'border-[#22a06b] text-[var(--dt-good)]' : ''}`}>{t('Yes')}</button>
                      <button type="button" onClick={() => setSelfMarks(m => ({ ...m, [index]: false }))} className={`${small} ${selfMarks[index] === false ? 'border-[#e0525a] text-[#e0525a]' : ''}`}>{t('No')}</button>
                    </div>
                  </div>
                )}
                {outcome && (
                  <div className={`flex items-start gap-1.5 text-[12.5px] ${outcome.correct ? 'text-[var(--dt-good)]' : 'text-[#e0525a]'}`}>
                    {outcome.correct ? <Check size={14} className="mt-0.5 shrink-0" /> : <X size={14} className="mt-0.5 shrink-0" />}
                    <span>
                      {outcome.correct ? t('course.right') : <span lang={lang}>{t('course.answerWas', { answer: outcome.answer })}</span>}
                      {outcome.note && <span className="block text-[var(--muted-foreground)]">{outcome.note}</span>}
                    </span>
                  </div>
                )}
              </li>
            )
          })}
        </ol>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          {result ? (
            <>
              <span className={`text-[14px] font-semibold ${result.passed ? 'text-[var(--dt-good)]' : 'text-[var(--dt-warn)]'}`}>
                {t('course.score', { score: percent(result.score) })} {result.passed ? t('course.passed') : ''}
              </span>
              <button type="button" onClick={again} className={`${small} inline-flex items-center gap-1`}><RotateCcw size={12} /> {t('test.retry')}</button>
              {onRetake && <button type="button" onClick={onRetake} className={small}>{t('test.new')}</button>}
            </>
          ) : (
            <button type="button" disabled={busy || waitingForMarks} onClick={() => void handIn()} className={primary}>
              {busy ? t('test.marking') : t('test.handIn')}
            </button>
          )}
          {error && <span role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</span>}
        </div>
      </section>
      {result && result.points.length > 0 && (
        <section className={card}>
          <h3 className="mb-2 text-[14px] font-semibold">{t('test.byPoint')}</h3>
          <ul className="flex flex-col gap-2">
            {result.points.map(p => (
              <li key={p.point} className="flex items-center gap-3 text-[13.5px]">
                <span className="min-w-0 flex-1 truncate">{p.point === VOCABULARY ? t('test.vocabulary') : p.point}</span>
                <span className={`tabular-nums text-[12.5px] ${p.score >= 0.8 ? 'text-[var(--dt-good)]' : 'text-[var(--dt-warn)]'}`}>{p.right}/{p.total}</span>
                {p.score < 0.8 && p.point !== VOCABULARY && (
                  <Link href={`/languages/${lang}?tab=plan&drillTopic=${encodeURIComponent(p.point)}`} className={small}>
                    {t('test.drill')}
                  </Link>
                )}
              </li>
            ))}
          </ul>
          {weak.length === 0 && <p className="mt-2 text-[12.5px] text-[var(--muted-foreground)]">{t('test.allSolid')}</p>}
        </section>
      )}
    </div>
  )
}

/** How often the list is re-read while a queued test waits for the Mac. */
const QUEUE_REFRESH_MS = 60_000

/** Shown while the instructor writes a test. */
export function TestWriting({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  return (
    <div className={`${card} flex items-center gap-3`} role="status">
      <ClipboardCheck size={18} className="animate-pulse" style={{ color: LANGUAGE_ACCENT[lang] }} />
      <span className="text-[13.5px] text-[var(--muted-foreground)]">{t('test.writing')}</span>
    </div>
  )
}

/** Start a test, reopen a recent one. */
export function TestsPanel({ lang, onStart, onOpen, refresh = 0 }: {
  lang: LangCode
  onStart: (body: { scope: TestScope }) => void
  onOpen: (testId: string) => void
  /** Bump to re-read the list (e.g. after a test was queued). */
  refresh?: number
}) {
  const { t, i18n } = useTranslation()
  const [overview, setOverview] = useState<TestOverview | null>(null)
  const [tick, setTick] = useState(0)
  const waiting = overview?.queued?.length ?? 0

  useEffect(() => {
    let live = true
    listTests(lang).then(o => { if (live) setOverview(o) }).catch(() => undefined)
    return () => { live = false }
  }, [lang, refresh, tick])

  // A queued test is written in the background once the Mac is back: look again now and then.
  useEffect(() => {
    if (!waiting) return
    const timer = window.setInterval(() => setTick(n => n + 1), QUEUE_REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [waiting])

  if (!overview?.current) return null
  const date = new Intl.DateTimeFormat(i18n.language, { month: 'short', day: 'numeric' })
  return (
    <section className={card} data-tour="tour-tests">
      <TutorOffNote />
      <div className="mb-1 flex items-center gap-2">
        <ClipboardCheck size={16} className="text-[var(--muted-foreground)]" />
        <h2 className="text-[14px] font-semibold">{t('test.heading')}</h2>
      </div>
      <p className="mb-3 text-[12.5px] text-[var(--muted-foreground)]">{t('test.intro')}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} onClick={() => onStart({ scope: 'lesson' })}>
          {t('test.current', { title: overview.current.title })}
        </button>
        {overview.so_far > 1 && (
          <button type="button" className={small} onClick={() => onStart({ scope: 'so_far' })}>
            {t('test.soFar', { count: overview.so_far })}
          </button>
        )}
      </div>
      {waiting > 0 && (
        <p role="status" className="mt-3 flex items-center gap-2 text-[12.5px] text-[var(--muted-foreground)]">
          <Clock size={14} />
          {t('test.queued')}
        </p>
      )}
      {overview.tests.length > 0 && (
        <ul className="mt-3 divide-y divide-[var(--border)] border-t border-[var(--border)]">
          {overview.tests.map(test => (
            <li key={test.id}>
              <button type="button" onClick={() => onOpen(test.id)} className="flex w-full items-center gap-3 py-2 text-left text-[13px] hover:bg-[var(--muted)]/40">
                <span className="min-w-0 flex-1 truncate">{testTitle(t, test)}</span>
                <span className="text-[11.5px] text-[var(--muted-foreground)]">{date.format(new Date(test.created_at))}</span>
                <span className={`w-20 text-right text-[12px] tabular-nums ${test.best == null ? 'text-[var(--muted-foreground)]' : test.passed ? 'text-[var(--dt-good)]' : 'text-[var(--dt-warn)]'}`}>
                  {test.best == null ? t('test.notTried') : t('test.best', { score: percent(test.best) })}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

type Pending = { body: { scope?: TestScope; lesson_id?: string; session_id?: string } } | { id: string }

/** Writes (or reopens) a test and shows it; "writing" can take a few seconds. */
export function useLessonTest(lang: LangCode) {
  const [test, setTest] = useState<LessonTest | null>(null)
  const [writing, setWriting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Set when the Mac was away and the test was queued; bumps so the tests list refreshes.
  const [queued, setQueued] = useState(0)

  const open = useCallback(
    (what: Pending) => {
      setError(null)
      setWriting(true)
      const request = 'id' in what ? getTest(lang, what.id) : newTest(lang, what.body)
      request
        .then(result => {
          if ('queued' in result) setQueued(n => n + 1)
          else setTest(result)
        })
        .catch(err => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setWriting(false))
    },
    [lang],
  )
  const close = useCallback(() => {
    setTest(null)
    setError(null)
  }, [])
  return { test, writing, error, queued, open, close }
}
