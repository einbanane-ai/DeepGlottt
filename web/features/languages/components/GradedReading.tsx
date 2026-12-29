'use client'

import { Fragment, useCallback, useEffect, useRef, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, BookOpenText, Check, Library, Plus } from 'lucide-react'
import ExerciseSet from './ExerciseSet'
import { MicButton, ReadAloudResult, SpeakButton } from './Speak'
import {
  checkReading,
  getReading,
  LANGUAGE_ACCENT,
  listReadings,
  newReading,
  queueReadingWords,
  TOPICS,
  type GlossaryEntry,
  type LangCode,
  type Reading,
  type ReadingSummary,
  type SpeechResult,
} from '../api'
import { lessonTopic } from '../lib/tabs'
import { useLessons } from '../lib/useCurrentLesson'
import { TutorOffNote } from './AiTutor'

const card = 'rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4'
const small = 'rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'
const SPACELESS = new Set<LangCode>(['ja'])

type Piece = { text: string; entry?: GlossaryEntry }

/** Split a paragraph into plain text and glossary words (longest match first, never overlapping). */
export function splitParagraph(paragraph: string, glossary: GlossaryEntry[], lang: LangCode): Piece[] {
  const usable = glossary
    // A lone kana (a particle like で) would also light up inside other words.
    .filter(g => !(SPACELESS.has(lang) && g.form.length < 2 && /^[぀-ヿ]$/.test(g.form)))
    .sort((a, b) => b.form.length - a.form.length)
  if (!usable.length) return [{ text: paragraph }]
  const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const alternatives = usable.map(g => escape(g.form)).join('|')
  // Spaced languages match whole words only; Japanese matches anywhere.
  const pattern = SPACELESS.has(lang)
    ? new RegExp(`(${alternatives})`, 'gu')
    : new RegExp(`(?<![\\p{L}\\p{M}])(${alternatives})(?![\\p{L}\\p{M}])`, 'gu')
  const byForm = new Map(usable.map(g => [g.form, g]))
  const pieces: Piece[] = []
  let last = 0
  for (const match of paragraph.matchAll(pattern)) {
    const start = match.index ?? 0
    if (start > last) pieces.push({ text: paragraph.slice(last, start) })
    pieces.push({ text: match[0], entry: byForm.get(match[0]) })
    last = start + match[0].length
  }
  if (last < paragraph.length) pieces.push({ text: paragraph.slice(last) })
  return pieces
}

function WordPanel({ lang, entry, onQueued }: { lang: LangCode; entry: GlossaryEntry; onQueued: (id: string) => void }) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)
  const status = entry.status
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5" role="status">
      <span lang={lang} className="text-[16px] font-semibold">{entry.lemma}</span>
      <SpeakButton text={entry.lemma} lang={lang} size={15} className="-ml-2" />
      {entry.reading && <span lang={lang} className="text-[13px] text-[var(--muted-foreground)]">{entry.reading}</span>}
      <span className="text-[14px]">{entry.meaning}</span>
      <span className="ml-auto text-[12px]">
        {status && status !== 'skipped' ? (
          <span className="inline-flex items-center gap-1 text-[var(--dt-good)]"><Check size={13} /> {t(`read.status.${status}`)}</span>
        ) : entry.lexeme_id ? (
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              setBusy(true)
              try {
                await queueReadingWords(lang, [entry.lexeme_id!])
                onQueued(entry.lexeme_id!)
              } catch {
                /* the button stays, so it can be pressed again */
              } finally {
                setBusy(false)
              }
            }}
            className={`${small} inline-flex items-center gap-1`}
          >
            <Plus size={13} /> {t('read.addWord')}
          </button>
        ) : (
          <span className="text-[var(--muted-foreground)]">{t('read.notInDeck')}</span>
        )}
      </span>
    </div>
  )
}

/** "97% known words": how much of the text the learner knows (input should flow). */
export function CoverageNote({ coverage }: { coverage: number | null | undefined }) {
  const { t } = useTranslation()
  if (coverage == null) return null
  const pct = Math.round(coverage * 100)
  return (
    <span className={pct >= 95 ? 'text-[var(--dt-good)]' : 'text-[#b7791f]'}>
      {t('read.coverage', { n: pct })}
    </span>
  )
}

