'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { Check, Headphones, PartyPopper, SkipForward } from 'lucide-react'
import dynamic from 'next/dynamic'
import {
  formatInterval,
  getQueue,
  LANGUAGE_ACCENT,
  reviewWord,
  setWordStatus,
  type Comeback,
  type LangCode,
  type QueueCard,
  type Rating,
} from '../api'
import ComebackNote, { showComeback } from './ComebackNote'
import { WordBack, WordFront } from './WordFace'
import { dropFromPack, refreshPack, syncOutbox } from '../offline'

const HandsFree = dynamic(() => import('./HandsFree'))

export const RATINGS: { rating: Rating; label: string; key: string; tone: string }[] = [
  { rating: 1, label: 'Again', key: '1', tone: 'text-[#e0525a]' },
  { rating: 2, label: 'Hard', key: '2', tone: 'text-[var(--dt-warn)]' },
  { rating: 3, label: 'Good', key: '3', tone: 'text-[var(--dt-good)]' },
  { rating: 4, label: 'Easy', key: '4', tone: 'text-[#3b82f6]' },
]

/** Network failures (e.g. the Pi restarting) are retried for about a minute before giving up. */
async function withReconnect<T>(call: (retry: boolean) => Promise<T>, onWaiting: (waiting: boolean) => void): Promise<T> {
  const delays = [1000, 2000, 4000, 8000, 15000, 30000]
  for (let attempt = 0; ; attempt += 1) {
    try {
      const result = await call(attempt > 0)
      onWaiting(false)
      return result
    } catch (err) {
      // A failed fetch rejects with a TypeError when the server can't be reached; HTTP errors are real errors.
      if (!(err instanceof TypeError) || attempt >= delays.length) {
        onWaiting(false)
        throw err
      }
      onWaiting(true)
      await new Promise(resolve => window.setTimeout(resolve, delays[attempt]))
    }
  }
}

/** A button or link focused with the keyboard (not one just clicked with the mouse). */
export function keyboardFocused(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && target.closest('button, a, summary') !== null && target.matches(':focus-visible')
}

interface SessionStats {
  reviewed: number
  again: number
  learnedNew: number
}

