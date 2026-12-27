'use client'

import { Tooltip } from '@/shared/ui/Tooltip'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, Mic, Square, Volume2 } from 'lucide-react'
import { getSpeechStatus, recognizeSpeech, type LangCode, type SpeechResult, type SpeechStatus, type WordMark } from '../api'
import { canRecord, canSpeak, hasVoice, recordingType, secureAddress, speak, stopSpeaking } from '../lib/speech'

const MAX_MS = 45_000
const round = 'inline-flex shrink-0 items-center justify-center rounded-full text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)] disabled:opacity-50'

let statusRequest: Promise<SpeechStatus | null> | null = null
function speechStatus(): Promise<SpeechStatus | null> {
  statusRequest ??= getSpeechStatus().catch(() => {
    statusRequest = null
    return null
  })
  return statusRequest
}

/** Hear text read aloud by the device's voice; press again right after for a slower take. */
export function SpeakButton({ text, lang, size = 16, className = '' }: { text: string; lang: LangCode; size?: number; className?: string }) {
  const { t } = useTranslation()
  const [playing, setPlaying] = useState(false)
  const [supported, setSupported] = useState(false)
  useEffect(() => {
    // Only known after mount (no speech engine during server rendering).
    const check = () => setSupported(hasVoice(lang))
    check()
    if (!canSpeak()) return
    window.speechSynthesis.addEventListener('voiceschanged', check)
    return () => window.speechSynthesis.removeEventListener('voiceschanged', check)
  }, [lang])
  if (!supported || !text.trim()) return null
  const box = size + 14
  return (
    <Tooltip label={t('speak.listen')} description={t('speak.listenHint')}>
      <button
        type="button"
        aria-label={t('speak.listen')}
        onClick={event => {
          event.stopPropagation()
          if (speak(text, lang, () => setPlaying(false))) setPlaying(true)
        }}
        className={`${round} ${playing ? 'text-[var(--foreground)]' : ''} ${className}`}
        style={{ width: box, height: box }}
      >
        <Volume2 size={size} strokeWidth={1.7} />
      </button>
    </Tooltip>
  )
}

/**
 * Record a short answer and turn it into text on the server (Whisper, offline).
 * With `expected`, the result also marks which written words were said.
 */
export function MicButton({
  lang,
  expected,
  onResult,
  size = 16,
  label,
}: {
  lang: LangCode
  expected?: string
  onResult: (result: SpeechResult) => void
  size?: number
  label?: string
}) {
  const { t } = useTranslation()
  const [state, setState] = useState<'idle' | 'recording' | 'working'>('idle')
  const [message, setMessage] = useState<string | null>(null)
  const [secure, setSecure] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const live = useRef(true)

  useEffect(() => {
    live.current = true
    return () => {
      live.current = false
      if (timer.current) clearTimeout(timer.current)
      recorder.current?.stream.getTracks().forEach(track => track.stop())
    }
  }, [])
  // A lean install leaves speech recognition out (DEEPGLOTTT_SPEECH=0): no microphone then.
  const [installed, setInstalled] = useState(true)
  useEffect(() => {
    let live = true
    void speechStatus().then(status => live && status && setInstalled(status.available))
    return () => {
      live = false
    }
  }, [])

  async function start() {
    setMessage(null)
    if (!canRecord()) {
      const status = await speechStatus()
      const address = secureAddress(status?.secure_url)
      setSecure(address)
      setMessage(t('speak.needsSecure'))
      return
    }
    void speechStatus() // starts loading the speech model while you talk
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
    } catch {
      setMessage(t('speak.micBlocked'))
      return
    }
    if (!live.current) return stream.getTracks().forEach(track => track.stop()) // left while asking
    stopSpeaking()
    const type = recordingType()
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
    const chunks: Blob[] = []
    rec.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
    rec.onstop = async () => {
      stream.getTracks().forEach(track => track.stop())
      if (timer.current) clearTimeout(timer.current)
      if (!live.current) return
      setState('working')
      try {
        const result = await recognizeSpeech(lang, new Blob(chunks, { type: rec.mimeType || type || 'audio/webm' }), expected)
        if (!result.text) setMessage(t('speak.nothingHeard'))
        onResult(result)
      } catch (err) {
        setMessage(err instanceof Error ? err.message : String(err))
      } finally {
        setState('idle')
      }
    }
    recorder.current = rec
    rec.start()
    setState('recording')
    timer.current = setTimeout(() => { if (rec.state === 'recording') rec.stop() }, MAX_MS)
  }

  function stop() {
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }

  const box = size + 16
  if (!installed) return null

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <Tooltip label={state === 'recording' ? t('speak.stop') : label ?? t('speak.record')}>
        <button
          type="button"
          aria-label={state === 'recording' ? t('speak.stop') : label ?? t('speak.record')}
          disabled={state === 'working'}
          onClick={event => {
            event.stopPropagation()
            if (state === 'recording') stop()
            else void start()
          }}
          className={`${round} ${state === 'recording' ? 'animate-pulse bg-[#e0525a] text-white hover:bg-[#e0525a] hover:text-white' : ''}`}
          style={{ width: box, height: box }}
        >
          {state === 'working' ? <Loader2 size={size} className="animate-spin" /> : state === 'recording' ? <Square size={size - 4} fill="currentColor" /> : <Mic size={size} strokeWidth={1.7} />}
        </button>
      </Tooltip>
      {state === 'recording' && <span className="text-[12px] text-[#e0525a]">{t('speak.listening')}</span>}
      {state === 'working' && <span className="text-[12px] text-[var(--muted-foreground)]">{t('speak.working')}</span>}
      {message && state === 'idle' && (
        <span role="status" className="text-[12px] text-[var(--muted-foreground)]">
          {message}
          {secure && (
            <>
              {' '}
              <a href={secure} className="underline hover:text-[var(--foreground)]">{t('speak.openSecure')}</a>
            </>
          )}
        </span>
      )}
    </span>
  )
}

export const MARK_STYLE: Record<WordMark, string> = {
  ok: 'text-[var(--dt-good)]',
  close: 'text-[var(--dt-warn)]',
  missed: 'text-[#e0525a] underline decoration-wavy decoration-1 underline-offset-4',
}

/** How a read-aloud went: each written word coloured by whether it was heard. */
export function ReadAloudResult({ lang, result }: { lang: LangCode; result: SpeechResult }) {
  const { t } = useTranslation()
  const comparison = result.comparison
  if (!comparison || !comparison.words.length) return null
  const spaced = lang !== 'ja'
  const percent = Math.round(comparison.score * 100)
  return (
    <div className="mt-2 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-3.5 py-2.5 text-[13px]">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{percent >= 90 ? t('speak.great') : percent >= 60 ? t('speak.good') : t('speak.tryAgain')}</span>
        <span className="text-[12px] text-[var(--muted-foreground)]">{t('speak.score', { percent })}</span>
      </div>
      <p lang={lang} className="mt-1 leading-relaxed">
        {comparison.words.map((word, i) => (
          <span key={i} className={MARK_STYLE[word.mark]}>
            {word.text}
            {spaced ? ' ' : ''}
          </span>
        ))}
      </p>
      <p className="mt-1 text-[12px] text-[var(--muted-foreground)]">
        {t('speak.heard')}: <span lang={lang}>{result.text || '—'}</span>
      </p>
    </div>
  )
}