function Reader({ lang, reading, onBack, onNext }: { lang: LangCode; reading: Reading; onBack: () => void; onNext: () => Promise<void> }) {
  const { t } = useTranslation()
  const [next, setNext] = useState<'idle' | 'writing' | 'error'>('idle')
  const [glossary, setGlossary] = useState(reading.glossary)
  const [picked, setPicked] = useState<GlossaryEntry | null>(null)
  const [translation, setTranslation] = useState(false)
  const [romaji, setRomaji] = useState(false)
  const [spoken, setSpoken] = useState<Record<number, SpeechResult>>({})
  const accent = LANGUAGE_ACCENT[lang]
  const paragraphs = reading.text.split(/\n\s*\n/)
  const translated = reading.translation.split(/\n\s*\n/)
  const romanized = reading.romaji ? reading.romaji.split(/\n\s*\n/) : []
  const pieces = useMemo(() => paragraphs.map(p => splitParagraph(p, glossary, lang)), [paragraphs, glossary, lang])

  function queued(id: string) {
    setGlossary(g => g.map(e => (e.lexeme_id === id ? { ...e, status: 'queued' } : e)))
    setPicked(p => (p && p.lexeme_id === id ? { ...p, status: 'queued' } : p))
  }

  return (
    <div className="flex flex-col gap-4">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('read.back')}
      </button>
      <article className={`${card} px-6 py-5`} style={{ borderTop: `3px solid ${accent}` }}>
        <h2 lang={lang} className="text-[20px] font-semibold leading-snug">{reading.title}</h2>
        <p className="text-[12.5px] text-[var(--muted-foreground)]">
          {reading.part ? <>{t('read.part', { n: reading.part })} · </> : null}
          {reading.title_en && <>{reading.title_en} · </>}
          {reading.level} · <CoverageNote coverage={reading.coverage_now ?? reading.coverage} />
        </p>
        <div className="mt-4 flex flex-col gap-4">
          {pieces.map((paragraph, i) => (
            <div key={i}>
              <p lang={lang} className="text-[17px] leading-[1.85] text-[var(--foreground)]">
                {paragraph.map((piece, j) =>
                  piece.entry ? (
                    <button
                      key={j}
                      type="button"
                      onClick={() => setPicked(piece.entry!)}
                      className={`rounded-sm underline decoration-dotted underline-offset-4 hover:bg-[var(--muted)] ${picked?.form === piece.entry.form ? 'bg-[var(--muted)]' : ''} ${piece.entry.status === 'learning' || piece.entry.status === 'known' ? 'decoration-[#22a06b]/60' : 'decoration-[#d4882c]'}`}
                    >
                      {piece.text}
                    </button>
                  ) : (
                    <Fragment key={j}>{piece.text}</Fragment>
                  ),
                )}
              </p>
              <div className="mt-1 flex items-center gap-1">
                <SpeakButton text={paragraphs[i]} lang={lang} size={15} />
                <MicButton lang={lang} expected={paragraphs[i]} size={15} label={t('speak.readAloud')} onResult={result => setSpoken(s => ({ ...s, [i]: result }))} />
              </div>
              {spoken[i] && <ReadAloudResult lang={lang} result={spoken[i]} />}
              {romaji && romanized[i] && <p className="mt-1 text-[13px] italic text-[var(--muted-foreground)]">{romanized[i]}</p>}
              {translation && translated[i] && <p className="mt-1 text-[13.5px] text-[var(--muted-foreground)]">{translated[i]}</p>}
            </div>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-3">
          <span className="mr-auto text-[12px] text-[var(--muted-foreground)]">{t('read.tapHint')} {t('speak.readHint')}</span>
          {reading.romaji && (
            <button type="button" onClick={() => setRomaji(r => !r)} className={small}>{romaji ? t('read.hideRomaji') : t('read.showRomaji')}</button>
          )}
          <button type="button" onClick={() => setTranslation(v => !v)} className={small}>{translation ? t('read.hideTranslation') : t('read.showTranslation')}</button>
        </div>
      </article>
      {picked && <WordPanel lang={lang} entry={picked} onQueued={queued} />}
      {reading.questions.length > 0 && (
        <ExerciseSet lang={lang} title={t('read.questions')} exercises={reading.questions} onCheck={answers => checkReading(lang, reading.id, answers)} />
      )}
      {reading.series && (
        <div className="flex items-center gap-3">
          <button
            type="button"
            disabled={next === 'writing'}
            onClick={() => {
              setNext('writing')
              onNext().catch(() => setNext('error'))
            }}
            className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50"
          >
            {next === 'writing' ? t('read.writing') : t('read.nextPart')}
          </button>
          {next === 'error' && <span role="alert" className="text-[12.5px] text-[var(--destructive)]">{t('read.nextFailed')}</span>}
        </div>
      )}
    </div>
  )
}

/** Graded reading: short texts at your level from words you know, with tap-to-learn words. */
export default function GradedReading({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const router = useRouter()
  const params = useSearchParams()
  const session = params.get('reading')
  const [readings, setReadings] = useState<ReadingSummary[] | null>(null)
  const [open, setOpen] = useState<Reading | null>(null)
  const [writing, setWriting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const current = useLessons(lang)?.current

  const load = useCallback(() => {
    listReadings(lang).then(data => setReadings(data.readings)).catch(err => setError(String(err?.message ?? err)))
  }, [lang])
  useEffect(load, [load])

  // The end of a lesson (…?tab=read&topic=lesson:<id>) has a text written about it, once.
  const asked = params.get('topic')
  const askedFor = useRef<string | null>(null)
  useEffect(() => {
    if (!asked || askedFor.current === asked) return
    askedFor.current = asked
    router.replace(`/languages/${lang}?tab=read`)
    void write(asked)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on arrival from the link
  }, [asked])

  // A plan link (…?tab=read&reading=<session>) opens that session's text, writing it the first time.
  useEffect(() => {
    if (!session) return
    let live = true
    newReading(lang, { session_id: session })
      .then(found => { if (live) setOpen(found) })
      .catch(err => { if (live) setError(err instanceof Error ? err.message : String(err)) })
    return () => { live = false }
  }, [lang, session])

  async function write(topic: string) {
    setWriting(true)
    setError(null)
    try {
      setOpen(await newReading(lang, { topic }))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setWriting(false)
    }
  }

  function back() {
    setOpen(null)
    if (session) router.replace(`/languages/${lang}?tab=read`)
    load()
  }

  async function nextPart(reading: Reading) {
    setOpen(await newReading(lang, { continue_from: reading.id }))
  }

  if (open) return <Reader key={open.id} lang={lang} reading={open} onBack={back} onNext={() => nextPart(open)} />
  if (session && !error) return <p className="animate-pulse text-[13px] text-[var(--muted-foreground)]">{t('read.writing')}</p>

  return (
    <div className="flex flex-col gap-4">
      <TutorOffNote />
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('read.intro')}</p>
      <div className="flex flex-col gap-2">
        <span className="text-[12.5px] font-medium">{t('read.pickTopic')}</span>
        <div className="flex flex-wrap gap-2">
          {current && (
            <button type="button" disabled={writing} onClick={() => void write(lessonTopic(current.id))} className="rounded-full border border-[var(--primary)] px-3.5 py-1.5 text-[13px] font-medium text-[var(--primary)] hover:bg-[var(--muted)] disabled:opacity-50">
              {t('lesson.about', { title: current.title })}
            </button>
          )}
          {TOPICS.map(topic => (
            <button key={topic} type="button" disabled={writing} onClick={() => void write(topic)} className="rounded-full border border-[var(--border)] px-3.5 py-1.5 text-[13px] hover:bg-[var(--muted)] disabled:opacity-50">
              {t(`talk.topic.${topic}`)}
            </button>
          ))}
        </div>
        <div className="flex flex-col gap-1 pt-1">
          <button type="button" disabled={writing} onClick={() => void write('series')} className="inline-flex items-center gap-1.5 self-start rounded-full border border-[var(--primary)] px-3.5 py-1.5 text-[13px] font-medium text-[var(--primary)] hover:bg-[var(--muted)] disabled:opacity-50">
            <Library size={14} /> {readings?.some(r => r.series) ? t('read.continueSeries') : t('read.startSeries')}
          </button>
          <span className="text-[12px] text-[var(--muted-foreground)]">{t('read.seriesHint')}</span>
        </div>
        {writing && <p className="animate-pulse text-[12.5px] text-[var(--muted-foreground)]">{t('read.writing')}</p>}
        {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      </div>
      {readings && readings.length > 0 && (
        <section className={card}>
          <h2 className="mb-1 text-[13px] font-semibold">{t('read.recent')}</h2>
          <ul className="divide-y divide-[var(--border)]">
            {readings.map(r => (
              <li key={r.id}>
                <button type="button" onClick={() => getReading(lang, r.id).then(setOpen).catch(err => setError(err instanceof Error ? err.message : String(err)))} className="flex w-full items-center gap-3 py-2.5 text-left hover:bg-[var(--muted)]/30">
                  <BookOpenText size={15} className="shrink-0 text-[var(--muted-foreground)]" />
                  <span className="min-w-0 flex-1">
                    <span lang={lang} className="block truncate text-[13.5px] font-medium">{r.title}</span>
                    <span className="block truncate text-[12px] text-[var(--muted-foreground)]">
                      {r.part ? <>{t('read.part', { n: r.part })} · </> : null}{r.title_en} · {r.level}
                      {r.coverage != null && <> · <CoverageNote coverage={r.coverage} /></>}
                    </span>
                  </span>
                  {r.passed && <span className="text-[12px] text-[var(--dt-good)]">{t('read.passed')}</span>}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
