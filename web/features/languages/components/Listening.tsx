'use client'

import { shouldSubmitOnEnter } from '@/lib/composer-keyboard'
import { Tooltip } from '@/shared/ui/Tooltip'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Headphones, Loader2, Play, RotateCcw } from 'lucide-react'
import {
  checkListening,
  getListeningSet,
  getListeningSets,
  LANGUAGE_ACCENT,
  newListeningSet,
  type LangCode,
  type ListeningCheck,
  type ListeningSet,
  type ListeningSummary,
} from '../api'
import { Shadowing, SoundPairs } from './Ears'
import { hasVoice, speak, stopSpeaking } from '../lib/speech'
import { MARK_STYLE, MicButton } from './Speak'
import KeyboardButton from './KeyboardButton'

const percent = (score: number) => `${Math.round(score * 100)}%`

/** The marked sentence: each word coloured by whether it was caught. */
function Marked({ lang, check }: { lang: LangCode; check: ListeningCheck }) {
  const spaced = lang !== 'ja'
  return (
    <p lang={lang} className="text-[17px] leading-relaxed">
      {check.words.map((word, i) => (
        <span key={i} className={MARK_STYLE[word.mark]}>
          {word.text}
          {spaced ? ' ' : ''}
        </span>
      ))}
    </p>
  )
}

