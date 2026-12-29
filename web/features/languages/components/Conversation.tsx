'use client'

import { shouldSubmitOnEnter } from '@/lib/composer-keyboard'
import { browserStorage } from '@/shared/storage'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Send, RotateCcw } from 'lucide-react'
import { useSearchParams } from 'next/navigation'
import { MicButton, SpeakButton } from './Speak'
import { converse, getPersonas, LANGUAGE_ACCENT, TOPICS, type LangCode, type Persona, type SentenceIssue } from '../api'
import { lessonTopic } from '../lib/tabs'
import { useLessons } from '../lib/useCurrentLesson'
import { TutorOffNote } from './AiTutor'
import KeyboardButton from './KeyboardButton'

interface Message {
  role: 'user' | 'tutor'
  content: string
  translation?: string
  romaji?: string | null
  source?: string
  corrections?: SentenceIssue[]
  corrected?: string | null
}

const storageKey = (lang: LangCode) => `deepglottt.talk.${lang}`
const CORRECTIONS_KEY = 'deepglottt.talk.corrections'

/** On by default; off makes Talk just a conversation (kept per device). */
function useCorrections(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(() => {
    try {
      return browserStorage.readRaw('local', CORRECTIONS_KEY) !== 'off'
    } catch {
      return true
    }
  })
  function set(value: boolean) {
    setOn(value)
    try {
      browserStorage.writeRaw('local', CORRECTIONS_KEY, value ? 'on' : 'off')
    } catch {
      /* private mode: keep it for this visit */
    }
  }
  return [on, set]
}

