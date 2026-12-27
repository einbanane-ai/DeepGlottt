'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PartyPopper } from 'lucide-react'
import {
  formatInterval,
  getConceptReview,
  LANGUAGE_ACCENT,
  languageName,
  reviewWord,
  type ConceptRound,
  type LangCode,
  type Rating,
} from '../api'
import { dropFromPack } from '../offline'
import { RATINGS, keyboardFocused } from './ReviewSession'
import { articleFor } from './WordFace'

/** One meaning, recalled in each language you study, one after another. Each answer rates that card. */
export default function ConceptReview({ onDone }: { onDone: () => void }) {
  const { t, i18n } = useTranslation()
  const [rounds, setRounds] = useState<ConceptRound[] | null>(null)
  const [round, setRound] = useState(0)
  const [step, setStep] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [answers, setAnswers] = useState<Rating[]>([])
  const [answered, setAnswered] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const shownAt = useRef(Date.now())

  const load = useCallback((signal?: AbortSignal) => {
    setError(null)
    getConceptReview(10, signal)
      .then(data => {
        setRounds(data.concepts)
        setRound(0)
        setStep(0)
        setAnswers([])
        setRevealed(false)
        shownAt.current = Date.now()
      })
      .catch(err => {
        if (!signal?.aborted) setError(err instanceof Error ? err.message : String(err))
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const current = rounds?.[round]
  const card = current?.cards[step]

  const rate = useCallback(
    async (rating: Rating) => {
      if (!current || !card || busy) return
      setBusy(true)
      try {
        await reviewWord(card.lang as LangCode, card.id, rating, Date.now() - shownAt.current)
        dropFromPack(card.lang as LangCode, card.id)
        setAnswered(n => n + 1)
        if (step + 1 < current.cards.length) {
          setAnswers(a => [...a, rating])
          setStep(step + 1)
        } else {
          setAnswers([])
          setStep(0)
          setRound(round + 1)
        }
        setRevealed(false)
        shownAt.current = Date.now()
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setBusy(false)
      }
    },
    [busy, card, current, round, step],
  )

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.target instanceof HTMLElement && ['INPUT', 'TEXTAREA'].includes(event.target.tagName)) return
      if (!card) return
      if ((event.key === ' ' || event.key === 'Enter') && keyboardFocused(event.target)) return
      if (!revealed && (event.key === ' ' || event.key === 'Enter')) {
        event.preventDefault()
        setRevealed(true)
        return
      }
      if (revealed) {
        const match = RATINGS.find(r => r.key === event.key)
        if (match) {
          event.preventDefault()
          void rate(match.rating)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [card, rate, revealed])

  if (error) {
    return (
      <div role="alert" className="rounded-xl bg-[var(--secondary)] p-4 text-sm text-[var(--destructive)]">
        {error}
        <button type="button" className="ml-3 underline" onClick={() => load()}>{t('Retry')}</button>
      </div>
    )
  }
  if (!rounds) return <div className="h-[360px] animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />

  if (!current) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-12 text-center">
        <PartyPopper size={28} className="text-[var(--primary)]" />
        <p className="text-[14px] text-[var(--foreground)]">
          {rounds.length ? t('concepts.review.done', { n: rounds.length, answers: answered }) : t('concepts.review.none')}
        </p>
        <div className="flex gap-2">
          {rounds.length > 0 && (
            <button type="button" onClick={() => load()} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90">
              {t('concepts.review.more')}
            </button>
          )}
          <button type="button" onClick={onDone} className="rounded-lg border border-[var(--border)] px-4 py-2 text-[13px] hover:bg-[var(--muted)]">
            {t('concepts.review.back')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-[640px] flex-col gap-4">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{t('concepts.review.progress', { n: round + 1, total: rounds.length })}</span>
        <button type="button" onClick={onDone} className="hover:text-[var(--foreground)]">{t('concepts.review.back')}</button>
      </div>
      <div className="flex flex-col gap-5 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-8 sm:px-10">
        <div className="text-center">
          <p className="text-[12px] uppercase tracking-wide text-[var(--muted-foreground)]">{t('concepts.review.prompt')}</p>
          <h2 className="mt-1 text-[28px] font-semibold capitalize text-[var(--foreground)]">{current.concept}</h2>
        </div>
        <ul className="flex flex-col gap-2">
          {current.cards.map((c, i) => {
            const code = c.lang as LangCode
            const shown = i < step || (i === step && revealed)
            const article = articleFor(c)
            const rating = answers[i]
            const tone = rating ? RATINGS.find(r => r.rating === rating)?.tone : ''
            return (
              <li
                key={c.id}
                className={`flex items-baseline gap-3 rounded-xl px-3 py-2.5 ${i === step ? 'bg-[var(--muted)]' : ''}`}
              >
                <span className="h-2 w-2 shrink-0 translate-y-[-1px] rounded-full" style={{ background: LANGUAGE_ACCENT[code] }} />
                <span className="w-24 shrink-0 text-[12.5px] text-[var(--muted-foreground)]">{languageName(code, i18n.language)}</span>
                {shown ? (
                  <span lang={code} className="text-[18px] font-medium text-[var(--foreground)]">
                    {article && <span className="mr-1 font-normal text-[var(--muted-foreground)]">{article}</span>}
                    {c.word}
                    {c.reading && c.reading !== c.word && <span lang="ja" className="ml-2 text-[13px] text-[var(--muted-foreground)]">{c.reading}</span>}
                  </span>
                ) : (
                  <span className="text-[18px] text-[var(--muted-foreground)]">{i === step ? '?' : '…'}</span>
                )}
                {rating && <span className={`ml-auto text-[12px] font-semibold ${tone}`}>{t(RATINGS[rating - 1].label)}</span>}
              </li>
            )
          })}
        </ul>
        {!revealed && card && (
          <button
            type="button"
            onClick={() => setRevealed(true)}
            className="self-center rounded-lg bg-[var(--primary)] px-6 py-2.5 text-[13.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90"
          >
            {t('Show answer')} <kbd className="ml-2 text-[11px]">{t('Space')}</kbd>
          </button>
        )}
      </div>
      {revealed && card && (
        <div className="grid grid-cols-4 gap-2">
          {RATINGS.map(({ rating, label, key, tone }) => (
            <button
              key={rating}
              type="button"
              disabled={busy}
              onClick={() => void rate(rating)}
              className="flex flex-col items-center gap-0.5 rounded-xl border border-[var(--border)] bg-[var(--card)] px-2 py-2.5 transition-colors hover:bg-[var(--muted)] disabled:opacity-50"
            >
              <span className={`text-[13.5px] font-semibold ${tone}`}>{t(label)}</span>
              <span className="text-[11px] tabular-nums text-[var(--muted-foreground)]">
                {formatInterval(card.previews[String(rating) as '1' | '2' | '3' | '4'])} · {key}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
