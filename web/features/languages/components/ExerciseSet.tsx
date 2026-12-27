'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { CheckResult, Exercise, LangCode } from '../api'
import KeyboardButton from './KeyboardButton'

const card = 'rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4'
const small = 'rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)] disabled:opacity-50'
const primary = 'rounded-lg bg-[var(--primary)] px-4 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'

/** Choice, fill-in and self-marked translation exercises, checked by the caller's onCheck. */
export default function ExerciseSet({ exercises, onCheck, onProgress, title, lang }: {
  exercises: Exercise[]
  onCheck: (answers: { index: number; answer?: string; self?: boolean }[]) => Promise<CheckResult>
  onProgress?: (result: CheckResult) => void
  title?: string
  /** The language of the answers. */
  lang?: LangCode
}) {
  const { t } = useTranslation()
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [selfMarks, setSelfMarks] = useState<Record<number, boolean>>({})
  const [revealed, setRevealed] = useState<Set<number>>(new Set())
  const [result, setResult] = useState<CheckResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function check() {
    setBusy(true)
    setError(null)
    try {
      const outcome = await onCheck(
        exercises.map((e, index) => (e.type === 'translate' ? { index, self: Boolean(selfMarks[index]) } : { index, answer: answers[index] ?? '' })),
      )
      setResult(outcome)
      onProgress?.(outcome)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (!exercises.length) return null
  return (
    <section className={card}>
      <h2 className="mb-3 text-[14px] font-semibold">{title ?? t('course.exercises')}</h2>
      <ol className="flex flex-col gap-4">
        {exercises.map((exercise, index) => {
          const outcome = result?.results.find(r => r.index === index)
          return (
            <li key={index} className="flex flex-col gap-2">
              <p className="text-[14px]">
                <span className="mr-2 text-[12px] text-[var(--muted-foreground)]">{index + 1}.</span>
                {exercise.type === 'translate' ? <>{t('course.translate')}: <i>{exercise.prompt}</i></> : exercise.prompt}
              </p>
              {exercise.type === 'choice' && (
                <div className="flex flex-wrap gap-2">
                  {exercise.choices?.map(choice => (
                    <button key={choice} type="button" onClick={() => setAnswers(a => ({ ...a, [index]: choice }))} className={`rounded-lg border px-3 py-1.5 text-[13px] ${answers[index] === choice ? 'border-[var(--primary)] bg-[var(--primary)]/10' : 'border-[var(--border)] hover:bg-[var(--muted)]'}`}>
                      {choice}
                    </button>
                  ))}
                </div>
              )}
              {exercise.type === 'fill' && (
                <div className="flex items-center gap-2">
                  <input lang={lang} value={answers[index] ?? ''} onChange={e => setAnswers(a => ({ ...a, [index]: e.target.value }))} className="min-w-0 w-64 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-[13.5px] outline-none focus:border-[var(--primary)]" />
                  {lang && <KeyboardButton />}
                </div>
              )}
              {exercise.type === 'translate' && (
                revealed.has(index) ? (
                  <div className="flex flex-wrap items-center gap-2 text-[13.5px]">
                    <span className="text-[var(--dt-good)]">{exercise.answer}</span>
                    <span className="text-[12px] text-[var(--muted-foreground)]">{t('placement.wereYouRight')}</span>
                    <button type="button" onClick={() => setSelfMarks(m => ({ ...m, [index]: true }))} className={`${small} ${selfMarks[index] === true ? 'border-[#22a06b] text-[var(--dt-good)]' : ''}`}>{t('Yes')}</button>
                    <button type="button" onClick={() => setSelfMarks(m => ({ ...m, [index]: false }))} className={`${small} ${selfMarks[index] === false ? 'border-[#e0525a] text-[#e0525a]' : ''}`}>{t('No')}</button>
                  </div>
                ) : (
                  <button type="button" className={`${small} self-start`} onClick={() => setRevealed(r => new Set(r).add(index))}>{t('course.showAnswer')}</button>
                )
              )}
              {outcome && exercise.type !== 'translate' && (
                <p className={`text-[12.5px] ${outcome.correct ? 'text-[var(--dt-good)]' : 'text-[#e0525a]'}`}>
                  {outcome.correct ? t('course.right') : t('course.answerWas', { answer: outcome.answer })}
                </p>
              )}
            </li>
          )
        })}
      </ol>
      <div className="mt-4 flex items-center gap-3">
        <button type="button" disabled={busy} onClick={() => void check()} className={primary}>{t('tutor.check')}</button>
        {error && <span role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</span>}
        {result && (
          <span className={`text-[13px] font-medium ${result.passed ? 'text-[var(--dt-good)]' : 'text-[var(--dt-warn)]'}`}>
            {t('course.score', { score: Math.round(result.score * 100) })} {result.passed ? t('course.passed') : ''}
          </span>
        )}
      </div>
    </section>
  )
}
