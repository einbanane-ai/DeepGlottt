'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { getMistakes, type LangCode, type MistakeLog as Log } from '../api'
import Mixups from './Mixups'

/** What goes wrong in your sentences: by type, by the language it came from, and recent fixes. */
export default function MistakeLog({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [log, setLog] = useState<Log | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getMistakes(lang).then(setLog).catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [lang])

  if (error) return <p role="alert" className="text-[13px] text-[var(--destructive)]">{error}</p>
  if (!log) return <div className="h-40 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />
  const { counts, items } = log
  if (counts.practice_total === 0) {
    return (
      <div className="flex flex-col gap-4">
        <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13.5px] text-[var(--muted-foreground)]">{t('mistakes.empty')}</p>
        <Mixups lang={lang} />
      </div>
    )
  }
  const accuracy = Math.round((counts.practice_correct / counts.practice_total) * 100)
  const types = Object.entries(counts.by_type)
  const max = Math.max(1, ...types.map(([, n]) => n))
  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13.5px] text-[var(--foreground)]">
        {t('mistakes.summary', { total: counts.practice_total, accuracy })}
      </p>
      {types.length > 0 && (
        <section className="rounded-xl border border-[var(--border)] p-4">
          <h2 className="mb-2 text-[13px] font-semibold">{t('mistakes.byType')}</h2>
          <ul className="space-y-1.5">
            {types.map(([type, n]) => (
              <li key={type} className="flex items-center gap-3 text-[12.5px]">
                <span className="w-32 shrink-0 text-[var(--muted-foreground)]">{t(`mistake.${type}`)}</span>
                <span className="h-2 rounded-full bg-[#d4882c]" style={{ width: `${(n / max) * 60}%` }} />
                <span className="tabular-nums text-[var(--muted-foreground)]">{n}</span>
                <Link href={`/languages/${lang}?tab=plan&drillTopic=${encodeURIComponent(type.replace(/_/g, ' '))}`} className="ml-auto rounded-md border border-[var(--border)] px-2 py-0.5 text-[11.5px] font-medium hover:bg-[var(--muted)]">
                  {t('mistakes.drill')}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <Mixups lang={lang} />
      <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
        {items.map(item => (
          <li key={item.id} className="px-4 py-2.5 text-[13px]">
            <p>
              <span className="mr-1.5 rounded bg-[var(--muted)] px-1.5 py-px text-[10.5px] uppercase tracking-wide text-[var(--muted-foreground)]">{t(`mistake.${item.type}`)}</span>
              <span lang={lang} className="text-[#e0525a] line-through">{item.wrong}</span> → <span lang={lang} className="text-[var(--dt-good)]">{item.right}</span>
              {item.word && <span className="ml-2 text-[12px] text-[var(--muted-foreground)]">({item.word})</span>}
            </p>
            <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">
              {item.why}
              {item.interference && <span className="ml-1 text-[var(--dt-warn)]">· {t('tutor.interference', { lang: item.interference })}</span>}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
