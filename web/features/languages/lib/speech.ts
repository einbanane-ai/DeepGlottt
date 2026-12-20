import type { LangCode } from '../api'

/** Read-aloud with the device's own voices (offline on macOS, iOS and Android). */

const LOCALE: Record<LangCode, string> = { de: 'de-DE', fr: 'fr-FR', pl: 'pl-PL', ja: 'ja-JP', nl: 'nl-NL' }
const SLOW_WINDOW_MS = 4000

let last: { text: string; endedAt: number } | null = null

export function canSpeak(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
}

// Apple's character voices (Eddy, Flo, Grandma, …, built on the old Eloquence engine) and its
// novelty voices sound robotic on purpose; they come with every macOS and iOS language.
const ROBOTIC = /^(eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley|albert|bad news|bahh|bells|boing|bubbles|cellos|good news|jester|organ|superstar|trinoids|whisper|wobble|zarvox|fred|junior|kathy|ralph)\b/i

/** How natural a voice sounds: downloaded premium/enhanced and neural voices first,
 *  Apple's character voices last. */
function quality(v: SpeechSynthesisVoice): number {
  const id = `${v.name} ${v.voiceURI}`.toLowerCase()
  if (ROBOTIC.test(v.name) || id.includes('eloquence') || id.includes('speech.synthesis.voice')) return -10
  if (id.includes('premium')) return 6
  if (id.includes('enhanced') || id.includes('siri')) return 5
  if (id.includes('natural') || id.includes('neural')) return 4
  return 0
}

/** The best voice for a language: the most natural one, then an on-device voice for the exact locale. */
export function pickVoice(voices: SpeechSynthesisVoice[], lang: LangCode): SpeechSynthesisVoice | undefined {
  const locale = LOCALE[lang].toLowerCase()
  const matching = voices.filter(v => v.lang.toLowerCase().replace('_', '-').startsWith(lang))
  const score = (v: SpeechSynthesisVoice) =>
    quality(v) + (v.lang.toLowerCase().replace('_', '-') === locale ? 2 : 0) + (v.localService ? 1 : 0) + (v.default ? 0.5 : 0)
  return matching.sort((a, b) => score(b) - score(a))[0]
}

export function hasVoice(lang: LangCode): boolean {
  if (!canSpeak()) return false
  const voices = window.speechSynthesis.getVoices()
  // Voices load lazily; assume one exists until the list says otherwise.
  return voices.length === 0 || Boolean(pickVoice(voices, lang))
}

/** Speak text. Asking again for the same text right after it finished plays it slowly. */
export function speak(text: string, lang: LangCode, onEnd?: () => void): boolean {
  if (!canSpeak() || !text.trim()) return false
  const synth = window.speechSynthesis
  synth.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = LOCALE[lang]
  const voice = pickVoice(synth.getVoices(), lang)
  if (voice) utterance.voice = voice
  const again = last && last.text === text && Date.now() - last.endedAt < SLOW_WINDOW_MS
  utterance.rate = again ? 0.65 : 0.95
  const done = () => {
    last = { text, endedAt: again ? 0 : Date.now() }
    onEnd?.()
  }
  utterance.onend = done
  utterance.onerror = () => onEnd?.()
  synth.speak(utterance)
  return true
}

/** Speak in any locale (a meaning in the interface language, for hands-free review). */
export function speakIn(text: string, locale: string, onEnd?: () => void, rate = 0.95): boolean {
  if (!canSpeak() || !text.trim()) return false
  const synth = window.speechSynthesis
  synth.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = locale
  const prefix = locale.toLowerCase().split('-')[0]
  const voices = synth.getVoices().filter(v => v.lang.toLowerCase().replace('_', '-').startsWith(prefix))
  const voice = voices.sort((a, b) => quality(b) + (b.localService ? 1 : 0) - quality(a) - (a.localService ? 1 : 0))[0]
  if (voice) utterance.voice = voice
  utterance.rate = rate
  utterance.onend = () => onEnd?.()
  utterance.onerror = () => onEnd?.()
  synth.speak(utterance)
  return true
}

/** speak(), as a promise that settles when the voice is done (or at once without a voice). */
export function say(text: string, lang: LangCode): Promise<void> {
  return new Promise(resolve => {
    if (!speak(text, lang, () => resolve())) resolve()
  })
}

export function sayIn(text: string, locale: string): Promise<void> {
  return new Promise(resolve => {
    if (!speakIn(text, locale, () => resolve())) resolve()
  })
}

/**
 * Record one short utterance: starts at once, stops after `silenceMs` of quiet once speech was
 * heard, or at `maxMs`. Resolves null when nothing louder than the room was heard (no upload).
 */
export async function recordUtterance(
  stream: MediaStream,
  { maxMs = 4000, silenceMs = 700, waitMs = 3500, signal }: { maxMs?: number; silenceMs?: number; waitMs?: number; signal?: AbortSignal } = {},
): Promise<Blob | null> {
  const type = recordingType()
  const recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
  const chunks: Blob[] = []
  recorder.ondataavailable = event => {
    if (event.data.size) chunks.push(event.data)
  }
  const context = new AudioContext()
  const analyser = context.createAnalyser()
  analyser.fftSize = 1024
  context.createMediaStreamSource(stream).connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  const started = Date.now()
  let heard = false
  let quietSince = 0
  let floor = 0.01
  const done = new Promise<void>(resolve => {
    recorder.onstop = () => resolve()
  })
  recorder.start()
  await new Promise<void>(resolve => {
    const tick = () => {
      if (signal?.aborted) return resolve()
      analyser.getFloatTimeDomainData(samples)
      let sum = 0
      for (const value of samples) sum += value * value
      const level = Math.sqrt(sum / samples.length)
      const now = Date.now()
      // The first 300 ms set the room's noise floor.
      if (now - started < 300) floor = Math.max(floor, level * 1.5)
      else if (level > Math.max(0.02, floor * 2.5)) {
        heard = true
        quietSince = 0
      } else if (heard) {
        quietSince ||= now
        if (now - quietSince >= silenceMs) return resolve()
      }
      if (now - started >= maxMs || (!heard && now - started >= waitMs)) return resolve()
      window.setTimeout(tick, 50)
    }
    tick()
  })
  recorder.stop()
  await done
  void context.close()
  if (!heard || signal?.aborted) return null
  return new Blob(chunks, { type: recorder.mimeType || type || 'audio/webm' })
}

export function stopSpeaking(): void {
  if (canSpeak()) window.speechSynthesis.cancel()
}

/** The recording format this browser supports, for the server's decoder. */
export function recordingType(): string | undefined {
  if (typeof MediaRecorder === 'undefined') return undefined
  return ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'].find(type => MediaRecorder.isTypeSupported(type))
}

export function canRecord(): boolean {
  return typeof window !== 'undefined' && window.isSecureContext && Boolean(navigator.mediaDevices?.getUserMedia) && typeof MediaRecorder !== 'undefined'
}

/** Microphones only work over https: the same page at the server's secure address. */
export function secureAddress(base: string | null | undefined): string | null {
  if (typeof window === 'undefined' || !base) return null
  const { pathname, search } = window.location
  return `${base.replace(/\/$/, '')}${pathname}${search}`
}
