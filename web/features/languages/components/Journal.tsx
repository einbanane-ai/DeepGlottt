'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, NotebookPen } from 'lucide-react'
import { correctJournal, getJournal, writeJournal, type JournalEntry, type LangCode } from '../api'
import { TutorOffNote } from './AiTutor'
import KeyboardButton from './KeyboardButton'

function Entry({ lang, entry, onUpdate }: { lang: LangCode; entry: JournalEntry; onUpdate: (entry: JournalEntry) => void }) {
  const { t, i18n } = useTranslation()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const feedback = entry.feedback

  async function retry() {
    setBusy(true)
    setError(null)
    try {
      const fresh = await correctJournal(lang, entry.id)
      if (fresh.pending) setError(t('journal.stillAway'))
      onUpdate(fresh)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <p className="text-[12px] text-[var(--muted-foreground)]">
        {new Date(entry.created_at).toLocaleDateString(i18n.language, { weekday: 'long', month: 'long', day: 'numeric' })}
      </p>
      <p lang={lang} className="mt-2 whitespace-pre-wrap text-[14.5px] leading-relaxed">{entry.text}</p>
      {feedback ? (
        <div className="mt-4 flex flex-col gap-3 rounded-xl bg-[var(--secondary)] px-4 py-3">
          {feedback.issues.length === 0 ? (
            <p className="text-[13px] font-medium text-[var(--dt-good)]">{t('journal.allCorrect')}</p>
          ) : (
            <>
              <div>
                <p className="text-[11.5px] font-medium text-[var(--muted-foreground)]">{t('journal.corrected')}</p>
                <p lang={lang} className="mt-1 whitespace-pre-wrap text-[14.5px] leading-relaxed">{feedback.corrected}</p>
              </div>
              <ul className="flex flex-col gap-1.5 text-[13px]">
                {feedback.issues.map((issue, i) => (
                  <li key={i}>
                    <span lang={lang} className="text-[var(--destructive)] line-through">{issue.wrong}</span>
                    {' → '}
                    <span lang={lang} className="font-medium">{issue.right}</span>
                    <span className="ml-2 text-[12.5px] text-[var(--muted-foreground)]">{issue.why}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {feedback.note && <p className="text-[12.5px] text-[var(--muted-foreground)]">{feedback.note}</p>}
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[12.5px]">
          <span className="text-[var(--muted-foreground)]">{t('journal.pending')}</span>
          <button type="button" disabled={busy} onClick={() => void retry()} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)] disabled:opacity-60">
            {busy && <Loader2 size={13} className="animate-spin" />}
            {t('journal.correctNow')}
          </button>
          {error && <span role="alert" className="text-[var(--destructive)]">{error}</span>}
        </div>
      )}
    </li>
  )
}

/** A few sentences a day in the language, corrected by the tutor. */
export default function Journal({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [entries, setEntries] = useState<JournalEntry[] | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getJournal(lang)
      .then(data => setEntries(data.entries))
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [lang])

  async function submit() {
    setBusy(true)
    setError(null)
    try {
      const entry = await writeJournal(lang, text)
      setEntries(list => [entry, ...(list ?? [])])
      setText('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const replace = (entry: JournalEntry) => setEntries(list => (list ?? []).map(e => (e.id === entry.id ? entry : e)))

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('journal.intro')}</p>
      <TutorOffNote />
      <form
        onSubmit={event => {
          event.preventDefault()
          if (text.trim() && !busy) void submit()
        }}
        className="flex flex-col gap-2"
      >
        <textarea
          value={text}
          onChange={event => setText(event.target.value)}
          lang={lang}
          rows={5}
          maxLength={1500}
          placeholder={t('journal.placeholder')}
          className="resize-y rounded-xl border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-[15px] leading-relaxed outline-none focus:border-[var(--primary)]"
        />
        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={!text.trim() || busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-50"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : <NotebookPen size={14} />}
            {busy ? t('journal.correcting') : t('journal.submit')}
          </button>
          <KeyboardButton />
          <span className="text-[11.5px] tabular-nums text-[var(--muted-foreground)]">{text.length} / 1500</span>
        </div>
        {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      </form>
      {entries === null ? (
        !error && <Loader2 size={16} className="animate-spin text-[var(--muted-foreground)]" />
      ) : entries.length === 0 ? (
        <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('journal.empty')}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {entries.map(entry => (
            <Entry key={entry.id} lang={lang} entry={entry} onUpdate={replace} />
          ))}
        </ul>
      )}
    </div>
  )
}
