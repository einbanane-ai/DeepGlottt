'use client'

import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, Eye, EyeOff, Loader2, Volume2, X } from 'lucide-react'
import {
  getContrasts,
  getPairSet,
  getShadowing,
  LANGUAGE_ACCENT,
  savePairs,
  saveShadowing,
  type LangCode,
  type PairSet,
  type ShadowItem,
  type SoundContrast,
  type SpeechResult,
} from '../api'
import { say, speak } from '../lib/speech'
import { MicButton, ReadAloudResult } from './Speak'

const percent = (share: number) => `${Math.round(share * 100)}%`

// ---------- shadowing ----------

/** Hear a sentence, say it straight after, see which words came through. */
export function Shadowing({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [items, setItems] = useState<ShadowItem[] | null>(null)
  const [index, setIndex] = useState(0)
  const [best, setBest] = useState<Record<number, number>>({})
  const [result, setResult] = useState<SpeechResult | null>(null)
  const [hidden, setHidden] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function load() {
    setItems(null)
    setError(null)
    setIndex(0)
    setBest({})
    setResult(null)
    getShadowing(lang)
      .then(data => setItems(data.items))
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }
  useEffect(load, [lang]) // eslint-disable-line react-hooks/exhaustive-deps

  const item = items?.[index]
  useEffect(() => {
    // Each sentence is heard first; shadowing starts from the sound, not the page.
    if (item) speak(item.text, lang)
  }, [item, lang])

  if (error) return <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>
  if (!items) return <Loader2 size={16} className="animate-spin text-[var(--muted-foreground)]" />
  if (items.length === 0) return <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13px] text-[var(--muted-foreground)]">{t('shadow.empty')}</p>

  if (!item) {
    const scores = Object.values(best)
    const mean = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : 0
    return (
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
        <p className="text-[14px] font-medium">{t('shadow.done', { count: scores.length, score: percent(mean) })}</p>
        <button type="button" onClick={load} className="mt-4 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
          {t('shadow.more')}
        </button>
      </div>
    )
  }

  const score = result?.comparison?.score
  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13px] text-[var(--muted-foreground)]">{t('shadow.intro')}</p>
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5" style={{ borderTop: `3px solid ${LANGUAGE_ACCENT[lang]}` }}>
        <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
          <span className="tabular-nums">{index + 1} / {items.length}</span>
          <button type="button" onClick={() => setHidden(h => !h)} className="inline-flex items-center gap-1 hover:text-[var(--foreground)]">
            {hidden ? <Eye size={13} /> : <EyeOff size={13} />} {hidden ? t('shadow.showText') : t('shadow.hideText')}
          </button>
        </div>
        <p lang={lang} className={`mt-3 text-[19px] leading-relaxed ${hidden && !result ? 'select-none blur-md' : ''}`}>{item.text}</p>
        {item.translation && !hidden && <p className="mt-1 text-[13px] text-[var(--muted-foreground)]">{item.translation}</p>}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => speak(item.text, lang)} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
            <Volume2 size={14} /> {t('shadow.listen')}
          </button>
          <MicButton
            lang={lang}
            expected={item.text}
            label={t('shadow.say')}
            size={18}
            onResult={heard => {
              setResult(heard)
              const value = heard.comparison?.score
              if (value === undefined || !heard.text) return
              setBest(b => ({ ...b, [index]: Math.max(b[index] ?? 0, value) }))
              void saveShadowing(lang, item.text, value).catch(() => undefined)
            }}
          />
          <span className="text-[12px] text-[var(--muted-foreground)]">{t('shadow.sayHint')}</span>
        </div>
        {result && (
          <div className="mt-4 border-t border-[var(--border)] pt-4">
            <ReadAloudResult lang={lang} result={result} />
            {score !== undefined && (
              <p className="mt-2 text-[12.5px] text-[var(--muted-foreground)]">{score >= 0.8 ? t('shadow.good') : t('shadow.again')}</p>
            )}
          </div>
        )}
      </div>
      <button
        type="button"
        onClick={() => {
          setResult(null)
          setIndex(i => i + 1)
        }}
        className="self-end rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]"
      >
        {t('shadow.next')}
      </button>
    </div>
  )
}

// ---------- minimal pairs ----------

