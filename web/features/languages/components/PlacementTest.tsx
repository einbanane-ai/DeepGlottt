'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  getPlacement,
  LANGUAGE_ACCENT,
  submitPlacement,
  type LangCode,
  type PlacementResult,
  type PlacementTest as Test,
} from '../api'

const ARTICLE: Partial<Record<LangCode, Record<string, string>>> = {
  de: { m: 'der', f: 'die', n: 'das' },
  fr: { m: 'le', f: 'la' },
}

/**
 * Intro test for a language you've started: frequency-banded words, "know it?",
 * and a reveal so answers stay honest. Stops once two bands in a row go badly.
 */
export default function PlacementTest({
  lang,
  name,
  onDone,
  fast = false,
}: {
  lang: LangCode
  name: string
  onDone: (result: PlacementResult | null) => void
  /** The fast track back into a dormant language: upper bands and grammar from B1 only. */
  fast?: boolean
}) {
  const { t } = useTranslation()
  const [test, setTest] = useState<Test | null>(null)
  const [kana, setKana] = useState<{ hiragana?: boolean; katakana?: boolean }>({})
  const [band, setBand] = useState(0)
  const [index, setIndex] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [answers, setAnswers] = useState<{ band: number; known: boolean }[]>([])
  // After the vocabulary part: grammar items (null = not started yet).
  const [grammarAt, setGrammarAt] = useState<number | null>(null)
  const [grammar, setGrammar] = useState<{ index: number; choice: string }[]>([])
  const [result, setResult] = useState<PlacementResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getPlacement(lang, fast).then(setTest).catch(err => setError(String(err?.message ?? err)))
  }, [lang, fast])

  const accent = LANGUAGE_ACCENT[lang]
  const needsKana = Boolean(test?.kana_check) && (kana.hiragana === undefined || kana.katakana === undefined)

  /** End of the vocabulary part: go on to grammar if this language has items, else submit. */
  function finish(all: { band: number; known: boolean }[]) {
    setAnswers(all)
    if (test?.grammar?.length && grammarAt === null) {
      setGrammarAt(0)
      return
    }
    void submit(all, grammar)
  }

  function choose(choice: string) {
    if (!test?.grammar || grammarAt === null) return
    const item = test.grammar[grammarAt]
    const next = [...grammar, { index: item.index, choice }]
    setGrammar(next)
    if (grammarAt + 1 < test.grammar.length) setGrammarAt(grammarAt + 1)
    else void submit(answers, next)
  }

  async function submit(all: { band: number; known: boolean }[], grammarAnswers: { index: number; choice: string }[]) {
    setBusy(true)
    setError(null)
    setAnswers(all)
    try {
      const done = await submitPlacement(
        lang,
        all,
        test?.kana_check ? { hiragana: Boolean(kana.hiragana), katakana: Boolean(kana.katakana) } : undefined,
        grammarAnswers,
        fast,
      )
      setResult(done)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  function answer(known: boolean) {
    if (!test) return
    // Answers carry the test's band numbers (the fast track starts at a higher band).
    const real = test.bands[band].band
    const next = [...answers, { band: real, known }]
    setAnswers(next)
    setRevealed(false)
    const items = test.bands[band].items
    if (index + 1 < items.length) {
      setIndex(index + 1)
      return
    }
    // End of a band: stop early when this band and the one before went badly.
    const share = (b: number) => {
      const rows = next.filter(a => a.band === b)
      return rows.length ? rows.filter(a => a.known).length / rows.length : 0
    }
    const struggling = share(real) < 0.3 && (band === 0 || share(test.bands[band - 1].band) < 0.5)
    if (band + 1 >= test.bands.length || struggling) {
      finish(next)
      return
    }
    setBand(band + 1)
    setIndex(0)
  }

  if (error) {
    return (
      <div role="alert" className="rounded-xl bg-[var(--secondary)] p-4 text-sm text-[var(--destructive)]">
        {error}
        {answers.length > 0 && (
          <button type="button" disabled={busy} className="ml-3 underline" onClick={() => void submit(answers, grammar)}>
            {t('Retry')}
          </button>
        )}
        <button type="button" className="ml-3 underline" onClick={() => onDone(null)}>
          {t('Skip')}
        </button>
      </div>
    )
  }
  if (!test) return <div className="h-64 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />

  if (result) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-10 text-center" style={{ borderTop: `3px solid ${accent}` }}>
        <p className="text-[13px] text-[var(--muted-foreground)]">{name}</p>
        <p className="text-[40px] font-semibold leading-none" style={{ color: accent }}>{result.level}</p>
        {result.grammar_level && (
          <p className="text-[13px] text-[var(--muted-foreground)]">
            {t('placement.split', { vocabulary: result.vocabulary_level, grammar: result.grammar_level })}
          </p>
        )}
        <p className="max-w-md text-[14px] text-[var(--foreground)]">
          {t('placement.result', { estimate: result.estimate, marked: result.marked_known })}
        </p>
        {result.fast_track && <p className="max-w-md text-[13px] text-[var(--muted-foreground)]">{t('fastTrack.result', { name })}</p>}
        {result.full_test && <p className="max-w-md text-[13px] text-[var(--muted-foreground)]">{t('fastTrack.fullTest', { name })}</p>}
        <button type="button" onClick={() => onDone(result)} className="mt-2 rounded-lg bg-[var(--primary)] px-5 py-2 text-[13.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90">
          {t('Continue')}
        </button>
      </div>
    )
  }

  if (grammarAt !== null && test.grammar?.[grammarAt]) {
    const item = test.grammar[grammarAt]
    return (
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
          <span>{t('placement.grammarPart', { name })}</span>
          <span className="tabular-nums">{grammarAt + 1}/{test.grammar.length}</span>
        </div>
        <div className="flex min-h-[240px] flex-col items-center justify-center gap-5 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-8 text-center" style={{ borderTop: `3px solid ${accent}` }}>
          <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('placement.pickRight')}</p>
          <p lang={lang} className="text-[22px] font-medium text-[var(--foreground)]">{item.prompt}</p>
          <div className="flex flex-wrap justify-center gap-2">
            {item.choices.map(choice => (
              <button key={choice} type="button" disabled={busy} onClick={() => choose(choice)} lang={lang} className="rounded-lg border border-[var(--border)] px-4 py-2 text-[14px] hover:bg-[var(--muted)] disabled:opacity-50">
                {choice}
              </button>
            ))}
          </div>
          <button type="button" disabled={busy} onClick={() => choose('')} className="text-[12px] text-[var(--muted-foreground)] hover:underline">{t("Don't know")}</button>
        </div>
      </div>
    )
  }

  if (needsKana) {
    const script = kana.hiragana === undefined ? 'hiragana' : 'katakana'
    const sample = script === 'hiragana' ? 'あ い う え お か き く' : 'ア イ ウ エ オ カ キ ク'
    return (
      <div className="flex flex-col items-center gap-5 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-10 text-center" style={{ borderTop: `3px solid ${accent}` }}>
        <p lang="ja" className="text-[34px] tracking-widest text-[var(--foreground)]">{sample}</p>
        <p className="text-[14px] text-[var(--foreground)]">{t(script === 'hiragana' ? 'placement.knowHiragana' : 'placement.knowKatakana')}</p>
        <div className="flex gap-2">
          <button type="button" onClick={() => setKana(k => ({ ...k, [script]: true }))} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">{t('Yes')}</button>
          <button type="button" onClick={() => setKana(k => ({ ...k, [script]: false }))} className="rounded-lg border border-[var(--border)] px-4 py-2 text-[13px]">{t('Not yet')}</button>
        </div>
      </div>
    )
  }

  const item = test.bands[band]?.items[index]
  if (!item) {
    return (
      <button type="button" disabled={busy} onClick={() => finish(answers)} className="self-center rounded-lg bg-[var(--primary)] px-5 py-2 text-[13.5px] font-medium text-[var(--primary-foreground)]">
        {t('placement.finishNow')}
      </button>
    )
  }
  const article = item.pos === 'noun' && item.gender ? ARTICLE[lang]?.[item.gender.split(' ')[0]] : undefined
  const totalItems = test.bands.reduce((a, b) => a + b.items.length, 0)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{t('placement.progress', { name, band: band + 1, bands: test.bands.length })}</span>
        <span className="tabular-nums">{answers.length}/{totalItems}</span>
      </div>
      <div className="flex min-h-[260px] flex-col items-center justify-center gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-8 text-center" style={{ borderTop: `3px solid ${accent}` }}>
        <p lang={lang} className="text-[40px] font-semibold text-[var(--foreground)]">
          {article && <span className="mr-2 font-normal text-[var(--muted-foreground)]">{article}</span>}
          {item.word}
        </p>
        {revealed ? (
          <>
            {item.reading && item.reading !== item.word && <p lang="ja" className="text-[16px] text-[var(--muted-foreground)]">{item.reading}</p>}
            <p className="text-[15px] text-[var(--foreground)]">{item.meaning}</p>
            <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('placement.wereYouRight')}</p>
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={() => answer(true)} className="rounded-lg bg-[#22a06b] px-4 py-2 text-[13px] font-medium text-white">{t('Yes, I knew it')}</button>
              <button type="button" disabled={busy} onClick={() => answer(false)} className="rounded-lg border border-[var(--border)] px-4 py-2 text-[13px]">{t('No')}</button>
            </div>
          </>
        ) : (
          <>
            <p className="text-[13px] text-[var(--muted-foreground)]">{t('placement.doYouKnow')}</p>
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={() => setRevealed(true)} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">{t('I know it')}</button>
              <button type="button" disabled={busy} onClick={() => answer(false)} className="rounded-lg border border-[var(--border)] px-4 py-2 text-[13px]">{t("Don't know")}</button>
            </div>
          </>
        )}
      </div>
      <button type="button" onClick={() => finish(answers)} disabled={busy} className="self-center text-[12px] text-[var(--muted-foreground)] underline-offset-2 hover:underline">
        {t('placement.finishNow')}
      </button>
    </div>
  )
}
