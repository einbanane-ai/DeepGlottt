'use client'

import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { CalendarDays, GraduationCap, Settings2 } from 'lucide-react'
import { SessionRow } from './PlanParts'
import { getTodayPlan, setSessionDone, type PlanSession } from '../api'

/** Today's sessions from the study plan, in the order they run, or an invitation to make one. */
export default function TodayPlan() {
  const { t } = useTranslation()
  const [sessions, setSessions] = useState<PlanSession[] | null>(null)

  const load = useCallback(() => {
    getTodayPlan().then(data => setSessions(data.sessions)).catch(() => setSessions([]))
  }, [])
  useEffect(load, [load])

  if (sessions === null) return null

  if (sessions.length === 0) {
    return (
      <section data-tour="tour-today" className="flex flex-wrap items-center gap-3 rounded-2xl border border-dashed border-[var(--border)] px-4 py-3">
        <GraduationCap size={18} className="text-[var(--muted-foreground)]" />
        <p className="min-w-0 flex-1 text-[13px] text-[var(--muted-foreground)]">{t('instructor.noPlan')}</p>
        <Link href="/languages/plan" className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-[12px] font-medium hover:bg-[var(--muted)]">
          {t('studyPlan.make')}
        </Link>
      </section>
    )
  }

  const done = sessions.filter(s => s.done).length
  return (
    <section data-tour="tour-today" className="rounded-2xl border border-[var(--border)] bg-[var(--card)] px-4 py-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-[14px] font-semibold">
          <GraduationCap size={16} /> {t('instructor.todayTitle')}
        </h2>
        <span className="flex items-center gap-3 text-[12px] text-[var(--muted-foreground)]">
          <span className="tabular-nums">{done === sessions.length ? t('instructor.allDone') : t('instructor.progress', { done, total: sessions.length })}</span>
          <Link href="/languages/plan" className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"><Settings2 size={13} /> {t('studyPlan.open')}</Link>
          <Link href="/calendar" className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"><CalendarDays size={13} /> {t('instructor.openCalendar')}</Link>
        </span>
      </div>
      <ul className="divide-y divide-[var(--border)]">
        {sessions.map(session => (
          <SessionRow
            key={session.id}
            session={session}
            showLang
            onToggle={d => { void setSessionDone(session.id, d).finally(load) }}
          />
        ))}
      </ul>
    </section>
  )
}