export default function ReviewSession({ lang, onChange }: { lang: LangCode; onChange?: () => void }) {
  const { t } = useTranslation()
  const [queue, setQueue] = useState<QueueCard[] | null>(null)
  const [comeback, setComeback] = useState<Comeback | undefined>()
  const [revealed, setRevealed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reconnecting, setReconnecting] = useState(false)
  const [handsFree, setHandsFree] = useState(false)
  const [stats, setStats] = useState<SessionStats>({ reviewed: 0, again: 0, learnedNew: 0 })
  const shownAt = useRef(Date.now())

  const load = useCallback(
    (signal?: AbortSignal) => {
      setError(null)
      // Ratings given offline go in first, so the queue reflects them.
      syncOutbox()
        .catch(() => 0)
        .then(() => getQueue(lang, signal))
        .then(data => {
          setQueue(data.cards)
          setComeback(data.language.comeback)
          setRevealed(false)
          shownAt.current = Date.now()
          void refreshPack(lang) // keep cards on the device for the next time the server is away
        })
        .catch(err => {
          if (!signal?.aborted) setError(err instanceof Error ? err.message : String(err))
        })
    },
    [lang],
  )

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const card = queue?.[0]

  // One queue holds at most 100 cards: when a session empties it, more may still be due (a big
  // pile after a break). Ask once more before saying "all caught up".
  const [drained, setDrained] = useState(false)
  const emptied = queue !== null && queue.length === 0 && stats.reviewed > 0
  useEffect(() => {
    if (!emptied || drained) return
    let live = true
    getQueue(lang)
      .then(data => {
        if (!live) return
        if (data.cards.length === 0) return setDrained(true)
        setQueue(data.cards)
        setComeback(data.language.comeback)
        shownAt.current = Date.now()
      })
      .catch(() => live && setDrained(true))
    return () => {
      live = false
    }
  }, [drained, emptied, lang])

  const advance = useCallback((requeue?: QueueCard) => {
    setQueue(current => {
      if (!current) return current
      const rest = current.slice(1)
      return requeue ? [...rest, requeue] : rest
    })
    setRevealed(false)
    shownAt.current = Date.now()
  }, [])

  const rate = useCallback(
    async (rating: Rating) => {
      if (!card || busy) return
      setBusy(true)
      try {
        const elapsed = Date.now() - shownAt.current
        const at = new Date().toISOString()
        const result = await withReconnect(retry => reviewWord(lang, card.id, rating, elapsed, retry ? at : undefined), setReconnecting)
        dropFromPack(lang, card.id)
        setStats(s => ({
          reviewed: s.reviewed + 1,
          again: s.again + (rating === 1 ? 1 : 0),
          learnedNew: s.learnedNew + (card.is_new ? 1 : 0),
        }))
        advance(result.repeat_in_session ? result.word : undefined)
        onChange?.()
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setBusy(false)
      }
    },
    [advance, busy, card, lang, onChange],
  )

  const mark = useCallback(
    async (status: 'known' | 'skipped') => {
      if (!card || busy) return
      setBusy(true)
      try {
        await withReconnect(() => setWordStatus(lang, card.id, status), setReconnecting)
        advance()
        // The next new card shows the same buttons: Space must not press this one again.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
        onChange?.()
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setBusy(false)
      }
    },
    [advance, busy, card, lang, onChange],
  )

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.metaKey || event.ctrlKey || event.altKey || handsFree) return
      const target = event.target as HTMLElement | null
      if (target && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))) return
      // Enter or Space on a button reached with the keyboard is that button's own click.
      if ((event.key === ' ' || event.key === 'Enter') && keyboardFocused(target)) return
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
        } else if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault()
          void rate(3)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [handsFree, rate, revealed])

  if (error) {
    return (
      <div role="alert" className="rounded-xl bg-[var(--secondary)] p-4 text-sm text-[var(--destructive)]">
        {error}
        <button type="button" className="ml-3 underline" onClick={() => load()}>
          {t('Retry')}
        </button>
      </div>
    )
  }

  if (!queue) {
    return <div className="h-[420px] animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />
  }

  if (!card && emptied && !drained) {
    return <div className="h-[420px] animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />
  }

  if (!card) {
    return (
      <div className="flex flex-col items-center gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-14 text-center">
        <PartyPopper size={36} strokeWidth={1.4} style={{ color: LANGUAGE_ACCENT[lang] }} />
        <div>
          <h2 className="text-[18px] font-semibold text-[var(--foreground)]">{t('All caught up')}</h2>
          <p className="mt-1 text-[13px] text-[var(--muted-foreground)]">
            {stats.reviewed > 0
              ? t('languages.sessionSummary', {
                  reviewed: stats.reviewed,
                  learned: stats.learnedNew,
                  accuracy: Math.round(((stats.reviewed - stats.again) / stats.reviewed) * 100),
                })
              : t('Nothing is due right now. New words unlock again tomorrow.')}
          </p>
        </div>
        <Link href="/languages" className="text-[13px] font-medium text-[var(--primary)] hover:underline">
          {t('Back to all languages')}
        </Link>
      </div>
    )
  }

  const remaining = queue.length
  const newLeft = queue.filter(c => c.is_new).length

  if (handsFree) {
    return (
      <HandsFree
        lang={lang}
        card={card}
        remaining={remaining}
        turn={stats.reviewed}
        onRate={rate}
        onStop={() => setHandsFree(false)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {reconnecting && (
        <p role="status" className="animate-pulse rounded-lg bg-[var(--secondary)] px-3 py-2 text-center text-[12.5px] text-[var(--muted-foreground)]">
          {t('review.reconnecting')}
        </p>
      )}
      {stats.reviewed === 0 && showComeback(comeback) && (
        <ComebackNote
          lang={lang}
          comeback={comeback}
          accent={LANGUAGE_ACCENT[lang]}
          onChange={() => {
            load()
            onChange?.()
          }}
        />
      )}
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>
          {t('languages.remaining', { count: remaining })}
          {newLeft > 0 && <span className="ml-2">· {t('languages.newLeft', { count: newLeft })}</span>}
        </span>
        <span className="flex items-center gap-3">
          <button type="button" onClick={() => setHandsFree(true)} className="inline-flex items-center gap-1 hover:text-[var(--foreground)]">
            <Headphones size={13} /> {t('handsfree.start')}
          </button>
          <span className="tabular-nums">{t('languages.reviewedCount', { count: stats.reviewed })}</span>
        </span>
      </div>

      <div
        data-tour="tour-card"
        className="relative flex min-h-[420px] flex-col rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 pb-6 pt-10 shadow-[0_1px_3px_rgba(0,0,0,0.04)] sm:px-10"
        style={{ borderTop: `3px solid ${LANGUAGE_ACCENT[lang]}` }}
        onClick={() => !revealed && setRevealed(true)}
      >
        {card.is_new && (
          <span className="absolute left-4 top-3 rounded-md bg-[var(--muted)] px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
            {t('New')}
            {card.looks_english && <> · {t('languages.looksEnglish')}</>}
          </span>
        )}
        <span className="absolute right-4 top-3 text-[11px] tabular-nums text-[var(--muted-foreground)]">#{card.rank}</span>

        <WordFront word={card} showReading={revealed} />

        {revealed ? (
          <div className="mx-auto mt-7 w-full max-w-[560px] border-t border-[var(--border)] pt-6">
            <WordBack word={card} />
          </div>
        ) : (
          <div className="mt-auto flex justify-center pt-10">
            <button
              type="button"
              onClick={() => setRevealed(true)}
              className="rounded-lg bg-[var(--primary)] px-6 py-2.5 text-[13.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90"
            >
              {t('Show answer')} <kbd className="ml-2 text-[11px]">{t('Space')}</kbd>
            </button>
          </div>
        )}
      </div>

      {revealed && (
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

      {card.is_new && (
        <div className="flex justify-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void mark('known')}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)] disabled:opacity-50"
          >
            <Check size={14} /> {t('I already know this')}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void mark('skipped')}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)] disabled:opacity-50"
          >
            <SkipForward size={14} /> {t('Skip word')}
          </button>
        </div>
      )}
    </div>
  )
}
