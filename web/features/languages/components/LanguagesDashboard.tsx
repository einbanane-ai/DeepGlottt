'use client'

import { Tooltip } from '@/shared/ui/Tooltip'
import { browserStorage } from '@/shared/storage'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import dynamic from 'next/dynamic'
import Companion from './Companion'
import { CircleHelp, Cpu, Flame, Languages } from 'lucide-react'
import { FeaturePage, PageHeader, pageActionClass, pageGridClass } from '@/components/layout/FeaturePage'
import { getAiStatus, getOverview, type AiStatus, accentText, LANGUAGE_ACCENT, type LangCode, type LanguageSummary, type Overview } from '../api'

// These wait for their own data (or a click) anyway: the page doesn't wait for their code too.
const AddTextbook = dynamic(() => import('./AddTextbook'))
const AiTutorPanel = dynamic(() => import('./AiTutor').then(m => m.AiTutorPanel))
const Dialog = dynamic(() => import('@/shared/ui/Dialog').then(m => m.Dialog))
const GuideBanner = dynamic(() => import('./Guide').then(m => m.GuideBanner))
const InstallApp = dynamic(() => import('./InstallApp'))
const TextbookProgress = dynamic(() => import('./TextbookProgress'))
const TodayPlan = dynamic(() => import('./TodayPlan'))
const UpdateNotice = dynamic(() => import('./UpdateNotice'))
const WordOfTheDay = dynamic(() => import('./WordOfTheDay'))
const YourData = dynamic(() => import('./YourData'))
const NsfwSetting = dynamic(() => import('./NsfwSetting'))

const AUTO_START_KEY = 'deepglottt.autoStartMac'

/** On a Mac browser (not inside DeepGlottt.app, which starts the model itself). */
function onMacBrowser(): boolean {
  if (typeof navigator === 'undefined') return false
  return /Macintosh/.test(navigator.userAgent) && !/DeepGlottt-Mac/.test(navigator.userAgent)
}

function readAutoStart(): boolean {
  return browserStorage.readRaw('local', AUTO_START_KEY) === '1'
}

/** Which local model answers heavy requests right now: the Mac's, or the Pi's smaller one.
 * On a Mac browser it can wake this Mac's model through DeepGlottt.app (deepglottt://start). */
