'use client'

import { confirmAction } from '@/shared/ui/confirm'
import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, BookOpen, Check, ClipboardCheck, Pencil, Trash2 } from 'lucide-react'
import ExerciseSet from './ExerciseSet'
import TextbookDrop from './TextbookDrop'
import { TestRunner, TestWriting, useLessonTest } from './LessonTests'
import { lessonTopic } from '../lib/tabs'
import { useLessons, type LessonRef } from '../lib/useCurrentLesson'
import {
  checkLesson,
  compareLessonGrammar,
  deleteCourse,
  editLesson,
  getCourse,
  isLangCode,
  LANGUAGE_ACCENT,
  languageName,
  listCourses,
  ocrProgress,
  retryLesson,
  studyLesson,
  uploadCourse,
  type CourseSummary,
  type GrammarComparison,
  type LangCode,
  type Lesson,
} from '../api'

const card = 'rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4'
const small = 'rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'
const primary = 'rounded-lg bg-[var(--primary)] px-4 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'

function Exercises({ courseId, lesson, lang, onProgress }: { courseId: string; lesson: Lesson; lang: LangCode; onProgress: () => void }) {
  return (
    <ExerciseSet
      lang={lang}
      exercises={lesson.data?.exercises ?? []}
      onCheck={answers => checkLesson(courseId, lesson.id, answers)}
      onProgress={() => onProgress()}
    />
  )
}

