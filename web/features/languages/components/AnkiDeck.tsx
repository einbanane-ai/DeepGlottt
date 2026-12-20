'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { Download, Loader2, Upload } from 'lucide-react'
import { ankiExportHref, importAnki, previewAnki, type AnkiPreview, type LangCode } from '../api'

/** Bring an Anki deck in (progress kept), or take your words out to Anki. */
export default function AnkiDeck({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [preview, setPreview] = useState<AnkiPreview | null>(null)
  const [done, setDone] = useState<{ known: number; learning: number; queued: number; kept: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function choose(file: File) {
    setBusy(true)
    setError(null)
    setDone(null)
    try {
      setPreview(await previewAnki(lang, file))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function confirm() {
    if (!preview) return
    setBusy(true)
    setError(null)
    try {
      setDone(await importAnki(lang, preview.token))
      setPreview(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {!preview && (
        <div className="flex flex-wrap items-center gap-2">
          <label className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)] ${busy ? 'pointer-events-none opacity-60' : ''}`}>
            {busy ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
            {t('anki.choose')}
            <input
              type="file"
              accept=".apkg,.colpkg"
              className="sr-only"
              onChange={event => {
                const file = event.target.files?.[0]
                event.target.value = ''
                if (file) void choose(file)
              }}
            />
          </label>
          <a href={ankiExportHref(lang)} download className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
            <Download size={14} /> {t('anki.export')}
          </a>
        </div>
      )}
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {done && (
        <div className="rounded-xl bg-[var(--secondary)] p-4 text-[13px]">
          <p className="font-medium">{t('anki.done', { known: done.known, learning: done.learning, queued: done.queued })}</p>
          {done.kept > 0 && <p className="mt-1 text-[12.5px] text-[var(--muted-foreground)]">{t('anki.kept', { n: done.kept })}</p>}
          <Link href={`/languages/${lang}`} className="mt-3 inline-block rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
            {t('material.reviewNow')}
          </Link>
        </div>
      )}
      {preview && (
        <div className="flex flex-col gap-3 rounded-xl border border-[var(--border)] p-4 text-[13px]">
          <p className="font-medium">{preview.decks.join(', ') || t('anki.deck')}</p>
          <p className="text-[12.5px] text-[var(--muted-foreground)]">
            {t('anki.summary', { notes: preview.notes, matched: preview.matched, fields: preview.fields.join(', ') })}
          </p>
          <ul className="grid grid-cols-3 gap-2 text-center">
            {(['known', 'learning', 'new'] as const).map(kind => (
              <li key={kind} className="rounded-lg bg-[var(--secondary)] px-2 py-2">
                <span className="block text-[18px] font-semibold tabular-nums">{preview.counts[kind]}</span>
                <span className="text-[11.5px] text-[var(--muted-foreground)]">{t(`anki.as.${kind}`)}</span>
              </li>
            ))}
          </ul>
          {preview.sample.length > 0 && (
            <ul className="flex flex-col gap-0.5 text-[12.5px]">
              {preview.sample.map(item => (
                <li key={item.word} className="truncate">
                  <span lang={lang} className="font-medium">{item.word}</span>
                  <span className="ml-2 text-[var(--muted-foreground)]">{item.meaning}</span>
                </li>
              ))}
            </ul>
          )}
          {preview.unmatched > 0 && (
            <p className="text-[12px] text-[var(--muted-foreground)]">
              {t('anki.unmatched', { n: preview.unmatched })} <span lang={lang}>{preview.unmatched_sample.slice(0, 6).join(' · ')}</span>
            </p>
          )}
          {preview.past_deck > 0 && <p className="text-[12px] text-[var(--muted-foreground)]">{t('anki.pastDeck', { n: preview.past_deck })}</p>}
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={() => void confirm()} className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-60">
              {busy && <Loader2 size={14} className="animate-spin" />}
              {t('anki.import', { n: preview.matched })}
            </button>
            <button type="button" onClick={() => setPreview(null)} className="rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
              {t('material.cancel')}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