function AiStatusChip() {
  const { t } = useTranslation()
  const [status, setStatus] = useState<AiStatus | null>(null)
  const [starting, setStarting] = useState(false)
  const [autoStart, setAutoStart] = useState(readAutoStart)
  const [mac] = useState(onMacBrowser)
  const [open, setOpen] = useState(false)

  const poll = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearInterval(poll.current), [])

  const startMac = useCallback(() => {
    setStarting(true)
    window.clearInterval(poll.current)
    window.location.href = 'deepglottt://start'
    // The model loads in a few seconds; the Pi's gateway notices within 30 s.
    let tries = 0
    poll.current = window.setInterval(() => {
      tries += 1
      getAiStatus()
        .then(next => {
          setStatus(next)
          if (next.active === 'mac' || tries >= 12) {
            window.clearInterval(poll.current)
            setStarting(false)
          }
        })
        .catch(() => {
          if (tries < 12) return
          window.clearInterval(poll.current)
          setStarting(false)
        })
    }, 5000)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const auto = readAutoStart()
    getAiStatus(controller.signal)
      .then(next => {
        setStatus(next)
        if (auto && mac && next.mac && !next.mac.online) startMac()
      })
      .catch(() => undefined)
    return () => controller.abort()
  }, [mac, startMac])

  if (!status) return null
  const tutor = status.tutor
  const off = tutor?.mode === 'off'
  const pi = status.active !== 'unconfigured' && !off && tutor?.mode !== 'model'
  const noModel = tutor && !tutor.model.configured && !(tutor.claude_available && tutor.mode === 'auto')
  const tone = off || noModel
    ? 'text-[var(--muted-foreground)]'
    : pi
      ? status.active === 'mac' ? 'text-[var(--dt-good)]' : status.active === 'pi' ? 'text-[var(--dt-warn)]' : 'text-[var(--muted-foreground)]'
      : 'text-[var(--dt-good)]'
  const label = off
    ? t('ai.off')
    : pi
      ? status.active === 'mac' ? t('ai.mac') : status.active === 'pi' ? t('ai.pi') : t('ai.offline')
      : noModel
        ? t('ai.none')
        : t('ai.model', { name: tutor?.model.name ?? '' })
  const canWake = pi && mac && status.mac && !status.mac.online
  return (
    <span data-tour="tour-ai" className="inline-flex flex-wrap items-center gap-1.5">
      <Tooltip label={t('AI tutor')} description={pi ? t('ai.help') : t('tutor.intro')}>
        <button
          type="button"
          aria-label={`${label} · ${t('AI tutor')}`}
          onClick={() => setOpen(true)}
          className="inline-flex items-center gap-1 rounded-md bg-[var(--muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
        >
          <Cpu size={12} className={tone} />
          {label}
        </button>
      </Tooltip>
      {open && (
      <Dialog open title={t('AI tutor')} description={t('tutor.intro')} onClose={() => setOpen(false)} size="md">
        <AiTutorPanel onChange={next => setStatus(current => (current ? { ...current, tutor: next } : current))} />
      </Dialog>
      )}
      {canWake && (
        <>
          <button
            type="button"
            disabled={starting}
            onClick={startMac}
            className="rounded-md border border-[var(--border)] px-2 py-0.5 text-[11px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)] disabled:opacity-60"
          >
            {starting ? t('ai.startingMac') : t('ai.useMac')}
          </button>
          <label className="inline-flex items-center gap-1 text-[11px] text-[var(--muted-foreground)]">
            <input
              type="checkbox"
              checked={autoStart}
              onChange={event => {
                setAutoStart(event.target.checked)
                try {
                  browserStorage.writeRaw('local', AUTO_START_KEY, event.target.checked ? '1' : '0')
                } catch {
                  /* private mode: no memory, still works for this click */
                }
              }}
              className="h-3 w-3"
            />
            {t('ai.autoMac')}
          </label>
        </>
      )}
    </span>
  )
}

function Stat({ label, value, accent }: { label: string; value: number | string; accent?: string }) {
  return (
    <div className="min-w-0">
      <div className="text-[22px] font-semibold tabular-nums leading-tight text-[var(--foreground)]" style={accent ? { color: accentText(accent) } : undefined}>
        {value}
      </div>
      <div className="truncate text-[11.5px] text-[var(--muted-foreground)]">{label}</div>
    </div>
  )
}