function LessonEditor({ courseId, lesson, onSaved, onCancel }: { courseId: string; lesson: Lesson; onSaved: () => void; onCancel: () => void }) {
  const { t } = useTranslation()
  const data = lesson.data!
  const [title, setTitle] = useState(data.title)
  const [summary, setSummary] = useState(data.summary)
  const [objectives, setObjectives] = useState(data.objectives.join('\n'))
  const [vocab, setVocab] = useState(data.vocabulary.map(v => `${v.word} = ${v.meaning}`).join('\n'))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const field = 'w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13.5px] outline-none focus:border-[var(--primary)]'
  async function save() {
    setSaving(true)
    try {
      await editLesson(courseId, lesson.id, {
        title,
        summary,
        objectives: objectives.split('\n').map(s => s.trim()).filter(Boolean),
        vocabulary: vocab.split('\n').map(line => {
          const [word, ...meaning] = line.split('=')
          return { word: word.trim(), meaning: meaning.join('=').trim() }
        }).filter(v => v.word),
      })
      onSaved()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }
  return (
    <section className={`${card} flex flex-col gap-3`}>
      <label className="text-[12.5px] text-[var(--muted-foreground)]">{t('course.lessonTitle')}<input value={title} onChange={e => setTitle(e.target.value)} className={field} /></label>
      <label className="text-[12.5px] text-[var(--muted-foreground)]">{t('course.summary')}<textarea value={summary} rows={3} onChange={e => setSummary(e.target.value)} className={field} /></label>
      <label className="text-[12.5px] text-[var(--muted-foreground)]">{t('course.objectivesHint')}<textarea value={objectives} rows={4} onChange={e => setObjectives(e.target.value)} className={field} /></label>
      <label className="text-[12.5px] text-[var(--muted-foreground)]">{t('course.vocabHint')}<textarea value={vocab} rows={8} onChange={e => setVocab(e.target.value)} className={`${field} font-mono text-[12.5px]`} /></label>
      <div className="flex gap-2">
        <button type="button" disabled={saving} onClick={() => void save()} className={primary}>{t('Save')}</button>
        <button type="button" onClick={onCancel} className={small}>{t('Cancel')}</button>
      </div>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
    </section>
  )
}

/** v1.3: the lesson's grammar next to the learner's other languages, from WALS facts. */
function GrammarCompare({ courseId, lessonId }: { courseId: string; lessonId: string }) {
  const { t, i18n } = useTranslation()
  const [result, setResult] = useState<GrammarComparison | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    compareLessonGrammar(courseId, lessonId, controller.signal).then(setResult).catch(() => undefined)
    return () => controller.abort()
  }, [courseId, lessonId])
  if (!result?.note) return null
  const dot = (code: string) => (isLangCode(code) ? LANGUAGE_ACCENT[code] : 'var(--muted-foreground)')
  return (
    <section className={card}>
      <h3 className="mb-2 text-[14px] font-semibold">{t('grammarCompare.title')}</h3>
      <p className="whitespace-pre-line text-[13.5px] leading-relaxed">{result.note}</p>
      <details className="mt-2 text-[12.5px]">
        <summary className="cursor-pointer text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
          {t('grammarCompare.showFacts')} · {result.source === 'claude' ? t('grammarCompare.byClaude') : t('grammarCompare.fromFacts')}
        </summary>
        <div className="mt-2 space-y-3">
          {result.topics.map(topic => (
            <div key={topic.topic}>
              <p className="font-medium">{topic.label}</p>
              <ul className="mt-1 space-y-0.5">
                {[{ lang: topic.lang, name: topic.name, label: topic.value }, ...topic.others].map((row, i) => (
                  <li key={row.lang} className="flex items-baseline gap-2">
                    <span className="h-2 w-2 shrink-0 translate-y-[-1px] rounded-full" style={{ background: dot(row.lang) }} />
                    <span className={`w-24 shrink-0 ${i === 0 ? 'font-medium' : 'text-[var(--muted-foreground)]'}`}>{languageName(row.lang, i18n.language)}</span>
                    <span>{row.label}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <p className="text-[11.5px] text-[var(--muted-foreground)]">{t('grammarCompare.credit')}</p>
        </div>
      </details>
    </section>
  )
}

/** Lesson ids are "<course id>-<n>". */
const courseOf = (lessonId: string) => lessonId.replace(/-\d+$/, '')

/** The end of a lesson: other ways to work on the same material, and the next lesson. */
function AfterLesson({ lang, lesson, next, onTest, onOpen }: { lang: LangCode; lesson: Lesson; next?: LessonRef; onTest: () => void; onOpen: (id: string) => void }) {
  const { t } = useTranslation()
  const about = encodeURIComponent(lessonTopic(lesson.id))
  const point = lesson.data?.grammar[0]?.point
  return (
    <section className={`${card} flex flex-col gap-3`}>
      <h3 className="text-[14px] font-semibold">{t('lesson.practise')}</h3>
      <div className="flex flex-wrap gap-2">
        <Link href={`/languages/${lang}?tab=talk&topic=${about}`} className={small}>{t('tabs.speaking')}</Link>
        <Link href={`/languages/${lang}?tab=read&topic=${about}`} className={small}>{t('tabs.reading')}</Link>
        {point && <Link href={`/languages/${lang}?tab=plan&drillTopic=${encodeURIComponent(point)}`} className={small}>{t('course.grammar')}</Link>}
        <button type="button" onClick={onTest} className={small}>{t('test.thisLesson')}</button>
      </div>
      {next && (
        <button type="button" onClick={() => onOpen(next.id)} className={`${lesson.progress?.passed ? primary : small} self-start`}>
          {t('lesson.next', { title: next.title })}
        </button>
      )}
    </section>
  )
}

function LessonView({ courseId, lesson, next, lang, onBack, onChanged, onTest, onOpen, testError, testQueued }: { next?: LessonRef; onOpen: (id: string) => void; testQueued: boolean; courseId: string; lesson: Lesson; lang: LangCode; onBack: () => void; onChanged: () => void; onTest: () => void; testError: string | null }) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const [queued, setQueued] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const data = lesson.data
  return (
    <div className="flex flex-col gap-3">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('course.allLessons')}
      </button>
      {!data ? (
        <p className="text-[13.5px] text-[var(--muted-foreground)]">{lesson.status === 'error' ? lesson.error : t('course.preparing')}</p>
      ) : editing ? (
        <LessonEditor courseId={courseId} lesson={lesson} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); onChanged() }} />
      ) : (
        <>
          <header className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-[19px] font-semibold">{data.title}</h2>
              <p className="text-[12px] text-[var(--muted-foreground)]">
                {t('course.pages', { from: lesson.page_start, to: lesson.page_end })} · {lesson.source === 'claude' ? t('tutor.byClaude') : t('tutor.byLocal')}
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap justify-end gap-2">
              <button type="button" onClick={onTest} className={`${small} inline-flex items-center gap-1`}><ClipboardCheck size={12} /> {t('test.thisLesson')}</button>
              <button type="button" onClick={() => setEditing(true)} className={`${small} inline-flex items-center gap-1`}><Pencil size={12} /> {t('Edit')}</button>
            </div>
          </header>
          {testError && <p role="alert" className="rounded-lg bg-[var(--secondary)] px-3 py-2 text-[12.5px] text-[var(--destructive)]">{testError}</p>}
          {testQueued && <p role="status" className="text-[12.5px] text-[var(--muted-foreground)]">{t('test.queued')}</p>}
          {data.summary && <p className="text-[14px] leading-relaxed">{data.summary}</p>}
          {data.objectives.length > 0 && (
            <section className={card}>
              <h3 className="mb-2 text-[14px] font-semibold">{t('course.objectives')}</h3>
              <ul className="space-y-1 text-[13.5px]">{data.objectives.map((o, i) => <li key={i} className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-[var(--dt-good)]" />{o}</li>)}</ul>
            </section>
          )}
          {data.grammar.length > 0 && (
            <section className={card}>
              <h3 className="mb-2 text-[14px] font-semibold">{t('course.grammar')}</h3>
              <div className="space-y-3">
                {data.grammar.map((g, i) => (
                  <div key={i}>
                    <p className="text-[13.5px] font-medium">{g.point}</p>
                    <p className="text-[13px] text-[var(--muted-foreground)]">{g.explanation}</p>
                    {g.example && <p lang={lang} className="mt-0.5 text-[13px] italic">{g.example}</p>}
                  </div>
                ))}
              </div>
            </section>
          )}
          {data.grammar.length > 0 && <GrammarCompare key={lesson.id} courseId={courseId} lessonId={lesson.id} />}
          {data.vocabulary.length > 0 && (
            <section className={card}>
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="text-[14px] font-semibold">{t('course.vocabulary')}</h3>
                <button type="button" className={small} onClick={() => {
                  setError(null)
                  studyLesson(courseId, lesson.id)
                    .then(r => { setQueued(r.queued); onChanged() })
                    .catch(err => setError(err instanceof Error ? err.message : String(err)))
                }}>
                  {queued === null ? t('course.study') : t('course.queued', { n: queued })}
                </button>
              </div>
              {error && <p role="alert" className="mb-2 text-[12.5px] text-[var(--destructive)]">{error}</p>}
              <ul className="grid gap-x-4 gap-y-1 text-[13.5px] sm:grid-cols-2">
                {data.vocabulary.map((v, i) => (
                  <li key={i} className="flex items-baseline gap-2">
                    <span lang={lang} className="font-medium">{v.word}</span>
                    <span className="min-w-0 truncate text-[12.5px] text-[var(--muted-foreground)]">{v.meaning}</span>
                    {v.status && v.status !== 'new' && <span className="ml-auto text-[11px] text-[var(--dt-good)]">{t(`concepts.status.${v.status}`)}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <Exercises courseId={courseId} lesson={lesson} lang={lang} onProgress={onChanged} />
          <AfterLesson lang={lang} lesson={lesson} next={next} onTest={onTest} onOpen={onOpen} />
        </>
      )}
    </div>
  )
}

/** v0.5: turn a PDF textbook into lessons with objectives, grammar, vocabulary and exercises. */
export default function Courses({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  // A plan link (…?tab=course&lesson=<course id>-<n>) opens that lesson directly.
  const params = useSearchParams()
  const linked = params?.get('lesson') || null
  const tests = useLessonTest(lang)
  const [passes, setPasses] = useState(0) // re-reads which lesson is the current one
  const book = useLessons(lang, passes)
  const [courses, setCourses] = useState<CourseSummary[] | null>(null)
  const [open, setOpen] = useState<string | null>(() => (linked ? courseOf(linked) : null))
  const [loaded, setLoaded] = useState<{ course: CourseSummary; lessons: Lesson[] } | null>(null)
  const detail = loaded && loaded.course.id === open ? loaded : null
  const [lessonId, setLessonId] = useState<string | null>(linked)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const accent = LANGUAGE_ACCENT[lang]

  const refresh = useCallback(() => {
    listCourses(lang).then(r => setCourses(r.courses)).catch(e => setError(String(e?.message ?? e)))
    // An answer that arrives after another book was opened is dropped by the check below.
    if (open) getCourse(open).then(setLoaded).catch(e => setError(String(e?.message ?? e)))
  }, [lang, open])

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e))

  useEffect(() => refresh(), [refresh])

  // Lessons fill in in the background: poll while anything is still being prepared.
  const busy = (courses ?? []).some(c => c.status === 'parsing' || c.status === 'extracting')
  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(refresh, 5000)
    return () => window.clearInterval(timer)
  }, [busy, refresh])

  async function upload(file: File) {
    setUploading(true)
    setError(null)
    try {
      await uploadCourse(lang, file)
      refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setUploading(false)
    }
  }

  function closeTest() {
    tests.close()
    refresh()
    setPasses(n => n + 1)
  }

  function openLesson(id: string) {
    setError(null)
    setOpen(courseOf(id))
    setLessonId(id)
  }

  if (tests.test) {
    const current = tests.test
    const last = current.lessons[current.lessons.length - 1]?.id
    return (
      <TestRunner
        key={current.id}
        lang={lang}
        test={current}
        onBack={closeTest}
        onRetake={() => tests.open({ body: { scope: current.scope, lesson_id: last } })}
      />
    )
  }
  if (tests.writing) return <TestWriting lang={lang} />

  const lesson = detail?.lessons.find(l => l.id === lessonId)
  if (open && detail && lesson) {
    return (
      <LessonView
        key={lesson.id}
        next={book?.lessons[book.lessons.findIndex(l => l.id === lesson.id) + 1]}
        onOpen={openLesson}
        testQueued={tests.queued > 0}
        courseId={open}
        lesson={lesson}
        lang={lang}
        onBack={() => setLessonId(null)}
        onChanged={() => { refresh(); setPasses(n => n + 1) }}
        onTest={() => tests.open({ body: { scope: 'lesson', lesson_id: lesson.id } })}
        testError={tests.error}
      />
    )
  }

  if (open && detail) {
    const { course, lessons } = detail
    return (
      <div className="flex flex-col gap-3">
        <button type="button" onClick={() => setOpen(null)} className="inline-flex items-center gap-1 self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
          <ArrowLeft size={14} /> {t('course.allCourses')}
        </button>
        <header className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[19px] font-semibold">{course.title}</h2>
            <p className="text-[12px] text-[var(--muted-foreground)]">{t(`course.status.${course.status}`)}</p>
          </div>
          <button type="button" className={`${small} inline-flex items-center gap-1 text-[#e0525a]`} onClick={() => { void confirmAction(t('course.deleteConfirm')).then(async yes => { if (yes) { await deleteCourse(course.id); setOpen(null) } }).catch(fail) }}>
            <Trash2 size={12} /> {t('Delete')}
          </button>
        </header>
        {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
        <ol className="divide-y divide-[var(--border)] overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)]">
          {lessons.map(l => (
            <li key={l.id} className="flex items-center">
              <button type="button" disabled={l.status !== 'ready'} onClick={() => setLessonId(l.id)} className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left hover:bg-[var(--muted)]/40 disabled:cursor-default disabled:hover:bg-transparent">
                <span className="w-6 shrink-0 text-right text-[12px] tabular-nums text-[var(--muted-foreground)]">{l.position}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-medium">{l.data?.title ?? l.title}</span>
                  {l.data?.summary && <span className="block truncate text-[12px] text-[var(--muted-foreground)]">{l.data.summary}</span>}
                </span>
                {l.status === 'pending' && <span className="animate-pulse text-[11.5px] text-[var(--muted-foreground)]">{t('course.preparing')}</span>}
                {l.progress && <span className={`text-[11.5px] font-medium ${l.progress.passed ? 'text-[var(--dt-good)]' : 'text-[var(--dt-warn)]'}`}>{Math.round(l.progress.score * 100)}%</span>}
              </button>
              {l.status === 'error' && (
                <button type="button" className="shrink-0 px-4 py-3 text-[11.5px] text-[#e0525a] underline" onClick={() => { setError(null); retryLesson(course.id, l.id).then(refresh).catch(fail) }}>
                  {t('Retry')}
                </button>
              )}
            </li>
          ))}
        </ol>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      {book?.current && (
        <button type="button" onClick={() => openLesson(book.current!.id)} className="flex items-center gap-4 rounded-2xl border-2 bg-[var(--card)] p-5 text-left hover:bg-[var(--muted)]/30" style={{ borderColor: accent }}>
          <span className="min-w-0 flex-1">
            <span className="block text-[12.5px] text-[var(--muted-foreground)]">{t('lesson.yours')}</span>
            <span lang={lang} className="block text-[18px] font-semibold">{book.current.title}</span>
          </span>
          <span className={primary}>{t('lesson.open')}</span>
        </button>
      )}
      {!book?.current && <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('course.intro')}</p>}
      <TextbookDrop busy={uploading} onFile={file => void upload(file)} compact={(courses ?? []).length > 0} />
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {(courses ?? []).map(course => {
        const ocr = course.status === 'parsing' ? ocrProgress(course) : null
        const done = ocr ? ocr[0] / Math.max(ocr[1], 1) : course.lessons ? (course.passed ?? 0) / course.lessons : 0
        return (
          <button key={course.id} type="button" onClick={() => { setError(null); setOpen(course.id) }} className={`${card} flex items-center gap-3 text-left hover:bg-[var(--muted)]/30`}>
            <BookOpen size={20} style={{ color: accent }} className="shrink-0" />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[14.5px] font-medium">{course.title}</span>
              <span className="block text-[12px] text-[var(--muted-foreground)]">
                {course.status === 'ready'
                  ? t('course.progress', { passed: course.passed ?? 0, total: course.lessons })
                  : course.status === 'error'
                    ? course.error
                    : course.status === 'parsing'
                      ? ocr
                        ? t('course.status.ocr', { done: ocr[0], total: ocr[1] })
                        : t('course.status.parsing')
                      : t('course.preparingCount', { ready: course.ready ?? 0, total: course.lessons })}
              </span>
            </span>
            <span className="h-1.5 w-24 shrink-0 overflow-hidden rounded-full bg-[var(--muted)]">
              <span className="block h-full rounded-full" style={{ width: `${done * 100}%`, background: accent }} />
            </span>
          </button>
        )
      })}
    </div>
  )
}
