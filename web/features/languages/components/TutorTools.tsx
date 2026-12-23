'use client'

import dynamic from 'next/dynamic'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Lightbulb, PenLine, RefreshCw } from 'lucide-react'
import { checkSentence, explainWord, type SentenceFeedback, type Word } from '../api'
import { useTutorOff } from './AiTutor'
import KeyboardButton from './KeyboardButton'

// The markdown renderer is only needed once an explanation is shown.
const MarkdownRenderer = dynamic(() => import('@/components/common/MarkdownRenderer'))

function SourceBadge({ source }: { source: string | null }) {
  const { t } = useTranslation()
  if (!source) return null
  return (
    <span className="rounded bg-[var(--muted)] px-1.5 py-px text-[10.5px] font-medium text-[var(--muted-foreground)]">
      {source === 'claude' ? t('tutor.byClaude') : t('tutor.byLocal')}
    </span>
  )
}

/** "Explain" and "Practice" for one word, shown on the answer side of a card. */
export default function TutorTools({ word }: { word: Word }) {
  const { t } = useTranslation()
  const [explanation, setExplanation] = useState('')
  const [source, setSource] = useState<string | null>(null)
  const [explaining, setExplaining] = useState(false)
  const tutorOff = useTutorOff()
  const [practising, setPractising] = useState(false)
  const [sentence, setSentence] = useState('')
  const [checking, setChecking] = useState(false)
  const [feedback, setFeedback] = useState<SentenceFeedback | null>(null)
  const [error, setError] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)

  async function explain(regenerate = false) {
    controller.current?.abort()
    controller.current = new AbortController()
    setExplaining(true)
    setError(null)
    setExplanation('')
    try {
      const result = await explainWord(word.lang, word.id, setExplanation, { regenerate, signal: controller.current.signal })
      setSource(result.source ?? (result.cached ? 'local' : null))
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) setError(err instanceof Error ? err.message : String(err))
    } finally {
      setExplaining(false)
    }
  }

  async function check() {
    if (!sentence.trim()) return
    setChecking(true)
    setError(null)
    try {
      setFeedback(await checkSentence(word.lang, word.id, sentence.trim()))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChecking(false)
    }
  }

  if (tutorOff) return null // the learner chose no AI: no tutor buttons on the card

  const button = 'inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)] disabled:opacity-50'

  return (
    <div className="flex flex-col gap-3" onClick={event => event.stopPropagation()}>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={explaining} onClick={() => void explain()}>
          <Lightbulb size={14} /> {explaining ? t('tutor.explaining') : t('tutor.explain')}
        </button>
        {word.pos !== 'kana' && (
          <button type="button" className={button} onClick={() => setPractising(p => !p)} aria-expanded={practising}>
            <PenLine size={14} /> {t('tutor.practice')}
          </button>
        )}
      </div>

      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}

      {(explanation || explaining) && (
        <div className="rounded-xl border border-[var(--border)] px-4 py-3">
          <div className="mb-1 flex items-center justify-between gap-2">
            <SourceBadge source={source} />
            {!explaining && explanation && (
              <button type="button" onClick={() => void explain(true)} className="inline-flex items-center gap-1 text-[11.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
                <RefreshCw size={11} /> {t('tutor.again')}
              </button>
            )}
          </div>
          {explanation ? (
            <MarkdownRenderer content={explanation} className="text-[13.5px] leading-relaxed" />
          ) : (
            <p className="animate-pulse text-[12.5px] text-[var(--muted-foreground)]">{t('tutor.thinking')}</p>
          )}
        </div>
      )}

      {practising && (
        <div className="flex flex-col gap-2 rounded-xl border border-[var(--border)] px-4 py-3">
          <label className="text-[12.5px] text-[var(--muted-foreground)]" htmlFor={`practice-${word.id}`}>
            {t('tutor.practicePrompt', { word: word.word })}
          </label>
          <textarea
            id={`practice-${word.id}`}
            lang={word.lang}
            rows={2}
            maxLength={500}
            value={sentence}
            onChange={e => setSentence(e.target.value)}
            onKeyDown={e => {
              e.stopPropagation()
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) void check()
            }}
            className="w-full resize-y rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[14px] outline-none focus:border-[var(--primary)]"
          />
          <div className="flex items-center justify-between">
            <KeyboardButton />
            <button type="button" disabled={checking || !sentence.trim()} onClick={() => void check()} className="rounded-lg bg-[var(--primary)] px-4 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50">
              {checking ? t('tutor.checking') : t('tutor.check')}
            </button>
          </div>
          {feedback && (
            <div className="flex flex-col gap-2 border-t border-[var(--border)] pt-2 text-[13px]">
              <p className={feedback.correct ? 'font-medium text-[var(--dt-good)]' : 'font-medium text-[var(--dt-warn)]'}>
                {feedback.correct ? t('tutor.correct') : t('tutor.corrected')}
              </p>
              {!feedback.correct && <p lang={word.lang} className="text-[14px] text-[var(--foreground)]">{feedback.corrected}</p>}
              {feedback.issues.map((issue, index) => (
                <div key={index} className="rounded-lg bg-[var(--secondary)] px-3 py-2">
                  <p>
                    <span className="mr-1.5 rounded bg-[var(--muted)] px-1.5 py-px text-[10.5px] uppercase tracking-wide text-[var(--muted-foreground)]">{t(`mistake.${issue.type}`)}</span>
                    <span className="text-[#e0525a] line-through">{issue.wrong}</span> → <span className="text-[var(--dt-good)]">{issue.right}</span>
                  </p>
                  <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">{issue.why}</p>
                  {issue.interference && (
                    <p className="mt-0.5 text-[12px] text-[var(--dt-warn)]">
                      {t('tutor.interference', { lang: issue.interference })}
                    </p>
                  )}
                </div>
              ))}
              {feedback.note && <p className="text-[12.5px] text-[var(--muted-foreground)]">{feedback.note}</p>}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