/** One sentence: listen, answer by typing or speaking, see what you caught. */
function Sentence({
  lang,
  set,
  index,
  onChecked,
  onNext,
}: {
  lang: LangCode
  set: ListeningSet
  index: number
  onChecked: (score: number) => void
  onNext: () => void
}) {
  const { t } = useTranslation()
  const item = set.items[index]
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState<ListeningCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)
  const next = useRef<HTMLButtonElement>(null)
  const accent = LANGUAGE_ACCENT[lang]

  const play = useCallback(() => {
    if (speak(item.text, lang, () => setPlaying(false))) setPlaying(true)
  }, [item.text, lang])

  useEffect(() => {
    setAnswer('')
    setResult(null)
    setError(null)
    play()
    input.current?.focus()
    return () => stopSpeaking()
  }, [index, play])

  useEffect(() => {
    if (result) next.current?.focus()
  }, [result])

  async function submit(text: string) {
    setBusy(true)
    setError(null)
    try {
      const checked = await checkListening(lang, set.id, index, text)
      setResult(checked)
      onChecked(checked.score)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{t('listen.progress', { n: index + 1, total: set.items.length })}</span>
        <span>{t('listen.slowHint')}</span>
      </div>
      <div className="my-5 flex justify-center">
        <Tooltip label={t('listen.play')} description={t('listen.slowHint')}>
          <button
            type="button"
            onClick={play}
            aria-label={t('listen.play')}
            className={`flex h-16 w-16 items-center justify-center rounded-full text-white shadow-sm transition-transform active:scale-95 ${playing ? 'animate-pulse' : ''}`}
            style={{ background: accent }}
          >
            <Play size={26} fill="currentColor" className="translate-x-[2px]" />
          </button>
        </Tooltip>
      </div>

      {!result ? (
        <form
          onSubmit={event => {
            event.preventDefault()
            if (!busy) void submit(answer)
          }}
          className="flex flex-col gap-3"
        >
          <textarea
            ref={input}
            lang={lang}
            rows={2}
            value={answer}
            onChange={event => setAnswer(event.target.value)}
            onKeyDown={event => {
              if (shouldSubmitOnEnter(event)) {
                event.preventDefault()
                if (!busy) void submit(answer)
              }
            }}
            placeholder={t('listen.placeholder')}
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
            className="w-full resize-none rounded-xl border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-[16px] outline-none focus:border-[var(--primary)]"
          />
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={busy || !answer.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-50"
            >
              {busy && <Loader2 size={14} className="animate-spin" />}
              {t('listen.check')}
            </button>
            <KeyboardButton />
            <MicButton
              lang={lang}
              label={t('listen.say')}
              onResult={spoken => {
                if (spoken.text) {
                  setAnswer(spoken.text)
                  void submit(spoken.text)
                }
              }}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => void submit('')}
              className="ml-auto text-[12.5px] text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline"
            >
              {t('listen.reveal')}
            </button>
          </div>
          {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
        </form>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="rounded-xl bg-[var(--secondary)] px-4 py-3">
            <div className="mb-1 flex items-baseline justify-between gap-3 text-[12px]">
              <span className="font-medium">
                {result.passed ? t('speak.great') : result.score >= 0.6 ? t('speak.good') : t('speak.tryAgain')}
              </span>
              <span className="tabular-nums text-[var(--muted-foreground)]">{t('speak.score', { percent: Math.round(result.score * 100) })}</span>
            </div>
            <Marked lang={lang} check={result} />
            {result.reading && <p lang={lang} className="mt-0.5 text-[13px] text-[var(--muted-foreground)]">{result.reading}</p>}
            {result.translation && <p className="mt-1 text-[13px] text-[var(--muted-foreground)]">{result.translation}</p>}
            {result.answer && (
              <p className="mt-2 text-[12px] text-[var(--muted-foreground)]">
                {t('listen.youWrote')}: <span lang={lang}>{result.answer}</span>
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              ref={next}
              type="button"
              onClick={onNext}
              className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]"
            >
              {index + 1 < set.items.length ? t('listen.next') : t('listen.finish')}
            </button>
            <button
              type="button"
              onClick={() => {
                setResult(null)
                setAnswer('')
                play()
                setTimeout(() => input.current?.focus(), 0)
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]"
            >
              <RotateCcw size={13} /> {t('listen.again')}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function Summary({ set, onNew, lang }: { set: ListeningSet; onNew: () => void; lang: LangCode }) {
  const { t } = useTranslation()
  const tried = set.results.filter((r): r is number => r !== null)
  const average = tried.length ? tried.reduce((a, b) => a + b, 0) / tried.length : 0
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
        <p className="text-[13px] text-[var(--muted-foreground)]">{t('listen.done')}</p>
        <p className="mt-1 text-[28px] font-semibold tabular-nums">{percent(average)}</p>
        <p className="text-[12.5px] text-[var(--muted-foreground)]">
          {t('listen.caught', { caught: tried.filter(s => s >= 0.9).length, total: set.items.length })}
        </p>
        <button type="button" onClick={onNew} className="mt-4 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
          {t('listen.newSet')}
        </button>
      </div>
      <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
        {set.items.map((item, i) => (
          <li key={i} className="flex items-start gap-3 px-4 py-2.5 text-[13px]">
            <button type="button" onClick={() => speak(item.text, lang)} aria-label={t('listen.play')} className="mt-0.5 shrink-0 rounded-full p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
              <Play size={13} />
            </button>
            <span className="min-w-0 flex-1">
              <span lang={lang} className="block">{item.text}</span>
              <span className="block text-[12px] text-[var(--muted-foreground)]">{item.translation}</span>
            </span>
            <span className="shrink-0 tabular-nums text-[12px] text-[var(--muted-foreground)]">
              {set.results[i] === null ? '—' : percent(set.results[i] as number)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Listening practice: sets of sentences read aloud by the device's voice. */
function Dictation({ lang }: { lang: LangCode }) {
  const { t, i18n } = useTranslation()
  const [set, setSet] = useState<ListeningSet | null>(null)
  const [index, setIndex] = useState(0)
  const [finished, setFinished] = useState(false)
  const [recent, setRecent] = useState<ListeningSummary[]>([])
  const [focus, setFocus] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [voice, setVoice] = useState(true)

  useEffect(() => {
    getListeningSets(lang).then(data => setRecent(data.sets)).catch(() => undefined)
    const check = () => setVoice(hasVoice(lang))
    check()
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.addEventListener('voiceschanged', check)
      return () => window.speechSynthesis.removeEventListener('voiceschanged', check)
    }
  }, [lang])

  async function start(make: () => Promise<ListeningSet>) {
    setLoading(true)
    setError(null)
    try {
      const fresh = await make()
      const firstOpen = fresh.results.findIndex(r => r === null)
      setSet(fresh)
      setFinished(firstOpen === -1)
      setIndex(firstOpen === -1 ? 0 : firstOpen)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  function leave() {
    setSet(null)
    setFinished(false)
    getListeningSets(lang).then(data => setRecent(data.sets)).catch(() => undefined)
  }

  if (!voice) {
    return <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13.5px] text-[var(--muted-foreground)]">{t('listen.noVoice')}</p>
  }

  if (set) {
    return (
      <div className="flex flex-col gap-3">
        <button type="button" onClick={leave} className="self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
          ← {t('listen.back')}
        </button>
        {finished ? (
          <Summary set={set} lang={lang} onNew={() => void start(() => newListeningSet(lang, focus))} />
        ) : (
          <Sentence
            lang={lang}
            set={set}
            index={index}
            onChecked={score => setSet(s => (s ? { ...s, results: s.results.map((r, i) => (i === index ? Math.max(r ?? 0, score) : r)) } : s))}
            onNext={() => (index + 1 < set.items.length ? setIndex(index + 1) : setFinished(true))}
          />
        )}
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('listen.intro')}</p>
      <form
        onSubmit={event => {
          event.preventDefault()
          void start(() => newListeningSet(lang, focus))
        }}
        className="flex flex-wrap gap-2"
      >
        <input
          value={focus}
          onChange={event => setFocus(event.target.value)}
          maxLength={200}
          placeholder={t('listen.focus')}
          className="min-w-0 flex-1 basis-56 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]"
        />
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-60"
        >
          {loading ? <Loader2 size={14} className="animate-spin" /> : <Headphones size={14} />}
          {loading ? t('listen.writing') : t('listen.newSet')}
        </button>
      </form>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {recent.length > 0 && (
        <section>
          <h2 className="mb-2 text-[13px] font-semibold">{t('listen.recent')}</h2>
          <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
            {recent.map(item => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => void start(() => getListeningSet(lang, item.id))}
                  className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-[13px] hover:bg-[var(--muted)]/40"
                >
                  <span className="min-w-0 flex-1 truncate">
                    {new Date(item.created_at).toLocaleDateString(i18n.language, { month: 'short', day: 'numeric' })}
                    {item.focus && <span className="ml-2 text-[var(--muted-foreground)]">{item.focus}</span>}
                  </span>
                  <span className="shrink-0 text-[12px] tabular-nums text-[var(--muted-foreground)]">
                    {item.best !== null ? percent(item.best) : t('listen.partDone', { done: item.done, total: item.count })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

type ListenMode = 'dictation' | 'shadowing' | 'pairs'
const MODES: ListenMode[] = ['dictation', 'shadowing', 'pairs']

/** The Listen tab: dictation, shadowing and minimal pairs. */
export default function Listening({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<ListenMode>(() => {
    if (typeof window === 'undefined') return 'dictation'
    const asked = new URLSearchParams(window.location.search).get('mode')
    return MODES.includes(asked as ListenMode) ? (asked as ListenMode) : 'dictation'
  })
  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" className="inline-flex self-start rounded-lg bg-[var(--secondary)] p-0.5 text-[12.5px]">
        {MODES.map(item => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={mode === item}
            onClick={() => setMode(item)}
            className={`rounded-md px-3 py-1.5 ${mode === item ? 'bg-[var(--card)] font-medium shadow-sm' : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
          >
            {t(`listen.mode.${item}`)}
          </button>
        ))}
      </div>
      {mode === 'dictation' && <Dictation lang={lang} />}
      {mode === 'shadowing' && <Shadowing key={lang} lang={lang} />}
      {mode === 'pairs' && <SoundPairs lang={lang} />}
    </div>
  )
}
