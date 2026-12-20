'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Download, Loader2, Upload } from 'lucide-react'
import { backupHref, restoreBackup } from '../api'

/** A one-click backup of every word, review and plan, and a restore from one. */
export default function YourData({ onRestored }: { onRestored?: () => void }) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function restore() {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const done = await restoreBackup(file)
      setResult(t('data.restored', { words: done.words, reviews: done.reviews, kept: done.kept }))
      setFile(null)
      onRestored?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <h2 className="text-[14px] font-semibold">{t('data.title')}</h2>
      <p className="mt-1 text-[12.5px] text-[var(--muted-foreground)]">{t('data.intro')}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <a href={backupHref()} download className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
          <Download size={14} /> {t('data.download')}
        </a>
        {!file && (
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
            <Upload size={14} /> {t('data.restore')}
            <input
              type="file"
              accept=".db,.sqlite,.sqlite3"
              className="sr-only"
              onChange={event => {
                setFile(event.target.files?.[0] ?? null)
                setResult(null)
                event.target.value = ''
              }}
            />
          </label>
        )}
      </div>
      {file && (
        <div className="mt-3 rounded-xl bg-[var(--secondary)] p-3 text-[12.5px]">
          <p>{t('data.confirm', { file: file.name })}</p>
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={busy} onClick={() => void restore()} className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--destructive)] px-3 py-1.5 text-[12.5px] font-medium text-white disabled:opacity-60">
              {busy && <Loader2 size={13} className="animate-spin" />}
              {t('data.replace')}
            </button>
            <button type="button" onClick={() => setFile(null)} className="rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)]">
              {t('material.cancel')}
            </button>
          </div>
        </div>
      )}
      {result && <p role="status" className="mt-3 text-[12.5px]">{result}</p>}
      {error && <p role="alert" className="mt-3 text-[12.5px] text-[var(--destructive)]">{error}</p>}
    </section>
  )
}
