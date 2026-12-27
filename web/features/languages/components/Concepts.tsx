'use client'

import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { ArrowLeft, Repeat } from 'lucide-react'
import { FeaturePage, PageHeader, pageGridClass } from '@/components/layout/FeaturePage'
import { getConceptReview, getConcepts, LANGUAGE_ACCENT, languageName, studyConcept, type ConceptRow, type LangCode } from '../api'
import ConceptReview from './ConceptReview'
import { articleFor } from './WordFace'

const STATUS_STYLE: Record<string, string> = {
  known: 'text-[var(--dt-good)]',
  mature: 'text-[#3b82f6]',
  learning: 'text-[var(--dt-warn)]',
  queued: 'text-[var(--foreground)]',
}

/** Polyglott's concept decks: one idea, every language you study, side by side. */
export default function Concepts() {
  const { t, i18n } = useTranslation()
  const [query, setQuery] = useState('')
  const [rows, setRows] = useState<ConceptRow[]>([])
  const [languages, setLanguages] = useState<LangCode[]>([])
  const [total, setTotal] = useState(0)
  const [busy, setBusy] = useState<string | null>(null)
  const [reviewing, setReviewing] = useState(false)
  const [available, setAvailable] = useState(0)

  useEffect(() => {
    if (reviewing) return
    const controller = new AbortController()
    getConceptReview(1, controller.signal).then(data => setAvailable(data.available)).catch(() => undefined)
    return () => controller.abort()
  }, [reviewing])

  const load = useCallback((offset: number, signal?: AbortSignal) => {
    getConcepts({ q: query, offset, limit: 40 }, signal)
      .then(data => {
        setRows(current => (offset === 0 ? data.concepts : [...current, ...data.concepts]))
        setLanguages(data.languages)
        setTotal(data.total)
      })
      .catch(() => undefined)
  }, [query])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => load(0, controller.signal), 200)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [load])

  async function study(concept: string) {
    setBusy(concept)
    try {
      await studyConcept(concept)
      setRows(current => current.map(row => row.concept !== concept ? row : {
        ...row,
        words: Object.fromEntries(Object.entries(row.words).map(([code, w]) => [code, w && w.status === 'new' ? { ...w, status: 'queued' as const } : w])),
      }))
    } catch {
      /* the button stays, so it can be pressed again */
    } finally {
      setBusy(null)
    }
  }

  return (
    <FeaturePage>
      <Link href="/languages" className="mb-3 inline-flex items-center gap-1 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('All languages')}
      </Link>
      <PageHeader title={t('concepts.title')} description={t('concepts.intro')} />
      {reviewing ? (
        <ConceptReview onDone={() => { setReviewing(false); load(0) }} />
      ) : (
      <>
      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] px-4 py-3">
        <Repeat size={16} className="text-[var(--primary)]" />
        <span className="text-[13px] text-[var(--foreground)]">
          {available > 0 ? t('concepts.review.ready', { n: available }) : t('concepts.review.none')}
        </span>
        <button
          type="button"
          disabled={available === 0}
          onClick={() => setReviewing(true)}
          className="ml-auto rounded-lg bg-[var(--primary)] px-3.5 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-40"
        >
          {t('concepts.review.start')}
        </button>
      </div>
      <input
        type="search"
        value={query}
        onChange={e => setQuery(e.target.value)}
        placeholder={t('concepts.search')}
        className="mb-4 w-full max-w-md rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]"
      />
      <div className={pageGridClass(3)}>
        {rows.map(row => {
          const fresh = Object.values(row.words).some(w => w?.status === 'new')
          return (
            <article key={row.concept} className="flex flex-col gap-2 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4">
              <h2 className="text-[15px] font-semibold capitalize text-[var(--foreground)]">{row.concept}</h2>
              <ul className="flex flex-col gap-1.5">
                {languages.map(code => {
                  const w = row.words[code]
                  if (!w) return null
                  const article = articleFor({ ...w, lang: code, glosses: [], rank: 0, card: null } as never)
                  return (
                    <li key={code} className="flex items-baseline gap-2 text-[14px]">
                      <span className="h-2 w-2 shrink-0 translate-y-[-1px] rounded-full" style={{ background: LANGUAGE_ACCENT[code] }} title={languageName(code, i18n.language)} />
                      <Link href={`/languages/${code}?tab=words&q=${encodeURIComponent(w.word)}`} lang={code} className="font-medium text-[var(--foreground)] hover:underline">
                        {article && <span className="mr-1 font-normal text-[var(--muted-foreground)]">{article}</span>}
                        {w.word}
                      </Link>
                      {w.reading && w.reading !== w.word && <span lang="ja" className="text-[12px] text-[var(--muted-foreground)]">{w.reading}</span>}
                      <span className={`ml-auto text-[11px] ${STATUS_STYLE[w.status] ?? 'text-[var(--muted-foreground)]'}`}>{t(`concepts.status.${w.status}`)}</span>
                    </li>
                  )
                })}
              </ul>
              {fresh && (
                <button type="button" disabled={busy === row.concept} onClick={() => void study(row.concept)} className="mt-auto self-start rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12px] font-medium hover:bg-[var(--muted)] disabled:opacity-50">
                  {t('concepts.study')}
                </button>
              )}
            </article>
          )
        })}
      </div>
      {rows.length < total && (
        <button type="button" onClick={() => load(rows.length)} className="mt-4 self-center rounded-lg px-4 py-2 text-[12.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
          {t('Load more')}
        </button>
      )}
      </>
      )}
    </FeaturePage>
  )
}
