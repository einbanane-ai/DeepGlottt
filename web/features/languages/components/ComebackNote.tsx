'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Sunrise } from 'lucide-react'
import { type Comeback, type LangCode, setComebackNewWords } from '../api'

/** Back after a break: how big the pile is, and new words paused while it's cleared. */
export function showComeback(comeback: Comeback | undefined): comeback is Comeback {
  return Boolean(comeback && comeback.due > 0 && (comeback.away_days !== null || comeback.catching_up))
}

export default function ComebackNote({
  lang,
  comeback,
  accent,
  onChange,
}: {
  lang: LangCode
  comeback: Comeback
  accent: string
  onChange: () => void
}) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)
  const toggle = (keep: boolean) => {
    setBusy(true)
    setComebackNewWords(lang, keep)
      .then(onChange)
      .catch(() => {})
      .finally(() => setBusy(false))
  }
  return (
    <div role="status" className="flex gap-3 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-3 text-[12.5px]">
      <Sunrise size={16} className="mt-0.5 shrink-0" style={{ color: accent }} />
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-[var(--foreground)]">
          {comeback.away_days !== null && <span className="mr-1 font-medium">{t('comeback.welcome', { days: comeback.away_days })}</span>}
          {t('comeback.waiting', { count: comeback.due, minutes: Math.max(1, comeback.minutes) })}
        </p>
        {comeback.catching_up && (
          <p className="text-[var(--muted-foreground)]">
            {comeback.keep_new_words ? t('comeback.kept') : t('comeback.paused', { limit: comeback.backlog_limit })}{' '}
            <button
              type="button"
              disabled={busy}
              onClick={() => toggle(!comeback.keep_new_words)}
              className="font-medium text-[var(--foreground)] underline-offset-2 hover:underline disabled:opacity-50"
            >
              {comeback.keep_new_words ? t('comeback.pause') : t('comeback.keep')}
            </button>
          </p>
        )}
      </div>
    </div>
  )
}