function CorrectionsToggle({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  const { t } = useTranslation()
  return (
    <label className="inline-flex cursor-pointer items-center gap-1.5 text-[12px] text-[var(--muted-foreground)]">
      <input type="checkbox" checked={on} onChange={e => onChange(e.target.checked)} className="h-3.5 w-3.5" />
      {t('talk.corrections')}
    </label>
  )
}

function load(lang: LangCode): { topic: string | null; messages: Message[] } {
  try {
    const raw = browserStorage.readRaw('session', storageKey(lang))
    if (raw) return JSON.parse(raw)
  } catch {
    /* private mode or bad data: start fresh */
  }
  return { topic: null, messages: [] }
}

/** Conversation practice: the tutor talks at your level and corrects each message you write. */
export default function Conversation({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [topic, setTopic] = useState<string | null>(() => load(lang).topic)
  const [messages, setMessages] = useState<Message[]>(() => load(lang).messages)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState<Set<number>>(new Set())
  const end = useRef<HTMLDivElement>(null)
  const accent = LANGUAGE_ACCENT[lang]
  const [personas, setPersonas] = useState<Persona[]>([])
  const linked = useSearchParams()?.get('topic') || null
  const persona = personas.find(p => p.id === topic)
  const book = useLessons(lang)
  const lessonTitle = book?.lessons.find(l => lessonTopic(l.id) === topic)?.title
  const [corrections, setCorrections] = useCorrections()

  useEffect(() => {
    getPersonas(lang).then(data => setPersonas(data.personas)).catch(() => undefined)
  }, [lang])

  useEffect(() => {
    browserStorage.writeRaw('session', storageKey(lang), JSON.stringify({ topic, messages }))
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [lang, topic, messages])

  // Counts conversations and turns: an answer to one that was left behind is dropped.
  const run = useRef(0)

  async function send(history: Message[], chosen: string) {
    const mine = ++run.current
    setSending(true)
    setError(null)
    try {
      const turn = await converse(lang, chosen, history.map(({ role, content }) => ({ role, content })), corrections)
      if (mine !== run.current) return
      setMessages(() => {
        const next = [...history]
        const lastUser = next.map(m => m.role).lastIndexOf('user')
        if (lastUser >= 0 && turn.corrections.length) next[lastUser] = { ...next[lastUser], corrections: turn.corrections, corrected: turn.corrected }
        return [...next, { role: 'tutor', content: turn.reply, translation: turn.translation, romaji: turn.romaji, source: turn.source }]
      })
    } catch (err) {
      if (mine === run.current) setError(err instanceof Error ? err.message : String(err))
    } finally {
      if (mine === run.current) setSending(false)
    }
  }

  function start(chosen: string) {
    setTopic(chosen)
    setMessages([])
    setShown(new Set())
    void send([], chosen)
  }

  // A plan link (…?tab=talk&topic=<topic or persona>) starts that conversation unless it's already open.
  const started = useRef(false)
  useEffect(() => {
    if (!linked || started.current) return
    started.current = true
    if (linked !== topic) start(linked)
    // Only on arrival from the link.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [linked])

  function submit() {
    const text = draft.trim()
    if (!text || !topic || sending) return
    const history: Message[] = [...messages, { role: 'user', content: text }]
    setMessages(history)
    setDraft('')
    void send(history, topic)
  }

  if (!topic) {
    return (
      <div className="flex flex-col gap-3">
        <TutorOffNote />
        <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('talk.pickTopic')}</p>
        <div className="flex flex-col gap-0.5">
          <CorrectionsToggle on={corrections} onChange={setCorrections} />
          {!corrections && <span className="text-[12px] text-[var(--muted-foreground)]">{t('talk.correctionsOff')}</span>}
        </div>
        <div className="flex flex-wrap gap-2">
          {book?.current && (
            <button type="button" onClick={() => start(lessonTopic(book.current!.id))} className="rounded-full border border-[var(--primary)] px-3.5 py-1.5 text-[13px] font-medium text-[var(--primary)] hover:bg-[var(--muted)]">
              {t('lesson.about', { title: book.current.title })}
            </button>
          )}
          {TOPICS.map(name => (
            <button key={name} type="button" onClick={() => start(name)} className="rounded-full border border-[var(--border)] px-3.5 py-1.5 text-[13px] hover:bg-[var(--muted)]">
              {t(`talk.topic.${name}`)}
            </button>
          ))}
        </div>
        {personas.length > 0 && (
          <>
            <p className="mt-2 text-[13.5px] text-[var(--muted-foreground)]">{t('talk.rolePlay')}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {personas.map(p => (
                <button key={p.id} type="button" onClick={() => start(p.id)} className="flex flex-col items-start gap-0.5 rounded-xl border border-[var(--border)] px-3.5 py-2.5 text-left hover:bg-[var(--muted)]">
                  <span className="text-[13.5px] font-medium">{p.name} <span className="font-normal text-[var(--muted-foreground)]">· {p.role}</span></span>
                  <span className="text-[12px] text-[var(--muted-foreground)]">{p.scene}</span>
                </button>
              ))}
            </div>
          </>
        )}
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <TutorOffNote />
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{persona ? `${persona.name} · ${persona.role}` : (TOPICS as readonly string[]).includes(topic) ? t(`talk.topic.${topic}`) : lessonTitle ?? ''}</span>
        <span className="ml-auto mr-4"><CorrectionsToggle on={corrections} onChange={setCorrections} /></span>
        <button type="button" onClick={() => { run.current += 1; setSending(false); setError(null); setTopic(null); setMessages([]) }} className="inline-flex items-center gap-1 hover:text-[var(--foreground)]">
          <RotateCcw size={12} /> {t('talk.new')}
        </button>
      </div>
      <div className="flex min-h-[320px] flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4" aria-live="polite">
        {messages.map((message, index) =>
          message.role === 'tutor' ? (
            <div key={index} className="max-w-[85%] self-start">
              <div className="rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-[14.5px] leading-relaxed text-[var(--foreground)]" style={{ background: `${accent}1f` }}>
                <p lang={lang}>{message.content}</p>
                {message.romaji && shown.has(index) && <p className="mt-1 text-[12.5px] italic text-[var(--muted-foreground)]">{message.romaji}</p>}
                {message.translation && shown.has(index) && <p className="mt-1 text-[12.5px] text-[var(--muted-foreground)]">{message.translation}</p>}
              </div>
              <div className="mt-1 flex items-center gap-2 pl-1 text-[11px] text-[var(--muted-foreground)]">
                <SpeakButton text={message.content} lang={lang} size={13} className="-ml-1.5" />
                {message.translation && (
                  <button type="button" className="hover:text-[var(--foreground)]" onClick={() => setShown(s => { const n = new Set(s); if (n.has(index)) n.delete(index); else n.add(index); return n })}>
                    {shown.has(index) ? t('talk.hideTranslation') : t('talk.showTranslation')}
                  </button>
                )}
                {message.source && <span>· {message.source === 'claude' ? t('tutor.byClaude') : t('tutor.byLocal')}</span>}
              </div>
            </div>
          ) : (
            <div key={index} className="max-w-[85%] self-end">
              <div className="rounded-2xl rounded-tr-sm bg-[var(--muted)] px-3.5 py-2.5 text-[14.5px] text-[var(--foreground)]">
                <p lang={lang}>{message.content}</p>
              </div>
              {message.corrections?.length ? (
                <div className="mt-1.5 rounded-lg border border-[#d4882c55] bg-[#d4882c0f] px-3 py-2 text-[12.5px]">
                  {message.corrected && <p lang={lang} className="font-medium text-[var(--dt-good)]">{message.corrected}</p>}
                  {message.corrections.map((issue, i) => (
                    <p key={i} className="mt-0.5 text-[var(--muted-foreground)]">
                      <span className="text-[#e0525a] line-through">{issue.wrong}</span> → <span className="text-[var(--dt-good)]">{issue.right}</span>: {issue.why}
                      {issue.interference && <span className="text-[var(--dt-warn)]"> · {t('tutor.interference', { lang: issue.interference })}</span>}
                    </p>
                  ))}
                </div>
              ) : null}
            </div>
          ),
        )}
        {sending && <p className="animate-pulse self-start text-[12.5px] text-[var(--muted-foreground)]">{t('tutor.thinking')}</p>}
        {error && (
          <p role="alert" className="text-[12.5px] text-[var(--destructive)]">
            {error}{' '}
            <button type="button" className="underline" onClick={() => void send(messages, topic)}>{t('Retry')}</button>
          </p>
        )}
        <div ref={end} />
      </div>
      <div className="flex items-end gap-2">
        <textarea
          lang={lang}
          rows={2}
          value={draft}
          maxLength={1000}
          placeholder={t('talk.placeholder')}
          onChange={e => setDraft(e.target.value)}
          onKeyDown={e => {
            e.stopPropagation()
            if (shouldSubmitOnEnter(e)) {
              e.preventDefault()
              submit()
            }
          }}
          className="min-w-0 flex-1 resize-none rounded-xl border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[14px] outline-none focus:border-[var(--primary)]"
        />
        <KeyboardButton />
        <MicButton lang={lang} size={17} label={t('speak.dictate')} onResult={result => { if (result.text) setDraft(d => (d.trim() ? `${d.trim()} ${result.text}` : result.text)) }} />
        <button type="button" aria-label={t('talk.send')} disabled={sending || !draft.trim()} onClick={submit} className="rounded-xl bg-[var(--primary)] p-3 text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50">
          <Send size={16} />
        </button>
      </div>
    </div>
  )
}