function PairDrill({ lang, set, onDone }: { lang: LangCode; set: PairSet; onDone: () => void }) {
  const { t } = useTranslation()
  const [index, setIndex] = useState(0)
  const [picked, setPicked] = useState<number | null>(null)
  const [answers, setAnswers] = useState<{ heard: string; picked: string }[]>([])
  const [saved, setSaved] = useState<{ right: number; total: number } | null>(null)
  const playing = useRef(false)
  const item = set.items[index]
  const accent = LANGUAGE_ACCENT[lang]

  useEffect(() => {
    if (item) speak(item.options[item.answer].say, lang)
  }, [item, lang])

  async function both() {
    if (!item || playing.current) return
    playing.current = true
    for (const option of item.options) {
      await say(option.say, lang)
      await new Promise(resolve => window.setTimeout(resolve, 350))
    }
    playing.current = false
  }

  function choose(choice: number) {
    if (picked !== null || !item) return
    setPicked(choice)
    const next = [...answers, { heard: item.options[item.answer].word, picked: item.options[choice].word }]
    setAnswers(next)
    if (index + 1 === set.items.length) {
      void savePairs(lang, set.contrast, next)
        .then(result => setSaved(result))
        .catch(() => setSaved({ right: next.filter(a => a.heard === a.picked).length, total: next.length }))
    }
  }

  if (saved) {
    const confused = answers.filter(a => a.heard !== a.picked)
    return (
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
        <p className="text-[15px] font-medium">{t('pairs.result', { right: saved.right, total: saved.total })}</p>
        {confused.length > 0 && (
          <ul className="mt-3 flex flex-col gap-1 text-[13px]">
            {confused.map((a, i) => (
              <li key={i} lang={lang}>
                {t('pairs.heardPicked', { heard: a.heard, picked: a.picked })}
              </li>
            ))}
          </ul>
        )}
        <button type="button" onClick={onDone} className="mt-4 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
          {t('pairs.back')}
        </button>
      </div>
    )
  }
  if (!item) return null

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span className="font-medium text-[var(--foreground)]">{set.label}</span>
        <span className="tabular-nums">{index + 1} / {set.items.length}</span>
      </div>
      <div className="flex flex-col items-center gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-5 py-7" style={{ borderTop: `3px solid ${accent}` }}>
        <button type="button" aria-label={t('pairs.again')} onClick={() => speak(item.options[item.answer].say, lang)} className="flex h-16 w-16 items-center justify-center rounded-full bg-[var(--secondary)] hover:bg-[var(--muted)]">
          <Volume2 size={26} />
        </button>
        <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('pairs.which')}</p>
        <div className="grid w-full max-w-[460px] grid-cols-2 gap-3">
          {item.options.map((option, choice) => {
            const right = choice === item.answer
            const state = picked === null ? '' : right ? 'border-[#22a06b] bg-[#22a06b]/10' : choice === picked ? 'border-[#e0525a] bg-[#e0525a]/10' : 'opacity-60'
            return (
              <button key={choice} type="button" disabled={picked !== null} onClick={() => choose(choice)} className={`flex flex-col items-center gap-1 rounded-xl border border-[var(--border)] px-3 py-4 hover:bg-[var(--muted)]/40 ${state}`}>
                <span lang={lang} className="text-[22px] font-medium">{option.word}</span>
                {lang === 'ja' && option.say !== option.word && <span lang={lang} className="text-[12.5px] text-[var(--muted-foreground)]">{option.say}</span>}
                <span className="text-[11.5px] text-[var(--muted-foreground)]">{option.sound}</span>
                {picked !== null && <span className="line-clamp-2 text-[12px] text-[var(--muted-foreground)]">{option.meaning}</span>}
              </button>
            )
          })}
        </div>
        {picked !== null && (
          <div className="flex flex-wrap items-center justify-center gap-3 text-[13px]">
            <span className={picked === item.answer ? 'text-[var(--dt-good)]' : 'text-[#e0525a]'}>
              {picked === item.answer ? <Check size={15} className="mr-1 inline" /> : <X size={15} className="mr-1 inline" />}
              {picked === item.answer ? t('pairs.right') : t('pairs.wrong', { word: item.options[item.answer].word })}
            </span>
            <button type="button" onClick={() => void both()} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)]">
              <Volume2 size={13} /> {t('pairs.hearBoth')}
            </button>
          </div>
        )}
      </div>
      {picked !== null && index + 1 < set.items.length && (
        <button
          type="button"
          onClick={() => {
            setPicked(null)
            setIndex(i => i + 1)
          }}
          className="self-end rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]"
        >
          {t('pairs.next')}
        </button>
      )}
    </div>
  )
}

/** Tell apart words that differ in one sound (Polish sz/ś/s, French u/ou, Japanese long vowels…). */
export function SoundPairs({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [contrasts, setContrasts] = useState<SoundContrast[] | null>(null)
  const [set, setSet] = useState<PairSet | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  function load() {
    getContrasts(lang)
      .then(data => setContrasts(data.contrasts))
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }
  useEffect(load, [lang]) // eslint-disable-line react-hooks/exhaustive-deps

  async function start(contrast?: string) {
    setBusy(contrast ?? 'next')
    setError(null)
    try {
      setSet(await getPairSet(lang, contrast))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  if (set) {
    return (
      <PairDrill
        lang={lang}
        set={set}
        onDone={() => {
          setSet(null)
          load()
        }}
      />
    )
  }
  if (error) return <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>
  if (!contrasts) return <Loader2 size={16} className="animate-spin text-[var(--muted-foreground)]" />

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13px] text-[var(--muted-foreground)]">{t('pairs.intro')}</p>
      <button type="button" disabled={busy !== null} onClick={() => void start()} className="inline-flex items-center gap-1.5 self-start rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-60">
        {busy === 'next' && <Loader2 size={14} className="animate-spin" />}
        {t('pairs.start')}
      </button>
      <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
        {contrasts.map(contrast => (
          <li key={contrast.id}>
            <button type="button" disabled={busy !== null} onClick={() => void start(contrast.id)} className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-[13.5px] hover:bg-[var(--muted)]/40">
              <span className="min-w-0 flex-1 font-medium">{contrast.label}</span>
              <span className="shrink-0 text-[12px] tabular-nums text-[var(--muted-foreground)]">
                {busy === contrast.id ? <Loader2 size={13} className="animate-spin" /> : contrast.accuracy === null ? t('pairs.notTried') : percent(contrast.accuracy)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
