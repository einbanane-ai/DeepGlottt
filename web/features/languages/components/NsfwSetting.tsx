'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { setShowNsfw } from '../api'

/** Swear words and explicit words are common enough to be in the decks; off until asked for. */
export default function NsfwSetting({ show, onChanged }: { show: boolean; onChanged?: () => void }) {
  const { t } = useTranslation()
  const [on, setOn] = useState(show)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function change(next: boolean) {
    setOn(next)
    setBusy(true)
    setError(null)
    try {
      setOn((await setShowNsfw(next)).show_nsfw)
      onChanged?.()
    } catch (err) {
      setOn(!next)
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <label className="flex cursor-pointer items-center justify-between gap-4">
        <span>
          <span className="block text-[14px] font-semibold">{t('nsfw.title')}</span>
          <span className="mt-1 block text-[12.5px] text-[var(--muted-foreground)]">{t('nsfw.hint')}</span>
        </span>
        <input
          type="checkbox"
          checked={on}
          disabled={busy}
          onChange={event => void change(event.target.checked)}
          className="h-4 w-4 shrink-0"
        />
      </label>
      {error && <p role="alert" className="mt-3 text-[12.5px] text-[var(--destructive)]">{error}</p>}
    </section>
  )
}
