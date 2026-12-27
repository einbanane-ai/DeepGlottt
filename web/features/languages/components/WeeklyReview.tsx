'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, ChevronLeft, ChevronRight, NotebookPen } from 'lucide-react'
import { FeaturePage, PageHeader, pageGridClass } from '@/components/layout/FeaturePage'
import { getWeeklyReview, LANGUAGE_ACCENT, languageName, type WeeklyReview as Review } from '../api'
import { useChangeText } from './PlanParts'

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <p className="text-[11.5px] text-[var(--muted-foreground)]">{label}</p>
      <p className="text-[18px] font-semibold tabular-nums text-[var(--foreground)]">{value}</p>
    </div>
  )
}

/** v1.4: the instructor's review of one Monday–Sunday week. */
export default function WeeklyReview() {
  const { t, i18n } = useTranslation()
  const router = useRouter()
  const params = useSearchParams()
  const week = params.get('week') ?? undefined
  // Each answer remembers its week, so another week shows the loader instead of the old one.
  const [loaded, setLoaded] = useState<{ week?: string; review: Review | null; error: string | null } | null>(null)
  const current = loaded?.week === week ? loaded : null
  const review = current?.review ?? null
  const error = current?.error ?? null
  const changeText = useChangeText()

  useEffect(() => {
    const controller = new AbortController()
    getWeeklyReview(week, controller.signal)
      .then(found => setLoaded({ week, review: found, error: null }))
      .catch(err => {
        if (!controller.signal.aborted) setLoaded({ week, review: null, error: err instanceof Error ? err.message : String(err) })
      })
    return () => controller.abort()
  }, [week])

  const dateFormat = new Intl.DateTimeFormat(i18n.language, { month: 'short', day: 'numeric' })
  const range = review
    ? `${dateFormat.format(new Date(`${review.week}T12:00:00`))} – ${dateFormat.format(new Date(`${review.end}T12:00:00`))}`
    : ''
  const go = (target: string) => router.push(`/languages/week?week=${target}`)

  return (
    <FeaturePage>
      <Link href="/languages" className="mb-3 inline-flex items-center gap-1 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('All languages')}
      </Link>
      <PageHeader
        icon={NotebookPen}
        title={t('week.title')}
        description={range}
        action={
          review && (
            <div className="flex gap-2">
              <button type="button" onClick={() => go(review.previous)} className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] hover:bg-[var(--muted)]">
                <ChevronLeft size={14} /> {t('week.previous')}
              </button>
              {review.next && (
                <button type="button" onClick={() => go(review.next!)} className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] hover:bg-[var(--muted)]">
                  {t('week.next')} <ChevronRight size={14} />
                </button>
              )}
            </div>
          )
        }
      />
      {error && <p role="alert" className="rounded-xl bg-[var(--secondary)] p-3 text-sm text-[var(--destructive)]">{error}</p>}
      {!review && !error && <div className="h-40 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />}
      {review && (
        <div className="flex flex-col gap-4">
          <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
            {review.note ? (
              <>
                <p className="whitespace-pre-line text-[14px] leading-relaxed text-[var(--foreground)]">{review.note}</p>
                <p className="mt-3 text-[11.5px] text-[var(--muted-foreground)]">
                  {review.current ? t('week.current') : review.source === 'claude' ? t('week.byInstructor') : t('week.fromFacts')}
                </p>
              </>
            ) : (
              <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('week.empty')}</p>
            )}
          </section>

          {review.plan_changes.length > 0 && (
            <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
              <h2 className="mb-2 text-[14px] font-semibold">{t('week.nextWeek')}</h2>
              <ul className="list-disc space-y-1 pl-5 text-[13px]">
                {review.plan_changes.map((change, i) => <li key={i}>{changeText(change)}</li>)}
              </ul>
            </section>
          )}

          <div className={pageGridClass(2)}>
            {review.languages.map(lang => (
              <section key={lang.lang} className="flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5" style={{ borderTop: `3px solid ${LANGUAGE_ACCENT[lang.lang]}` }}>
                <h2 className="text-[15px] font-semibold">{languageName(lang.lang, i18n.language)}</h2>
                <div className="grid grid-cols-3 gap-3">
                  <Stat label={t('week.minutes')} value={lang.minutes} />
                  <Stat label={t('week.reviews')} value={lang.reviews} />
                  <Stat label={t('week.newWords')} value={lang.new_words} />
                  <Stat label={t('week.memory')} value={lang.retention == null ? '–' : `${Math.round(lang.retention * 100)}%`} />
                  <Stat label={t('week.days')} value={lang.days} />
                  <Stat label={t('week.sessions')} value={lang.sessions.planned ? `${lang.sessions.done}/${lang.sessions.planned}` : '–'} />
                </div>
                {lang.input && (
                  <div>
                    <p className="mb-1 text-[12.5px] font-medium">{t('week.input')}</p>
                    <div className="grid grid-cols-3 gap-3">
                      <Stat label={t(lang.lang === 'ja' ? 'week.charactersRead' : 'week.wordsRead')} value={lang.input.texts ? `${lang.input.words} · ${t('week.texts', { n: lang.input.texts })}` : '–'} />
                      <Stat label={t('week.listened')} value={lang.input.listening || '–'} />
                      <Stat label={t('week.talkTurns')} value={lang.input.talk_turns || '–'} />
                    </div>
                  </div>
                )}
                {lang.slipped.length > 0 && (
                  <div>
                    <p className="mb-1 text-[12.5px] font-medium">{t('week.slipped')}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {lang.slipped.map(s => (
                        <Link key={s.word} lang={lang.lang} href={`/languages/${lang.lang}?tab=words&q=${encodeURIComponent(s.word)}`} className="rounded-md bg-[var(--muted)] px-2 py-0.5 text-[12.5px] hover:underline">
                          {s.word}{s.times > 1 && <span className="ml-1 text-[var(--muted-foreground)]">×{s.times}</span>}
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
                {lang.mistakes.length > 0 && (
                  <div>
                    <p className="mb-1 text-[12.5px] font-medium">{t('week.mistakes')}</p>
                    <ul className="space-y-1 text-[12.5px]">
                      {lang.mistakes.map(m => (
                        <li key={m.type}>
                          <span className="font-medium">{t(`mistake.${m.type}`, { defaultValue: m.type.replace(/_/g, ' ') })}</span> ×{m.count}
                          {m.from && <span className="text-[var(--muted-foreground)]"> · {t('week.mistakeFrom', { lang: m.from })}</span>}
                          <span lang={lang.lang} className="block text-[var(--muted-foreground)]"><s>{m.example.wrong}</s> → {m.example.right}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            ))}
          </div>
        </div>
      )}
    </FeaturePage>
  )
}
