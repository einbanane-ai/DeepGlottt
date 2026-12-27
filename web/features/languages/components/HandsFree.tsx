'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Ear, Loader2, Mic, Pause, Play, Square, Volume2 } from 'lucide-react'
import { LANGUAGE_ACCENT, recognizeCommand, type LangCode, type QueueCard, type Rating, type VoiceCommand } from '../api'
import { canRecord, recordUtterance, say, sayIn, stopSpeaking } from '../lib/speech'

const COMMAND_RATING: Partial<Record<VoiceCommand, Rating>> = { again: 1, hard: 2, good: 3, easy: 4 }
const PAUSES = [2, 3, 5]

type Phase = 'word' | 'wait' | 'answer' | 'listen' | 'thinking' | 'paused'

/** What the voice says for the front: the kana reading in Japanese, which a voice can't misread. */
export function frontSpeech(card: Pick<QueueCard, 'word' | 'reading' | 'lang'>): string {
  return card.lang === 'ja' && card.reading ? card.reading : card.word
}

/** The answer as said aloud: the first meaning, without notes in brackets. */
export function answerSpeech(card: Pick<QueueCard, 'glosses'>): string {
  const first = card.glosses?.[0]?.text ?? ''
  return first.replace(/\s*\([^)]*\)/g, '').split(/;/)[0].trim()
}

/** Comma-separated command words from the interface language ("good, okay") as lists. */
export function commandWords(translate: (key: string) => string): Record<VoiceCommand, string[]> {
  const commands: VoiceCommand[] = ['again', 'hard', 'good', 'easy', 'repeat', 'stop']
  return Object.fromEntries(
    commands.map(command => [command, translate(`handsfree.words.${command}`).split(',').map(word => word.trim()).filter(Boolean)]),
  ) as Record<VoiceCommand, string[]>
}

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>(resolve => {
    const timer = window.setTimeout(resolve, ms)
    signal.addEventListener('abort', () => {
      window.clearTimeout(timer)
      resolve()
    })
  })

/**
 * Review with eyes and hands free: the word is said, then after a pause its meaning, then the
 * learner says "again", "hard", "good" or "easy" (in the interface language), or "repeat"/"stop".
 */
