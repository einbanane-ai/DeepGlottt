'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { AlertTriangle, ArrowLeft, CalendarDays, GraduationCap, History, RotateCcw } from 'lucide-react'
import { FeaturePage, PageHeader } from '@/components/layout/FeaturePage'
import Tooltip from '@/shared/ui/Tooltip'
import {
  createStudyPlan,
  deleteStudyPlan,
  getPlanSetup,
  getStudyPlan,
  LANGUAGE_ACCENT,
  languageName,
  setSessionDone,
  type ExamGoal,
  type InputMix,
  type LangCode,
  type PlanLanguageSettings,
  type PlanPriority,
  type PlanSession,
  type PlanSettings,
  type PlanSetup,
  type PlanView,
} from '../api'
import { card, CourseTrack, PlanDays, small, useChangeText, useWarningText } from './PlanParts'

const primary = 'rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'
const field = 'rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-[13.5px] outline-none focus:border-[var(--primary)]'

export const PRIORITIES: PlanPriority[] = ['focus', 'steady', 'maintain', 'paused']
const WEIGHT: Record<PlanPriority, number> = { focus: 3, steady: 2, maintain: 1, paused: 0 }
const MINUTES = [15, 20, 30, 45, 60, 75, 90, 120, 150, 180]

type PaceMode = 'auto' | 'pace' | 'target'
interface LanguageDraft {
  code: LangCode
  priority: PlanPriority
  mode: PaceMode
  pace: number
  courseId: string
  date: string
  examId: string
  examDate: string
  input: InputMix
  focus: string
}
type FormSettings = Omit<PlanSettings, 'tz' | 'start' | 'languages'>