function LanguageCard({ row, tour }: { row: LanguageSummary; tour?: string }) {
  const { t } = useTranslation()
  const accent = LANGUAGE_ACCENT[row.code]
  const { counts, profile } = row
  const seen = counts.learning + counts.known
  const progress = counts.total_words ? Math.min(100, (seen / counts.total_words) * 100) : 0
  const todo = counts.due + counts.new_available
  return (
    <article
      data-tour={tour}
      className={`flex flex-col gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 ${profile.active ? '' : 'opacity-60'}`}
      style={{ borderTop: `3px solid ${accent}` }}
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 lang={row.code} className="text-[19px] font-semibold leading-tight text-[var(--foreground)]">
            {row.native_name}
          </h2>
          <p className="text-[12px] text-[var(--muted-foreground)]">{t(row.name)}</p>
        </div>
        <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
          <span className="rounded-md px-2 py-0.5 text-[11px] font-semibold" style={{ background: `${accent}22`, color: accentText(accent) }}>
            {profile.level}
          </span>
          <span className="rounded-md bg-[var(--muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted-foreground)]">
            {t(profile.mode === 'reactivation' ? 'Refresher' : 'Beginner')}
          </span>
        </div>
      </header>

      <div className="grid grid-cols-3 gap-3">
        <Stat label={t('Due now')} value={counts.due} accent={counts.due ? accent : undefined} />
        <Stat label={t('New today')} value={counts.new_available} />
        <Stat label={t('Learned')} value={seen} />
      </div>

      <div>
        <div className="h-1.5 overflow-hidden rounded-full bg-[var(--muted)]">
          <div className="h-full rounded-full transition-[width]" style={{ width: `${progress}%`, background: accent }} />
        </div>
        <p className="mt-1.5 text-[11.5px] text-[var(--muted-foreground)]">
          {t('languages.progressLine', { seen, total: counts.total_words })}
          {row.due_tomorrow > 0 && <> · {t('languages.dueTomorrow', { count: row.due_tomorrow })}</>}
        </p>
        {(row.links?.cognate_same || row.links?.false_friend) ? (
          <p className="mt-1 flex flex-wrap gap-x-3 text-[11.5px]">
            {row.links.cognate_same ? (
              <Link href={`/languages/${row.code}?tab=words&link=cognate_same`} className="text-[var(--dt-good)] hover:underline">
                {t('links.sameCount', { count: row.links.cognate_same })}
              </Link>
            ) : null}
            {row.links.false_friend ? (
              <Link href={`/languages/${row.code}?tab=words&link=false_friend`} className="text-[var(--dt-warn)] hover:underline">
                {t('links.falseFriendCount', { count: row.links.false_friend })}
              </Link>
            ) : null}
            {row.links.shared ? (
              <Link href={`/languages/${row.code}?tab=words&link=shared`} className="text-[var(--muted-foreground)] hover:underline">
                {t('links.sharedCount', { count: row.links.shared })}
              </Link>
            ) : null}
          </p>
        ) : null}
      </div>

      <div className="mt-auto flex flex-wrap items-center gap-2">
        {profile.active && todo > 0 ? (
          <Link href={`/languages/${row.code}`} className={pageActionClass('primary')} style={{ background: accent, color: '#fff' }}>
            {t('languages.studyCount', { count: todo })}
          </Link>
        ) : (
          <span className="text-[12.5px] font-medium text-[var(--muted-foreground)]">
            {profile.active ? t('All caught up') : t('Paused')}
          </span>
        )}
        <Link href={`/languages/${row.code}?tab=words`} className={pageActionClass('secondary')}>
          {t('Words')}
        </Link>
        <Link href={`/languages/${row.code}?tab=settings`} className={pageActionClass('secondary')}>
          {t('Settings')}
        </Link>
      </div>
    </article>
  )
}

function ActivityStrip({ overview }: { overview: Overview }) {
  const { t } = useTranslation()
  const max = Math.max(1, ...overview.activity.days.map(d => Object.values(d.by_lang).reduce((a, b) => a + (b ?? 0), 0)))
  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <h2 className="mb-3 text-[13.5px] font-semibold text-[var(--foreground)]">{t('Last 4 weeks')}</h2>
      <div className="flex h-20 items-end gap-[3px]" role="img" aria-label={t('Reviews per day over the last four weeks')}>
        {overview.activity.days.map(day => {
          const entries = Object.entries(day.by_lang) as [LangCode, number][]
          const total = entries.reduce((a, [, n]) => a + n, 0)
          return (
            <div key={day.date} className="flex h-full min-w-0 flex-1 flex-col justify-end" title={`${day.date}: ${total}`}>
              {total === 0 ? (
                <div className="h-[3px] rounded-sm bg-[var(--muted)]" />
              ) : (
                entries.map(([code, n]) => (
                  <div key={code} style={{ height: `${(n / max) * 100}%`, background: LANGUAGE_ACCENT[code] }} className="first:rounded-t-sm" />
                ))
              )}
            </div>
          )
        })}
      </div>
      <div className="mt-3 flex flex-wrap gap-3 text-[11.5px] text-[var(--muted-foreground)]">
        {overview.languages.map(row => (
          <span key={row.code} className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ background: LANGUAGE_ACCENT[row.code] }} />
            {row.native_name}
          </span>
        ))}
      </div>
    </section>
  )
}

