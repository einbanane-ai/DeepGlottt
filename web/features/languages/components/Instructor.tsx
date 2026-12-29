'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, CalendarDays, GraduationCap, Settings2 } from 'lucide-react'
import ExerciseSet from './ExerciseSet'
import { card, CourseTrack, PlanDays, small } from './PlanParts'
import {
  checkDrill,
  getPlan,
  LANGUAGE_ACCENT,
  languageName,
  listDrills,
  newDrill,
  setSessionDone,
  type Drill,
  type LangCode,
  type PlanSession,
  type PlanView,
} from '../api'

const primary = 'rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'

function DrillView({ lang, drill, onBack }: { lang: LangCode; drill: Drill; onBack: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-3">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('instructor.backToPlan')}
      </button>
      <ExerciseSet
        lang={lang}
        title={drill.topic}
        exercises={drill.exercises}
        onCheck={answers => checkDrill(lang, drill.id, answers)}
      />
    </div>
  )
}

function Drills({ lang, onOpen }: { lang: LangCode; onOpen: (drill: Drill) => void }) {
  const { t } = useTranslation()
  const [drills, setDrills] = useState<Drill[]>([])
  const [topic, setTopic] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listDrills(lang).then(data => setDrills(data.drills)).catch(() => undefined)
  }, [lang])

  async function create() {
    setBusy(true)
    setError(null)
    try {
      onOpen(await newDrill(lang, topic.trim() ? { topic: topic.trim() } : {}))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section id="drills" className={`${card} flex flex-col gap-3`}>
      <div>
        <h2 className="text-[14px] font-semibold">{t('instructor.drills')}</h2>
        <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('instructor.drillsHint')}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <input value={topic} maxLength={200} onChange={e => setTopic(e.target.value)} placeholder={t('instructor.drillTopic')} className="min-w-0 flex-1 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-[13.5px] outline-none focus:border-[var(--primary)]" />
        <button type="button" disabled={busy} onClick={() => void create()} className={small}>{busy ? t('instructor.writingDrill') : t('instructor.newDrill')}</button>
      </div>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {drills.length > 0 && (
        <ul className="flex flex-col divide-y divide-[var(--border)]">
          {drills.map(drill => (
            <li key={drill.id} className="flex items-center justify-between gap-3 py-2 text-[13px]">
              <button type="button" onClick={() => onOpen(drill)} className="min-w-0 truncate text-left hover:underline">{drill.topic}</button>
              <span className={`shrink-0 text-[12px] ${drill.passed ? 'text-[var(--dt-good)]' : 'text-[var(--muted-foreground)]'}`}>
                {drill.passed ? t('instructor.drillPassed') : drill.best != null ? `${Math.round(drill.best * 100)}%` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** The language's part of the shared study plan, its textbooks, and grammar drills. */
export default function Instructor({ lang }: { lang: LangCode }) {
  const { t, i18n } = useTranslation()
  const router = useRouter()
  const params = useSearchParams()
  const [view, setView] = useState<PlanView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [drill, setDrill] = useState<Drill | null>(null)
  const [drillError, setDrillError] = useState<string | null>(null)
  const accent = LANGUAGE_ACCENT[lang]
  const name = languageName(lang, i18n.language)
  const drillSession = params.get('drill')
  const drillTopic = params.get('drillTopic')
  const drillMixup = params.get('drillMixup')

  const load = useCallback(() => {
    getPlan(lang).then(setView).catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [lang])

  useEffect(load, [load])

  // A plan link (…?tab=plan&drill=<session>) opens that session's drill, writing it the first time.
  useEffect(() => {
    if (!drillSession && !drillTopic && !drillMixup) return
    let live = true
    newDrill(lang, drillSession ? { session_id: drillSession } : drillMixup ? { mixup: drillMixup } : { topic: drillTopic ?? undefined })
      .then(found => { if (live) setDrill(found) })
      .catch(err => { if (live) setDrillError(err instanceof Error ? err.message : String(err)) })
    return () => { live = false }
  }, [lang, drillSession, drillTopic, drillMixup])

  function closeDrill() {
    setDrill(null)
    setDrillError(null)
    if (drillSession || drillTopic || drillMixup) router.replace(`/languages/${lang}?tab=plan`)
    load()
  }

  async function toggle(session: PlanSession, done: boolean) {
    setView(v => v && { ...v, sessions: v.sessions.map(s => (s.id === session.id ? { ...s, done } : s)) })
    try {
      await setSessionDone(session.id, done)
    } catch {
      /* load() below shows what the server has */
    }
    load()
  }

  if (drill) return <DrillView lang={lang} drill={drill} onBack={closeDrill} />
  if ((drillSession || drillTopic || drillMixup) && !drillError) return <p className="animate-pulse text-[13px] text-[var(--muted-foreground)]">{t('instructor.writingDrill')}</p>
  if (error) return <p role="alert" className="text-[13px] text-[var(--destructive)]">{error}</p>
  if (!view) return <div className="h-48 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />

  const plan = view.plan
  const courses = view.courses?.[lang] ?? []
  if (!plan) {
    return (
      <div className="flex flex-col gap-4">
        {drillError && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{drillError}</p>}
        <section className={`${card} flex flex-col items-start gap-3`}>
          <p className="flex items-start gap-2 text-[13.5px] text-[var(--muted-foreground)]"><GraduationCap size={18} className="mt-0.5 shrink-0" /> {t('studyPlan.languageNoPlan')}</p>
          <Link href="/languages/plan" className={primary}>{t('studyPlan.make')}</Link>
        </section>
        <Drills lang={lang} onOpen={setDrill} />
      </div>
    )
  }

  const mine = plan.languages.find(l => l.code === lang)
  const focus = plan.settings.languages.find(l => l.code === lang)?.focus
  const goals = new Map((mine?.weeks ?? []).map(w => [w.week, w.goal]))
  const done = view.sessions.filter(s => s.done).length
  const facts = []
  if (mine) {
    facts.push(t(`studyPlan.priority.${mine.priority}`))
    if (mine.share != null && mine.priority !== 'paused') facts.push(t('studyPlan.sharePct', { n: mine.share }))
    if (mine.review_minutes) facts.push(t('studyPlan.reviewMinutes', { n: mine.review_minutes }))
    if (mine.new_limit != null && mine.priority !== 'paused') {
      facts.push(mine.daily_new != null && mine.new_limit < mine.daily_new
        ? t('studyPlan.newLimitLower', { n: mine.new_limit, setting: mine.daily_new })
        : t('studyPlan.newLimit', { n: mine.new_limit }))
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <section className={`${card} flex flex-col gap-3`} style={{ borderTop: `3px solid ${accent}` }}>
        <p className="text-[12.5px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">{t('studyPlan.languagePart', { name })}</p>
        {mine?.overview && <p className="text-[14px] leading-relaxed">{mine.overview}</p>}
        {focus && <p className="text-[13px]">{t('studyPlan.yourFocus', { text: focus })}</p>}
        {!mine && <p className="text-[13px] text-[var(--muted-foreground)]">{t('studyPlan.notInPlan', { name })}</p>}
        {facts.length > 0 && <p className="text-[12.5px] text-[var(--muted-foreground)]">{facts.join(' · ')}</p>}
        {view.sessions.length > 0 && (
          <div className="flex items-center gap-3">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--muted)]">
              <div className="h-full rounded-full" style={{ width: `${(done / view.sessions.length) * 100}%`, background: accent }} />
            </div>
            <span className="text-[12px] tabular-nums text-[var(--muted-foreground)]">{t('instructor.progress', { done, total: view.sessions.length })}</span>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Link href="/languages/plan" className={`${small} inline-flex items-center gap-1.5`}><Settings2 size={13} /> {t('studyPlan.open')}</Link>
          <Link href="/calendar" className={`${small} inline-flex items-center gap-1.5`}><CalendarDays size={14} /> {t('instructor.openCalendar')}</Link>
        </div>
      </section>

      {drillError && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{drillError}</p>}

      {courses.length > 0 && (
        <section className={`${card} flex flex-col gap-3`}>
          <h2 className="text-[13.5px] font-semibold">{t('studyPlan.coursesTitle')}</h2>
          <CourseTrack courses={courses} accent={accent} />
        </section>
      )}

      {view.sessions.length > 0 && <PlanDays sessions={view.sessions} goals={goals} accent={accent} onToggle={(session, d) => void toggle(session, d)} />}

      <Drills lang={lang} onOpen={setDrill} />
    </div>
  )
}
