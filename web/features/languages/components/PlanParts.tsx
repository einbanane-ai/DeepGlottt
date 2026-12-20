'use client'

import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { BookOpen, BookOpenText, Check, ClipboardCheck, Dumbbell, GraduationCap, Headphones, Layers, MessageCircle, Table2 } from 'lucide-react'
import {
  LANGUAGE_ACCENT,
  languageName,
  type PlanChange,
  type PlanCourse,
  type PlanSession,
  type PlanWarning,
  type SessionKind,
  accentText,
} from '../api'

export const small = 'rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'
export const card = 'rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4'

export const KIND_ICON: Record<SessionKind, typeof Layers> = {
  review: Layers,
  lesson: BookOpen,
  talk: MessageCircle,
  drill: Dumbbell,
  forms: Table2,
  reading: BookOpenText,
  listening: Headphones,
  test: ClipboardCheck,
  mock: GraduationCap,
}

/** Today in the browser's zone, as the API writes days (YYYY-MM-DD). */
export const localToday = () => new Date().toLocaleDateString('en-CA')

export function SessionRow({ session, onToggle, showLang }: { session: PlanSession; onToggle?: (done: boolean) => void; showLang?: boolean }) {
  const { t, i18n } = useTranslation()
  const Icon = KIND_ICON[session.kind]
  return (
    <li className={`flex items-start gap-3 py-2.5 ${session.done ? 'opacity-60' : ''}`}>
      <button
        type="button"
        aria-label={session.done ? t('instructor.markUndone') : t('instructor.markDone')}
        disabled={!onToggle}
        onClick={() => onToggle?.(!session.done)}
        className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${session.done ? 'border-[#22a06b] bg-[#22a06b] text-white' : 'border-[var(--border)] hover:border-[var(--foreground)]'}`}
      >
        {session.done && <Check size={12} strokeWidth={3} />}
      </button>
      {session.start && <span className="mt-0.5 w-11 shrink-0 text-[12px] tabular-nums text-[var(--muted-foreground)]">{session.start}</span>}
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 text-[13.5px] font-medium">
          <Icon size={14} className="shrink-0 text-[var(--muted-foreground)]" />
          {showLang && (
            <span className="inline-flex items-center gap-1.5 text-[var(--muted-foreground)]">
              <span className="h-2 w-2 rounded-full" style={{ background: LANGUAGE_ACCENT[session.lang] }} aria-hidden />
              {languageName(session.lang, i18n.language)} ·
            </span>
          )}
          <span className={session.done ? 'line-through' : ''}>{session.kind === 'review' ? t('instructor.kind.review') : session.title}</span>
          <span className="text-[11.5px] font-normal text-[var(--muted-foreground)]">{t(`instructor.kind.${session.kind}`)} · {t('instructor.minutesShort', { n: session.minutes })}</span>
        </p>
        {session.detail && session.kind !== 'review' && <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">{session.detail}</p>}
      </div>
      {!session.done && (
        <Link href={session.link} className={`${small} shrink-0`}>{t('instructor.start')}</Link>
      )}
    </li>
  )
}

/** Sessions grouped by week and day; past days that are all done are left out. */
export function PlanDays({ sessions, goals, accent, showLang, onToggle }: {
  sessions: PlanSession[]
  goals?: Map<number, string>
  accent?: string
  showLang?: boolean
  onToggle: (session: PlanSession, done: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const today = localToday()
  const days = new Map<string, PlanSession[]>()
  for (const session of sessions) {
    if (session.day < today && session.done) continue
    days.set(session.day, [...(days.get(session.day) ?? []), session])
  }
  let lastWeek = 0
  return (
    <section className={card}>
      {[...days.entries()].map(([day, list]) => {
        const week = list[0].week
        const heading = week !== lastWeek
        lastWeek = week
        const label = day === today
          ? t('instructor.today')
          : new Date(`${day}T12:00:00`).toLocaleDateString(i18n.language, { weekday: 'long', month: 'short', day: 'numeric' })
        return (
          <div key={day}>
            {heading && (
              <h2 className="mt-2 border-b border-[var(--border)] pb-1.5 text-[12.5px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)] first:mt-0">
                {t('instructor.week', { n: week })}{goals?.get(week) ? ` · ${goals.get(week)}` : ''}
              </h2>
            )}
            <p className={`mt-3 text-[12.5px] font-semibold ${day === today ? '' : 'text-[var(--muted-foreground)]'}`} style={day === today && accent ? { color: accentText(accent) } : undefined}>{label}</p>
            <ul className="divide-y divide-[var(--border)]">
              {list.map(session => <SessionRow key={session.id} session={session} showLang={showLang} onToggle={done => onToggle(session, done)} />)}
            </ul>
          </div>
        )
      })}
    </section>
  )
}

/** A language's textbooks with lessons done and the plan's projected finish. */
export function CourseTrack({ courses, accent }: { courses: PlanCourse[]; accent: string }) {
  const { t, i18n } = useTranslation()
  return (
    <ul className="flex flex-col gap-2.5">
      {courses.map(course => {
        const finish = course.finish === 'done'
          ? t('studyPlan.finished')
          : course.finish
            ? t('studyPlan.finishAround', { date: new Date(`${course.finish}T12:00:00`).toLocaleDateString(i18n.language, { month: 'short', day: 'numeric', year: 'numeric' }) })
            : t('studyPlan.notScheduled')
        return (
          <li key={course.id} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-3 text-[13px]">
              <span className="min-w-0 truncate font-medium">{course.title}</span>
              <span className="shrink-0 text-[12px] text-[var(--muted-foreground)]">{finish}</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--muted)]">
                <div className="h-full rounded-full" style={{ width: `${course.total ? (course.passed / course.total) * 100 : 0}%`, background: accent }} />
              </div>
              <span className="text-[11.5px] tabular-nums text-[var(--muted-foreground)]">{t('studyPlan.lessonsDone', { done: course.passed, total: course.total })}</span>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

export function useWarningText() {
  const { t, i18n } = useTranslation()
  return (warning: PlanWarning) =>
    warning.type === 'reviews_fill_day'
      ? t('studyPlan.warning.reviewsFillDay', { n: warning.minutes })
      : t('studyPlan.warning.paceShort', { name: languageName(warning.lang, i18n.language), n: warning.sessions })
}

export function useChangeText() {
  const { t, i18n } = useTranslation()
  return (change: PlanChange) => {
    switch (change.type) {
      case 'merged':
        return t('studyPlan.change.merged')
      case 'on_track':
        return t('studyPlan.change.onTrack')
      case 'moved':
        return t('studyPlan.change.moved', { name: languageName(change.lang, i18n.language), n: change.count })
      case 'missed':
        return t('studyPlan.change.missed', { name: languageName(change.lang, i18n.language), n: change.count })
      case 'new_words':
        return t('studyPlan.change.newWords', {
          name: languageName(change.lang, i18n.language),
          pct: Math.round(change.retention * 100),
          from: change.from,
          to: change.to,
        })
    }
  }
}
