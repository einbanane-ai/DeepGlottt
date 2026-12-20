'use client'

import Link from 'next/link'
import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { getAiStatus, setAiTutor, testAiTutor, type TutorMode, type TutorStatus } from '../api'

let shared: Promise<TutorStatus | null> | null = null

/** The learner's AI tutor choice, fetched once per page load and shared by every caller. */
export function useTutorOff(): boolean {
  const [off, setOff] = useState(false)
  useEffect(() => {
    let live = true
    shared ??= getAiStatus()
      .then(status => status.tutor ?? null)
      .catch(() => null)
    void shared.then(tutor => live && setOff(tutor?.mode === 'off'))
    return () => {
      live = false
    }
  }, [])
  return off
}

/** Shown on pages that need an AI when the learner turned it off. */
export function TutorOffNote() {
  const { t } = useTranslation()
  if (!useTutorOff()) return null
  return (
    <p className="rounded-xl border border-dashed border-[var(--border)] px-3.5 py-2.5 text-[13px] text-[var(--muted-foreground)]">
      {t('tutor.offNote')}{' '}
      <Link href="/settings/languages" className="font-medium text-[var(--foreground)] underline">
        {t('tutor.turnOn')}
      </Link>
    </p>
  )
}

/** Which AI the tutor uses: Claude on a Mac, the model from Settings → Models, or none (v2.5). */
export function AiTutorPanel({ onChange }: { onChange?: (status: TutorStatus) => void }) {
  const { t } = useTranslation()
  const name = useId()
  const [status, setStatus] = useState<TutorStatus | null>(null)
  const [error, setError] = useState('')
  const [test, setTest] = useState<{ running: boolean; text: string; ok: boolean } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getAiStatus(controller.signal)
      .then(next => next.tutor && setStatus(next.tutor))
      .catch(() => setError(t("Couldn't load the AI tutor settings.")))
    return () => controller.abort()
  }, [t])

  const save = (body: Parameters<typeof setAiTutor>[0]) => {
    setError('')
    setAiTutor(body)
      .then(next => {
        shared = Promise.resolve(next)
        setStatus(next)
        onChange?.(next)
      })
      .catch(() => setError(t("Couldn't save. Try again.")))
  }

  const runTest = () => {
    setTest({ running: true, text: t('tutor.testing'), ok: true })
    testAiTutor()
      .then(result =>
        setTest({
          running: false,
          ok: result.ok,
          text: result.ok ? t('tutor.testOk', { seconds: result.seconds }) : result.error || t('tutor.testFailed'),
        }),
      )
      .catch(() => setTest({ running: false, ok: false, text: t('tutor.testFailed') }))
  }

  if (!status) {
    return error ? <p className="text-[13px] text-[var(--destructive)]">{error}</p> : <p className="text-[13px] text-[var(--muted-foreground)]">{t('Loading…')}</p>
  }

  const { model } = status
  // Without the Mac bridge, "automatic" and "your model" do the same thing: show one choice.
  const shown: TutorMode = !status.claude_available && status.mode === 'auto' ? 'model' : status.mode
  const options: { mode: TutorMode; title: string; help: string }[] = [
    ...(status.claude_available ? [{ mode: 'auto' as const, title: t('tutor.auto'), help: t('tutor.autoHelp') }] : []),
    { mode: 'model', title: t('tutor.model'), help: t('tutor.modelHelp') },
    { mode: 'off', title: t('tutor.off'), help: t('tutor.offHelp') },
  ]
  const where = model.local ? t('tutor.local') : t('tutor.cloud')

  return (
    <div className="space-y-4">
      <fieldset className="space-y-2">
        <legend className="sr-only">{t('AI tutor')}</legend>
        {options.map(option => (
          <label
            key={option.mode}
            className={`flex cursor-pointer gap-3 rounded-xl border px-3.5 py-3 ${shown === option.mode ? 'border-[var(--primary)] bg-[var(--muted)]' : 'border-[var(--border)] hover:bg-[var(--muted)]'}`}
          >
            <input
              type="radio"
              name={name}
              className="mt-1"
              checked={shown === option.mode}
              onChange={() => {
                setStatus({ ...status, mode: option.mode }) // at once; the server's answer follows
                save({ mode: option.mode })
              }}
            />
            <span>
              <span className="block text-[14px] font-medium text-[var(--foreground)]">{option.title}</span>
              <span className="block text-[12.5px] text-[var(--muted-foreground)]">{option.help}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {status.mode !== 'off' && (
        <div className="space-y-3 rounded-xl border border-[var(--border)] px-3.5 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0 text-[13px]">
              <div className="text-[var(--muted-foreground)]">{t('tutor.yourModel')}</div>
              {model.configured ? (
                <div className="truncate font-medium text-[var(--foreground)]">
                  {model.name} <span className="font-normal text-[var(--muted-foreground)]">· {model.provider} · {where}</span>
                </div>
              ) : (
                <div className="font-medium text-[var(--dt-warn)]">{t('tutor.noModel')}</div>
              )}
            </div>
            <div className="flex gap-2">
              {model.configured && (
                <button
                  type="button"
                  onClick={runTest}
                  disabled={test?.running}
                  className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[13px] hover:bg-[var(--muted)] disabled:opacity-60"
                >
                  {t('tutor.test')}
                </button>
              )}
              <Link href="/settings/llm" className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[13px] hover:bg-[var(--muted)]">
                {model.configured ? t('tutor.change') : t('tutor.choose')}
              </Link>
            </div>
          </div>
          {!model.configured && <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('tutor.noModelHelp')}</p>}
          {test && (
            <p role="status" className={`text-[12.5px] ${test.ok ? 'text-[var(--dt-good)]' : 'text-[var(--destructive)]'}`}>
              {test.text}
            </p>
          )}
          {model.configured && (
            <label className="flex cursor-pointer items-start gap-2.5 text-[13px]">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={status.hard_tasks_on_model}
                onChange={event => save({ hard_tasks: event.target.checked })}
              />
              <span>
                <span className="block text-[var(--foreground)]">{t('tutor.hard')}</span>
                <span className="block text-[12px] text-[var(--muted-foreground)]">
                  {t(model.local ? 'tutor.hardLocal' : 'tutor.hardCloud')}
                  {status.hard_tasks !== null && (
                    <>
                      {' '}
                      <button type="button" className="underline" onClick={() => save({ reset_hard_tasks: true })}>
                        {t('tutor.hardReset')}
                      </button>
                    </>
                  )}
                </span>
              </span>
            </label>
          )}
        </div>
      )}
      {error && <p className="text-[13px] text-[var(--destructive)]">{error}</p>}
    </div>
  )
}
