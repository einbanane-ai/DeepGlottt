'use client'

import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { BookMarked, Captions, ClipboardPaste, Layers, Loader2, Upload } from 'lucide-react'
import {
  addMaterialWords,
  analyzeText,
  importKindle,
  importSubtitles,
  LANGUAGE_ACCENT,
  type LangCode,
  type MaterialWord,
} from '../api'
import AnkiDeck from './AnkiDeck'

type Source = 'text' | 'kindle' | 'subtitles'

interface Found {
  source: Source
  /** Where the words came from, kept with their sentences ("Le Petit Prince", a file name). */
  label: string
  words: MaterialWord[]
  /** Picked to begin with. */
  picked: Set<string>
  summary: string
  readingId?: string
}

/** Pick which of the found words to learn; they join your new words with their sentence. */
function WordPicker({ lang, found, onDone }: { lang: LangCode; found: Found; onDone: () => void }) {
  const { t } = useTranslation()
  const [picked, setPicked] = useState<Set<string>>(found.picked)
  const [busy, setBusy] = useState(false)
  const [added, setAdded] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const accent = LANGUAGE_ACCENT[lang]

  function toggle(word: string) {
    setPicked(current => {
      const next = new Set(current)
      if (next.has(word)) next.delete(word)
      else next.add(word)
      return next
    })
  }

  async function add() {
    setBusy(true)
    setError(null)
    try {
      const chosen = found.words.filter(w => picked.has(w.word))
      const result = await addMaterialWords(
        lang,
        chosen.map(w => ({ word: w.word, sentence: w.sentence })),
        found.label,
      )
      setAdded(result.added)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (added !== null) {
    return (
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
        <p className="text-[14px] font-medium">{t('material.added', { count: added })}</p>
        <p className="mt-1 text-[12.5px] text-[var(--muted-foreground)]">{t('material.addedHint')}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link href={`/languages/${lang}`} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
            {t('material.reviewNow')}
          </Link>
          {found.readingId && (
            <Link href={`/languages/${lang}?tab=read&reading=${found.readingId}`} className="rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
              {t('material.openReading')}
            </Link>
          )}
          <button type="button" onClick={onDone} className="rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
            {t('material.more')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[13px] text-[var(--muted-foreground)]">{found.summary}</p>
        <div className="flex gap-3 text-[12px]">
          <button type="button" onClick={() => setPicked(new Set(found.words.map(w => w.word)))} className="text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
            {t('material.all')}
          </button>
          <button type="button" onClick={() => setPicked(new Set())} className="text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
            {t('material.none')}
          </button>
        </div>
      </div>
      {found.words.length === 0 ? (
        <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13px] text-[var(--muted-foreground)]">{t('material.nothingNew')}</p>
      ) : (
        <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
          {found.words.map(word => (
            <li key={word.word}>
              <label className="flex cursor-pointer items-start gap-3 px-4 py-2.5 text-[13px] hover:bg-[var(--muted)]/30">
                <input type="checkbox" checked={picked.has(word.word)} onChange={() => toggle(word.word)} className="mt-1" style={{ accentColor: accent }} />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline gap-x-2">
                    <span lang={lang} className="text-[15px] font-medium">{word.word}</span>
                    {word.reading && word.reading !== word.word && <span lang={lang} className="text-[12px] text-[var(--muted-foreground)]">{word.reading}</span>}
                    {word.seen_as.length > 0 && <span lang={lang} className="text-[12px] text-[var(--muted-foreground)]">({word.seen_as.join(', ')})</span>}
                    <span className="text-[12.5px]">{word.meaning}</span>
                  </span>
                  {word.sentence && <span lang={lang} className="mt-0.5 block truncate text-[12px] text-[var(--muted-foreground)]">{word.sentence}</span>}
                </span>
                <span className="shrink-0 text-[11px] text-[var(--muted-foreground)]">
                  {word.count > 1 ? `×${word.count}` : ''}
                  {!word.in_deck && <span className="ml-1.5 rounded bg-[var(--muted)] px-1 py-0.5">{t('material.rare')}</span>}
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy || picked.size === 0}
          onClick={() => void add()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-50"
        >
          {busy && <Loader2 size={14} className="animate-spin" />}
          {t('material.add', { count: picked.size })}
        </button>
        <button type="button" onClick={onDone} className="rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
          {t('material.cancel')}
        </button>
      </div>
    </div>
  )
}

function FileButton({ label, accept, busy, onFile }: { label: string; accept: string; busy: boolean; onFile: (file: File) => void }) {
  return (
    <label className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)] ${busy ? 'pointer-events-none opacity-60' : ''}`}>
      {busy ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
      {label}
      <input
        type="file"
        accept={accept}
        className="sr-only"
        onChange={event => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) onFile(file)
        }}
      />
    </label>
  )
}

/** Learn from your own material: a pasted text, words looked up on an e-reader, subtitles. */
export default function OwnMaterial({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [found, setFound] = useState<Found | null>(null)
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [keep, setKeep] = useState(true)
  const [busy, setBusy] = useState<Source | null>(null)
  const [error, setError] = useState<string | null>(null)
  const percent = (share: number | null) => (share === null ? '—' : `${Math.round(share * 100)}%`)

  async function run(source: Source, work: () => Promise<Found>) {
    setBusy(source)
    setError(null)
    try {
      setFound(await work())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  const sections = useMemo(
    () => [
      { key: 'text' as const, icon: ClipboardPaste, title: t('material.pasteTitle'), intro: t('material.pasteIntro') },
      { key: 'kindle' as const, icon: BookMarked, title: t('material.kindleTitle'), intro: t('material.kindleIntro') },
      { key: 'subtitles' as const, icon: Captions, title: t('material.subtitlesTitle'), intro: t('material.subtitlesIntro') },
      { key: 'anki' as const, icon: Layers, title: t('anki.title'), intro: t('anki.intro') },
    ],
    [t],
  )

  if (found) return <WordPicker lang={lang} found={found} onDone={() => setFound(null)} />

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('material.intro')}</p>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {sections.map(section => (
        <section key={section.key} className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
          <h2 className="flex items-center gap-2 text-[14px] font-semibold">
            <section.icon size={15} className="text-[var(--muted-foreground)]" /> {section.title}
          </h2>
          <p className="mt-1 text-[12.5px] text-[var(--muted-foreground)]">{section.intro}</p>
          <div className="mt-3">
            {section.key === 'text' && (
              <form
                onSubmit={event => {
                  event.preventDefault()
                  void run('text', async () => {
                    const result = await analyzeText(lang, text, title, keep)
                    return {
                      source: 'text',
                      label: title.trim() || t('material.pastedText'),
                      words: result.words,
                      picked: new Set(result.words.filter(w => w.at_level).map(w => w.word)),
                      summary: t('material.textSummary', { unknown: result.unknown, known: percent(result.known_share) }),
                      readingId: result.reading_id,
                    }
                  })
                }}
                className="flex flex-col gap-2"
              >
                <input
                  value={title}
                  onChange={event => setTitle(event.target.value)}
                  maxLength={120}
                  placeholder={t('material.titlePlaceholder')}
                  className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]"
                />
                <textarea
                  value={text}
                  onChange={event => setText(event.target.value)}
                  lang={lang}
                  rows={6}
                  maxLength={60000}
                  placeholder={t('material.textPlaceholder')}
                  className="resize-y rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[14px] outline-none focus:border-[var(--primary)]"
                />
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="submit"
                    disabled={!text.trim() || busy !== null}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-50"
                  >
                    {busy === 'text' && <Loader2 size={14} className="animate-spin" />}
                    {t('material.findWords')}
                  </button>
                  <label className="flex items-center gap-1.5 text-[12.5px] text-[var(--muted-foreground)]">
                    <input type="checkbox" checked={keep} onChange={event => setKeep(event.target.checked)} />
                    {t('material.keepAsReading')}
                  </label>
                </div>
              </form>
            )}
            {section.key === 'kindle' && (
              <FileButton
                label={t('material.chooseFile')}
                accept=".sqlite3,.sqlite,.db"
                busy={busy === 'kindle'}
                onFile={file =>
                  void run('kindle', async () => {
                    const result = await importKindle(lang, file)
                    return {
                      source: 'kindle',
                      label: t('material.kindleSource'),
                      words: result.words,
                      picked: new Set(result.words.map(w => w.word)),
                      summary: t('material.kindleSummary', { looked: result.looked_up, fresh: result.words.length }),
                    }
                  })
                }
              />
            )}
            {section.key === 'anki' && <AnkiDeck lang={lang} />}
            {section.key === 'subtitles' && (
              <FileButton
                label={t('material.chooseFile')}
                accept=".srt,.vtt"
                busy={busy === 'subtitles'}
                onFile={file =>
                  void run('subtitles', async () => {
                    const result = await importSubtitles(lang, file)
                    const preteach = new Set(result.preteach.map(w => w.word))
                    // The pre-teach words first, then the rest of the unknown words.
                    const words = [...result.preteach, ...result.words.filter(w => !preteach.has(w.word))]
                    return {
                      source: 'subtitles',
                      label: result.file.replace(/\.(srt|vtt)$/i, ''),
                      words,
                      picked: preteach,
                      summary: t('material.subtitlesSummary', { lines: result.lines, preteach: result.preteach.length, known: percent(result.known_share) }),
                    }
                  })
                }
              />
            )}
          </div>
        </section>
      ))}
    </div>
  )
}
