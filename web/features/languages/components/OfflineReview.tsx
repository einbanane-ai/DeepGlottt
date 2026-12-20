'use client'

import { useCallback, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowLeft } from 'lucide-react'
import { LANGUAGE_ACCENT, languageName, type LangCode } from '../api'
import { loadPacks, outbox, recordOfflineRating, storageSnapshot, subscribeStorage, type OfflineCard, type OfflinePack } from '../offline'
import { WordFront } from './WordFace'

const LANGS = Object.keys(LANGUAGE_ACCENT) as LangCode[]

const RATINGS: { rating: 1 | 2 | 3 | 4; label: string; tone: string }[] = [
  { rating: 1, label: 'Again', tone: 'text-[#e0525a]' },
  { rating: 2, label: 'Hard', tone: 'text-[var(--dt-warn)]' },
  { rating: 3, label: 'Good', tone: 'text-[var(--dt-good)]' },
  { rating: 4, label: 'Easy', tone: 'text-[#3b82f6]' },
]

const button =
  'rounded-lg border border-[var(--border)] px-4 py-2 text-[13px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'

/** The answer side without anything that needs the server: meanings and one example. */
function OfflineBack({ card }: { card: OfflineCard }) {
  const example = card.examples?.[0]
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      {card.lang === 'ja' && card.reading && card.reading !== card.word && (
        <span lang="ja" className="text-[16px]">{card.reading}</span>
      )}
      <ol className="flex flex-col gap-1 text-[15px]">
        {card.glosses.slice(0, 4).map((gloss, i) => (
          <li key={i}>{gloss.text}</li>
        ))}
      </ol>
      {example && (
        <p className="max-w-md text-[13px] text-[var(--muted-foreground)]">
          <span lang={card.lang} className="text-[var(--foreground)]">{example.text}</span>
          {example.en && <><br />{example.en}</>}
        </p>
      )}
    </div>
  )
}

/** Reviews the cards saved on this device while the server can't be reached. */
export default function OfflineReview() {
  const { t, i18n } = useTranslation()
  // Read from this device's storage on the client; the prerendered page shows nothing.
  const snapshot = useSyncExternalStore(subscribeStorage, () => storageSnapshot(LANGS), () => '')
  const { packs, pending } = useMemo(
    () => (snapshot ? { packs: loadPacks(LANGS), pending: outbox().length } : { packs: [], pending: 0 }),
    [snapshot],
  )
  const [lang, setLang] = useState<LangCode | null>(null)
  const [queue, setQueue] = useState<OfflineCard[]>([])
  const [revealed, setRevealed] = useState(false)
  const shownAt = useRef(0)

  const start = useCallback((pack: OfflinePack) => {
    setLang(pack.lang)
    setQueue(pack.cards)
    setRevealed(false)
    shownAt.current = Date.now()
  }, [])

  const rate = useCallback((rating: 1 | 2 | 3 | 4) => {
    const card = queue[0]
    if (!card || !lang) return
    recordOfflineRating({
      lang,
      lexeme_id: card.id,
      rating,
      duration_ms: Math.min(Date.now() - shownAt.current, 3_600_000),
      reviewed_at: new Date().toISOString(),
    })
    // "Again" comes back at the end of this session, as it would online.
    setQueue(rest => (rating === 1 ? [...rest.slice(1), card] : rest.slice(1)))
    setRevealed(false)
    shownAt.current = Date.now()
  }, [queue, lang])

  if (lang) {
    const card = queue[0]
    return (
      <section className="flex w-full max-w-md flex-col items-center gap-5">
        <button
          type="button"
          onClick={() => setLang(null)}
          className="inline-flex items-center gap-1.5 self-start text-[13px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
        >
          <ArrowLeft size={14} /> {t('offline.back')}
        </button>
        {card ? (
          <>
            <p className="text-[12px] text-[var(--muted-foreground)]">{t('languages.remaining', { count: queue.length })}</p>
            <WordFront word={card} showReading={revealed} />
            {revealed ? (
              <>
                <OfflineBack card={card} />
                <div className="grid w-full grid-cols-4 gap-2">
                  {RATINGS.map(({ rating, label, tone }) => (
                    <button key={rating} type="button" onClick={() => rate(rating)} className={`${button} ${tone}`}>
                      {t(label)}
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <button type="button" onClick={() => setRevealed(true)} className={button}>
                {t('Show answer')}
              </button>
            )}
          </>
        ) : (
          <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('offline.done')}</p>
        )}
      </section>
    )
  }

  if (!packs.length && !pending) return null
  return (
    <section className="flex w-full max-w-sm flex-col items-stretch gap-2">
      {packs.length > 0 && <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('offline.saved')}</p>}
      {packs.map(pack => (
        <button key={pack.lang} type="button" onClick={() => start(pack)} className={`${button} flex items-center justify-between`}>
          <span>{t('offline.review', { language: languageName(pack.lang, i18n.language) })}</span>
          <span className="tabular-nums text-[var(--muted-foreground)]">{pack.cards.length}</span>
        </button>
      ))}
      {pending > 0 && (
        <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('offline.pending', { n: pending })}</p>
      )}
    </section>
  )
}