function weekdayNames(locale: string): string[] {
  // 2024-01-01 was a Monday; the API counts weekdays from Monday = 0.
  return Array.from({ length: 7 }, (_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(locale, { weekday: 'short' }))
}

/** Activity shares the priorities give (the server may shift a few sessions for a textbook pace). */
export function shares(languages: { code: LangCode; priority: PlanPriority }[]): Partial<Record<LangCode, number>> {
  const total = languages.reduce((sum, l) => sum + WEIGHT[l.priority], 0)
  return Object.fromEntries(languages.map(l => [l.code, total ? Math.round((100 * WEIGHT[l.priority]) / total) : 0]))
}

/** Daily review minutes the plan will start from (maintained languages learn no new words). */
export function reviewEstimate(language: PlanSetup['languages'][number], priority: PlanPriority): number {
  if (priority === 'paused') return 0
  if (priority !== 'maintain') return language.review_minutes
  const minutes = Math.ceil((language.due_per_day * language.card_seconds) / 60 / 5) * 5
  return Math.min(30, Math.max(5, minutes))
}

export function toSettings(draft: LanguageDraft): PlanLanguageSettings {
  return {
    code: draft.code,
    priority: draft.priority,
    pace: draft.mode === 'pace' ? draft.pace : null,
    target: draft.mode === 'target' && draft.courseId && draft.date ? { course_id: draft.courseId, date: draft.date } : null,
    exam: draft.examId && draft.examDate ? { id: draft.examId, date: draft.examDate } : null,
    input: draft.input,
    focus: draft.focus.trim(),
  }
}

function PlanForm({ setup, initial, onMade, onCancel }: {
  setup: PlanSetup
  initial: PlanSettings | null
  onMade: (view: PlanView) => void
  onCancel?: () => void
}) {
  const { t, i18n } = useTranslation()
  const [settings, setSettings] = useState<FormSettings>(() => ({
    weeks: initial?.weeks ?? 4,
    weekdays: initial?.weekdays ?? [0, 1, 2, 3, 4],
    minutes: initial?.minutes ?? 45,
    time: initial?.time ?? '19:00',
  }))
  const [drafts, setDrafts] = useState<LanguageDraft[]>(() =>
    setup.languages.map((language, index) => {
      const saved = initial?.languages.find(l => l.code === language.code)
      const firstOpen = language.courses.find(c => c.passed < c.total)
      return {
        code: language.code,
        priority: saved?.priority ?? (index === 0 ? 'focus' : 'steady'),
        // A book target the exam worked out isn't the learner's own: it is worked out again.
        mode: saved?.target && !saved.target.from_exam ? 'target' : saved?.pace != null ? 'pace' : 'auto',
        pace: saved?.pace ?? 2,
        courseId: saved?.target?.course_id ?? firstOpen?.id ?? language.courses[0]?.id ?? '',
        date: saved?.target && !saved.target.from_exam ? saved.target.date : '',
        examId: saved?.exam?.id ?? '',
        examDate: saved?.exam?.date ?? '',
        input: saved?.input ?? 'balanced',
        focus: saved?.focus ?? '',
      }
    }),
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const names = useMemo(() => weekdayNames(i18n.language), [i18n.language])
  const set = <K extends keyof FormSettings>(key: K, value: FormSettings[K]) => setSettings(s => ({ ...s, [key]: value }))
  const change = (code: LangCode, patch: Partial<LanguageDraft>) => setDrafts(list => list.map(d => (d.code === code ? { ...d, ...patch } : d)))

  const share = shares(drafts)
  const reviews = setup.languages.reduce((sum, language) => {
    const draft = drafts.find(d => d.code === language.code)
    return sum + (draft ? reviewEstimate(language, draft.priority) : 0)
  }, 0)
  const studying = drafts.filter(d => d.priority !== 'paused')
  const pairs = setup.close_pairs.filter(pair => pair.every(code => studying.some(d => d.code === code)))
  const tomorrow = new Date(Date.now() + 86_400_000).toLocaleDateString('en-CA')

  async function make() {
    setBusy(true)
    setError(null)
    try {
      onMade(await createStudyPlan({ ...settings, languages: drafts.map(toSettings) }))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={`${card} flex flex-col gap-5`}>
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('studyPlan.intro')}</p>

      <div className="flex flex-col gap-1.5">
        <span className="text-[12.5px] font-medium">{t('instructor.days')}</span>
        <div className="flex flex-wrap gap-1.5">
          {names.map((name, day) => {
            const on = settings.weekdays.includes(day)
            return (
              <button
                key={day}
                type="button"
                aria-pressed={on}
                onClick={() => set('weekdays', on ? settings.weekdays.filter(d => d !== day) : [...settings.weekdays, day].sort())}
                className={`min-w-[3rem] rounded-lg px-2.5 py-1.5 text-[12.5px] ${on ? 'bg-[var(--primary)] text-[var(--primary-foreground)]' : 'border border-[var(--border)] hover:bg-[var(--muted)]'}`}
              >
                {name}
              </button>
            )
          })}
        </div>
      </div>
      <div className="flex flex-wrap gap-4">
        <label className="flex flex-col gap-1 text-[12.5px] font-medium">
          {t('studyPlan.minutes')}
          <select value={settings.minutes} onChange={e => set('minutes', Number(e.target.value))} className={field}>
            {MINUTES.map(m => <option key={m} value={m}>{t('instructor.minutesShort', { n: m })}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[12.5px] font-medium">
          {t('instructor.time')}
          <input type="time" value={settings.time} onChange={e => set('time', e.target.value || '19:00')} className={field} />
        </label>
        <label className="flex flex-col gap-1 text-[12.5px] font-medium">
          {t('instructor.weeks')}
          <select value={settings.weeks} onChange={e => set('weeks', Number(e.target.value))} className={field}>
            {[1, 2, 3, 4, 6, 8].map(w => <option key={w} value={w}>{w}</option>)}
          </select>
        </label>
      </div>

      <div className="flex flex-col gap-2">
        <h2 className="text-[13.5px] font-semibold">{t('studyPlan.languages')}</h2>
        <ul className="flex flex-col divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
          {drafts.map(draft => {
            const language = setup.languages.find(l => l.code === draft.code)!
            const accent = LANGUAGE_ACCENT[draft.code]
            const active = draft.priority === 'focus' || draft.priority === 'steady'
            return (
              <li key={draft.code} className="flex flex-col gap-2.5 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[13.5px] font-medium">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: accent }} aria-hidden />
                    {languageName(draft.code, i18n.language)}
                    <span className="text-[12px] font-normal text-[var(--muted-foreground)]">{language.level}</span>
                  </span>
                  <div role="radiogroup" aria-label={t('studyPlan.priority')} className="flex flex-wrap gap-1">
                    {PRIORITIES.map(priority => (
                      <Tooltip key={priority} label={t(`studyPlan.priorityHint.${priority}`)}>
                        <button
                          type="button"
                          role="radio"
                          aria-checked={draft.priority === priority}
                          onClick={() => change(draft.code, { priority })}
                          className={`rounded-lg px-2.5 py-1 text-[12px] ${draft.priority === priority ? 'bg-[var(--foreground)] text-[var(--background)]' : 'border border-[var(--border)] hover:bg-[var(--muted)]'}`}
                        >
                          {t(`studyPlan.priority.${priority}`)}
                        </button>
                      </Tooltip>
                    ))}
                  </div>
                </div>
                <p className="text-[12px] text-[var(--muted-foreground)]">
                  {t(`studyPlan.priorityHint.${draft.priority}`)}
                  {draft.priority !== 'paused' && <> · {t('studyPlan.reviewEstimate', { n: reviewEstimate(language, draft.priority) })} · {t('studyPlan.sharePct', { n: share[draft.code] ?? 0 })}</>}
                </p>
                {active && (
                  <label className="flex flex-col gap-1 text-[12px] font-medium">
                    {t('instructor.focus')}
                    <input value={draft.focus} maxLength={300} onChange={e => change(draft.code, { focus: e.target.value })} placeholder={t('instructor.focusPlaceholder')} className={field} />
                  </label>
                )}
                {active && (
                  <label className="flex flex-col gap-1 text-[12px] font-medium">
                    {t('inputMix.label')}
                    <select value={draft.input} onChange={e => change(draft.code, { input: e.target.value as InputMix })} className={`${field} max-w-[18rem]`}>
                      <option value="balanced">{t('inputMix.balanced')}</option>
                      <option value="input">{t('inputMix.input')}</option>
                    </select>
                    <span className="font-normal text-[var(--muted-foreground)]">{t(draft.input === 'input' ? 'inputMix.inputHint' : 'inputMix.balancedHint')}</span>
                  </label>
                )}
                {active && (language.exams?.length ?? 0) > 0 && (
                  <div className="flex flex-wrap items-end gap-3">
                    <label className="flex flex-col gap-1 text-[12px] font-medium">
                      {t('exam.goal')}
                      <select value={draft.examId} onChange={e => change(draft.code, { examId: e.target.value })} className={`${field} max-w-[18rem]`}>
                        <option value="">{t('exam.none')}</option>
                        {language.exams!.map(exam => <option key={exam.id} value={exam.id}>{exam.name}</option>)}
                      </select>
                    </label>
                    {draft.examId && (
                      <label className="flex flex-col gap-1 text-[12px] font-medium">
                        {t('exam.date')}
                        <input type="date" min={tomorrow} value={draft.examDate} onChange={e => change(draft.code, { examDate: e.target.value })} className={field} />
                      </label>
                    )}
                    {draft.examId && draft.examDate && <p className="basis-full text-[12px] text-[var(--muted-foreground)]">{t('exam.hint')}</p>}
                  </div>
                )}
                {active && language.courses.length > 0 && (
                  <div className="flex flex-wrap items-end gap-3">
                    <label className="flex flex-col gap-1 text-[12px] font-medium">
                      {t('studyPlan.pace')}
                      <select value={draft.mode} onChange={e => change(draft.code, { mode: e.target.value as PaceMode })} className={field}>
                        <option value="auto">{t('studyPlan.paceAuto')}</option>
                        <option value="pace">{t('studyPlan.paceFixed')}</option>
                        <option value="target">{t('studyPlan.paceTarget')}</option>
                      </select>
                    </label>
                    {draft.mode === 'pace' && (
                      <label className="flex flex-col gap-1 text-[12px] font-medium">
                        {t('studyPlan.lessonsPerWeek')}
                        <select value={draft.pace} onChange={e => change(draft.code, { pace: Number(e.target.value) })} className={field}>
                          {[0.5, 1, 2, 3, 4, 5, 7].map(n => <option key={n} value={n}>{n}</option>)}
                        </select>
                      </label>
                    )}
                    {draft.mode === 'target' && (
                      <>
                        <label className="flex flex-col gap-1 text-[12px] font-medium">
                          {t('studyPlan.targetBook')}
                          <select value={draft.courseId} onChange={e => change(draft.code, { courseId: e.target.value })} className={`${field} max-w-[16rem]`}>
                            {language.courses.map(c => <option key={c.id} value={c.id}>{c.title} ({t('studyPlan.lessonsDone', { done: c.passed, total: c.total })})</option>)}
                          </select>
                        </label>
                        <label className="flex flex-col gap-1 text-[12px] font-medium">
                          {t('studyPlan.targetDate')}
                          <input type="date" min={tomorrow} value={draft.date} onChange={e => change(draft.code, { date: e.target.value })} className={field} />
                        </label>
                      </>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
        <p className={`text-[12px] ${reviews > settings.minutes * setup.limits.review_share ? 'text-[#b7791f]' : 'text-[var(--muted-foreground)]'}`}>
          {reviews > settings.minutes * setup.limits.review_share
            ? t('studyPlan.reviewsTight', { n: reviews, minutes: settings.minutes })
            : t('studyPlan.reviewsFit', { n: reviews, minutes: settings.minutes })}
        </p>
        {pairs.map(([a, b]) => (
          <p key={`${a}-${b}`} className="text-[12px] text-[var(--muted-foreground)]">
            {t('studyPlan.closePair', { a: languageName(a, i18n.language), b: languageName(b, i18n.language) })}
          </p>
        ))}
      </div>

      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      <div className="flex items-center gap-3">
        <button type="button" disabled={busy || settings.weekdays.length === 0 || studying.length === 0} onClick={() => void make()} className={primary}>
          {busy ? t('studyPlan.planning') : t('instructor.create')}
        </button>
        {onCancel && !busy && <button type="button" onClick={onCancel} className={small}>{t('Cancel')}</button>}
      </div>
      {busy && <div className="h-1 overflow-hidden rounded-full bg-[var(--muted)]"><div className="h-full w-1/3 animate-pulse rounded-full bg-[var(--primary)]" /></div>}
    </section>
  )
}

/** "Goethe-Zertifikat B1 · 20 Jun 2027 · in 185 days · mock sections from 23 May". */
function ExamLine({ exam }: { exam: ExamGoal }) {
  const { t, i18n } = useTranslation()
  const [now] = useState(() => Date.now())
  const day = new Date(`${exam.date}T12:00:00`)
  const days = Math.ceil((day.getTime() - now) / 86_400_000)
  const mocksFrom = new Date(day.getTime() - 28 * 86_400_000)
  const format = (d: Date) => d.toLocaleDateString(i18n.language, { day: 'numeric', month: 'short', year: 'numeric' })
  return (
    <span className="flex basis-full items-center gap-1.5 text-[12px] text-[var(--muted-foreground)]">
      <GraduationCap size={13} className="shrink-0 text-[var(--primary)]" />
      <span className="font-medium text-[var(--foreground)]">{exam.name}</span> · {format(day)} ·{' '}
      {days > 0 ? t('exam.inDays', { n: days }) : t('exam.today')}
      {days > 28 && <> · {t('exam.mocksFrom', { date: format(mocksFrom) })}</>}
    </span>
  )
}

function PlanSummary({ view, onEdit, onRemove }: { view: PlanView; onEdit: () => void; onRemove: () => void }) {
  const { t, i18n } = useTranslation()
  const warningText = useWarningText()
  const changeText = useChangeText()
  const plan = view.plan!
  return (
    <>
      <section className={`${card} flex flex-col gap-3`}>
        <ul className="flex flex-col gap-2">
          {plan.languages.map(language => {
            const facts = []
            if (language.share != null && language.priority !== 'paused') facts.push(t('studyPlan.sharePct', { n: language.share }))
            if (language.review_minutes) facts.push(t('studyPlan.reviewMinutes', { n: language.review_minutes }))
            if (language.new_limit != null && language.priority !== 'paused') {
              facts.push(language.daily_new != null && language.new_limit < language.daily_new
                ? t('studyPlan.newLimitLower', { n: language.new_limit, setting: language.daily_new })
                : t('studyPlan.newLimit', { n: language.new_limit }))
            }
            if (language.lessons) facts.push(t('studyPlan.lessonsPlanned', { n: language.lessons }))
            if (language.mocks) facts.push(t('exam.mocksPlanned', { n: language.mocks }))
            if (language.fast_track) facts.push(t('fastTrack.inPlan'))
            if (language.input === 'input') facts.push(t('inputMix.inPlan'))
            if (language.input_sessions) facts.push(t('inputMix.sessions', { n: language.input_sessions }))
            return (
              <li key={language.code} className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[13px]">
                <Link href={`/languages/${language.code}?tab=plan`} className="inline-flex items-center gap-1.5 font-medium hover:underline">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: LANGUAGE_ACCENT[language.code] }} aria-hidden />
                  {languageName(language.code, i18n.language)}
                </Link>
                <span className="rounded-md bg-[var(--muted)] px-1.5 py-0.5 text-[11.5px]">{t(`studyPlan.priority.${language.priority}`)}</span>
                <span className="text-[12px] text-[var(--muted-foreground)]">{facts.join(' · ')}</span>
                {language.exam && <ExamLine exam={language.exam} />}
              </li>
            )
          })}
        </ul>
        <div className="flex items-center gap-3">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--muted)]">
            <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${plan.total ? (plan.done / plan.total) * 100 : 0}%` }} />
          </div>
          <span className="text-[12px] tabular-nums text-[var(--muted-foreground)]">{t('instructor.progress', { done: plan.done, total: plan.total })}</span>
        </div>
        {plan.source === 'rules' && <p className="text-[12px] text-[var(--muted-foreground)]">{t('instructor.byRules')}</p>}
        {plan.source === 'merged' && <p className="text-[12.5px]">{t('studyPlan.merged')}</p>}
        <div className="flex flex-wrap gap-2">
          <Link href="/calendar" className={`${small} inline-flex items-center gap-1.5`}><CalendarDays size={14} /> {t('instructor.openCalendar')}</Link>
          <button type="button" onClick={onEdit} className={`${small} inline-flex items-center gap-1.5`}><RotateCcw size={13} /> {t('studyPlan.edit')}</button>
          <button type="button" onClick={onRemove} className={small}>{t('instructor.remove')}</button>
        </div>
      </section>

      {plan.warnings.length > 0 && (
        <section role="status" className="flex flex-col gap-1.5 rounded-2xl border border-[#b7791f]/40 bg-[#b7791f]/10 px-4 py-3">
          {plan.warnings.map((warning, i) => (
            <p key={i} className="flex items-start gap-2 text-[12.5px]"><AlertTriangle size={14} className="mt-0.5 shrink-0 text-[#b7791f]" /> {warningText(warning)}</p>
          ))}
        </section>
      )}

      {plan.changes.length > 0 && (
        <section className={`${card} flex flex-col gap-2`}>
          <h2 className="flex items-center gap-2 text-[13.5px] font-semibold"><History size={15} /> {t('studyPlan.changesTitle')}</h2>
          <ul className="flex flex-col gap-1">
            {plan.changes.slice(0, 8).map((change, i) => (
              <li key={i} className="flex gap-3 text-[12.5px]">
                <span className="w-16 shrink-0 tabular-nums text-[var(--muted-foreground)]">
                  {new Date(`${change.at}T12:00:00`).toLocaleDateString(i18n.language, { month: 'short', day: 'numeric' })}
                </span>
                <span>{changeText(change)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {view.courses && Object.values(view.courses).some(list => list && list.length > 0) && (
        <section className={`${card} flex flex-col gap-3`}>
          <h2 className="text-[13.5px] font-semibold">{t('studyPlan.coursesTitle')}</h2>
          {(Object.entries(view.courses) as [LangCode, NonNullable<PlanView['courses']>[LangCode]][]).map(([code, list]) =>
            list && list.length > 0 ? (
              <div key={code} className="flex flex-col gap-2">
                <p className="text-[12px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">{languageName(code, i18n.language)}</p>
                <CourseTrack courses={list} accent={LANGUAGE_ACCENT[code]} />
              </div>
            ) : null,
          )}
        </section>
      )}
    </>
  )
}

/** /languages/plan: the one study plan for every language. */
export default function StudyPlan() {
  const { t } = useTranslation()
  const [view, setView] = useState<PlanView | null>(null)
  const [setup, setSetup] = useState<PlanSetup | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)

  const load = useCallback(() => {
    getStudyPlan().then(setView).catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [])
  useEffect(load, [load])
  useEffect(() => {
    getPlanSetup().then(setSetup).catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  async function toggle(session: PlanSession, done: boolean) {
    setView(v => v && { ...v, sessions: v.sessions.map(s => (s.id === session.id ? { ...s, done } : s)) })
    try {
      await setSessionDone(session.id, done)
    } finally {
      load()
    }
  }

  async function remove() {
    await deleteStudyPlan()
    load()
  }

  let body
  if (error) body = <p role="alert" className="text-[13px] text-[var(--destructive)]">{error}</p>
  else if (!view || !setup) body = <div className="h-48 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />
  else if (setup.languages.length === 0) body = <p className="text-[13px] text-[var(--muted-foreground)]">{t('studyPlan.noLanguages')}</p>
  else if (!view.plan || editing) {
    body = (
      <PlanForm
        setup={setup}
        initial={view.plan?.settings ?? null}
        onMade={made => { setView(made); setEditing(false) }}
        onCancel={view.plan ? () => setEditing(false) : undefined}
      />
    )
  } else {
    body = (
      <>
        <PlanSummary view={view} onEdit={() => setEditing(true)} onRemove={() => void remove()} />
        <PlanDays sessions={view.sessions} showLang onToggle={(session, done) => void toggle(session, done)} />
      </>
    )
  }

  return (
    <FeaturePage>
      <Link href="/languages" className="mb-3 inline-flex items-center gap-1 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('All languages')}
      </Link>
      <PageHeader title={t('studyPlan.title')} description={t('studyPlan.description')} />
      <div className="flex max-w-3xl flex-col gap-4">{body}</div>
    </FeaturePage>
  )
}