export default function LanguagesDashboard() {
  const { t } = useTranslation()
  const router = useRouter()
  const [overview, setOverview] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  const load = useCallback((signal?: AbortSignal) => {
    getOverview(signal)
      .then(data => {
        if (data.learner && !data.learner.onboarded) {
          router.replace('/languages/welcome')
          return
        }
        setOverview(data)
        setError(null)
      })
      .catch(err => {
        if (!signal?.aborted) setError(err instanceof Error ? err.message : String(err))
      })
  }, [router])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    const refresh = () => document.visibilityState === 'visible' && load()
    document.addEventListener('visibilitychange', refresh)
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [load])

  const streak = overview?.activity.streak ?? 0

  return (
    <FeaturePage>
      <PageHeader
        icon={Languages}
        title={t('Languages')}
        description={t('languages.intro')}
        action={
          <div data-tour="tour-tools" className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setAdding(a => !a)} className={pageActionClass('primary')}>
              {t('textbook.add')}
            </button>
            <Link href="/languages/week" className={pageActionClass('secondary')}>
              {t('week.title')}
            </Link>
            <Link href="/languages/concepts" className={pageActionClass('secondary')}>
              {t('concepts.title')}
            </Link>
            <Link href="/languages/welcome" className={pageActionClass('secondary')}>
              {t('Edit languages')}
            </Link>
            <Tooltip label={t('guide.open')}>
              <Link href="/languages/guide" aria-label={t('guide.open')} className={pageActionClass('secondary')}>
                <CircleHelp size={15} />
              </Link>
            </Tooltip>
          </div>
        }
        meta={
          overview && (
            <span className="inline-flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 rounded-md bg-[var(--muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted-foreground)]">
                <Flame size={12} className={streak ? 'text-[#e8743b]' : ''} />
                {t('languages.streak', { count: streak })}
              </span>
              <AiStatusChip />
            </span>
          )
        }
      />

      <div className="mb-5">
        <GuideBanner />
      </div>
      <InstallApp />
      <UpdateNotice />

      {error && (
        <p role="alert" className="mb-5 rounded-xl bg-[var(--secondary)] p-3 text-sm text-[var(--destructive)]">
          {error}
          <button type="button" className="ml-3 underline" onClick={() => load()}>
            {t('Retry')}
          </button>
        </p>
      )}

      {overview ? (
        <div className="flex flex-col gap-3">
          {adding && <AddTextbook languages={overview.languages} onClose={() => setAdding(false)} />}
          <Companion overview={overview} />
          <TodayPlan />
          <WordOfTheDay />
          <TextbookProgress />
          <section className="grid grid-cols-2 gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 sm:grid-cols-4">
            <Stat label={t('Due across languages')} value={overview.totals.due} />
            <Stat label={t('New words available')} value={overview.totals.new_available} />
            <Stat label={t('Reviews today')} value={overview.totals.reviews_today} />
            <Stat label={t('Day streak')} value={streak} accent={streak ? '#e8743b' : undefined} />
          </section>
          <div className={pageGridClass(2)}>
            {overview.languages.filter(row => row.profile.active).map((row, i) => (
              <LanguageCard key={row.code} row={row} tour={i === 0 ? 'tour-language' : undefined} />
            ))}
          </div>
          <ActivityStrip overview={overview} />
          <NsfwSetting show={overview.learner.show_nsfw ?? false} onChanged={() => load()} />
          <YourData onRestored={() => load()} />
        </div>
      ) : (
        !error && (
          <div className={pageGridClass(2)} aria-busy="true">
            {[0, 1, 2, 3].map(i => (
              <div key={i} className="h-[230px] animate-pulse rounded-2xl bg-[var(--secondary)]" />
            ))}
          </div>
        )
      )}
    </FeaturePage>
  )
}