export default function HandsFree({
  lang,
  card,
  remaining,
  turn,
  onRate,
  onStop,
}: {
  lang: LangCode
  card: QueueCard
  remaining: number
  /** Grades given so far: a requeued card keeps its id, so the round restarts on this. */
  turn: number
  onRate: (rating: Rating) => Promise<void> | void
  onStop: () => void
}) {
  const { t, i18n } = useTranslation()
  const [phase, setPhase] = useState<Phase>('word')
  const [pause, setPause] = useState(3)
  const [heard, setHeard] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [round, setRound] = useState(0) // bumps to replay the current card
  const stream = useRef<MediaStream | null>(null)
  const [micReady, setMicReady] = useState<boolean | null>(() => (canRecord() ? null : false))
  const words = useMemo(() => commandWords(t), [t])
  const meaningLocale = 'en-US' // meanings are written in English

  // The microphone is opened once for the whole session; the screen is kept awake.
  useEffect(() => {
    let live = true
    let lock: { release: () => Promise<void> } | null = null
    const wake = (navigator as Navigator & { wakeLock?: { request: (type: 'screen') => Promise<{ release: () => Promise<void> }> } }).wakeLock
    wake?.request('screen').then(l => {
      if (live) lock = l
      else void l.release().catch(() => undefined)
    }).catch(() => undefined)
    if (canRecord()) {
      navigator.mediaDevices
        .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
        .then(media => {
          if (!live) return media.getTracks().forEach(track => track.stop()) // closed while asking
          stream.current = media
          setMicReady(true)
        })
        .catch(() => live && setMicReady(false))
    }
    return () => {
      live = false
      stopSpeaking()
      stream.current?.getTracks().forEach(track => track.stop())
      void lock?.release().catch(() => undefined)
    }
  }, [])

  useEffect(() => {
    if (micReady === null || phase === 'paused') return
    const controller = new AbortController()
    const { signal } = controller
    async function run() {
      setHeard(null)
      setError(null)
      setPhase('word')
      await say(frontSpeech(card), lang)
      if (signal.aborted) return
      setPhase('wait')
      await sleep(pause * 1000, signal)
      if (signal.aborted) return
      setPhase('answer')
      await sayIn(answerSpeech(card), meaningLocale)
      if (signal.aborted || !micReady || !stream.current) {
        // No microphone: grade with the buttons.
        if (!signal.aborted) setPhase('listen')
        return
      }
      let misses = 0
      while (!signal.aborted) {
        setPhase('listen')
        const blob = await recordUtterance(stream.current, { signal })
        if (signal.aborted) return
        let command: VoiceCommand | null = null
        if (blob) {
          setPhase('thinking')
          try {
            const result = await recognizeCommand(blob, i18n.language, words)
            setHeard(result.text)
            command = result.command
          } catch (err) {
            setError(err instanceof Error ? err.message : String(err))
            setPhase('paused')
            return
          }
        }
        if (signal.aborted) return
        if (command === 'stop') return onStop()
        if (command === 'repeat') return setRound(r => r + 1)
        const rating = command ? COMMAND_RATING[command] : undefined
        if (rating) return void onRate(rating)
        misses += 1
        if (misses >= 2) {
          setPhase('paused') // nothing understood twice: wait for a tap
          return
        }
        await sayIn(t('handsfree.prompt'), i18n.language)
      }
    }
    void run()
    return () => {
      controller.abort()
      stopSpeaking()
    }
    // A new card, a replay or resuming starts the round again.
  }, [card.id, turn, round, micReady, phase === 'paused']) // eslint-disable-line react-hooks/exhaustive-deps

  const accent = LANGUAGE_ACCENT[lang]
  const status: Record<Phase, string> = {
    word: t('handsfree.saying'),
    wait: t('handsfree.thinkOfIt'),
    answer: t('handsfree.answer'),
    listen: micReady ? t('handsfree.listening') : t('handsfree.tap'),
    thinking: t('handsfree.understanding'),
    paused: t('handsfree.paused'),
  }
  const showAnswer = phase === 'answer' || phase === 'listen' || phase === 'thinking' || phase === 'paused'

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{t('languages.remaining', { count: remaining })}</span>
        <label className="flex items-center gap-1.5">
          {t('handsfree.pause')}
          <select value={pause} onChange={event => setPause(Number(event.target.value))} className="rounded border border-[var(--border)] bg-[var(--background)] px-1 py-0.5">
            {PAUSES.map(seconds => (
              <option key={seconds} value={seconds}>{t('handsfree.seconds', { n: seconds })}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="flex min-h-[340px] flex-col items-center justify-center gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] px-6 py-10 text-center" style={{ borderTop: `3px solid ${accent}` }}>
        <p lang={lang} className="text-[40px] font-semibold leading-tight">{card.word}</p>
        {lang === 'ja' && card.reading && card.reading !== card.word && <p lang={lang} className="text-[15px] text-[var(--muted-foreground)]">{card.reading}</p>}
        <p className={`min-h-[24px] text-[16px] ${showAnswer ? '' : 'invisible'}`}>{answerSpeech(card)}</p>
        <p role="status" className="mt-2 inline-flex items-center gap-2 text-[13px] text-[var(--muted-foreground)]">
          {phase === 'listen' && micReady ? <Mic size={15} className="animate-pulse text-[#e0525a]" /> : phase === 'thinking' ? <Loader2 size={15} className="animate-spin" /> : phase === 'paused' ? <Pause size={15} /> : phase === 'wait' ? <Ear size={15} /> : <Volume2 size={15} />}
          {status[phase]}
        </p>
        {heard !== null && <p className="text-[12px] text-[var(--muted-foreground)]">{t('handsfree.heard', { text: heard || '…' })}</p>}
        {error && <p role="alert" className="text-[12px] text-[var(--destructive)]">{error}</p>}
        {micReady === false && <p className="max-w-[420px] text-[12px] text-[var(--muted-foreground)]">{t('handsfree.noMic')}</p>}
      </div>
      <div className="grid grid-cols-4 gap-2">
        {([1, 2, 3, 4] as Rating[]).map(rating => (
          <button key={rating} type="button" onClick={() => void onRate(rating)} className="rounded-lg border border-[var(--border)] py-2.5 text-[13px] hover:bg-[var(--muted)]">
            {t(['', 'Again', 'Hard', 'Good', 'Easy'][rating])}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px]">
        <span className="text-[var(--muted-foreground)]">{t('handsfree.say', { words: Object.values(words).map(list => list[0]).filter(Boolean).join(' · ') })}</span>
        <div className="flex gap-2">
          {phase === 'paused' ? (
            <button type="button" onClick={() => setPhase('word')} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)]">
              <Play size={13} /> {t('handsfree.resume')}
            </button>
          ) : (
            <button type="button" onClick={() => setPhase('paused')} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)]">
              <Pause size={13} /> {t('handsfree.pauseNow')}
            </button>
          )}
          <button type="button" onClick={onStop} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 hover:bg-[var(--muted)]">
            <Square size={12} /> {t('handsfree.stop')}
          </button>
        </div>
      </div>
    </div>
  )
}
