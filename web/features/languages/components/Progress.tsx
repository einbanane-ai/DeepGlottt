'use client'

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { getProgress, type LangCode, type MasteryStatus, type ProgressReport } from '../api'

/**
 * Progress for one language: how much you study, how well words stick (retention),
 * how the vocabulary grows, what's coming up, grammar mastery and recurring mistakes.
 */

const VIZ_STYLE = `
.dg-viz { --viz-series: #2a78d6; --viz-target: #8a8983; --viz-grid: color-mix(in srgb, var(--foreground) 9%, transparent);
  --viz-m-mastered: #184f95; --viz-m-solid: #3987e5; --viz-m-practising: #9ec5f4; --viz-m-new: color-mix(in srgb, var(--foreground) 14%, transparent); }
.dark .dg-viz { --viz-series: #3987e5; --viz-target: #a3a29b;
  --viz-m-mastered: #86b6ef; --viz-m-solid: #3987e5; --viz-m-practising: #1c5cab; }
`

const MASTERY: MasteryStatus[] = ['mastered', 'solid', 'practising', 'new']

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const node = ref.current
    if (!node) return
    setWidth(node.clientWidth)
    const observer = new ResizeObserver(entries => setWidth(Math.floor(entries[0].contentRect.width)))
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  return [ref, width]
}

function shortDate(iso: string, locale: string) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(locale, { month: 'short', day: 'numeric' })
}

const percent = (rate: number | null) => (rate === null ? '—' : `${Math.round(rate * 100)}%`)

function Card({ title, note, children, action }: { title: string; note?: ReactNode; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="text-[13.5px] font-semibold">{title}</h2>
        {action}
      </div>
      {note && <p className="-mt-2 mb-3 text-[12px] text-[var(--muted-foreground)]">{note}</p>}
      {children}
    </section>
  )
}

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] px-4 py-3">
      <div className="text-[12px] text-[var(--muted-foreground)]">{label}</div>
      <div className="mt-0.5 text-[26px] font-semibold leading-tight tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 text-[11.5px] text-[var(--muted-foreground)]">{sub}</div>}
    </div>
  )
}

interface Point {
  key: string
  axis: string
  value: number | null
  tip: string[]
}

/** Hover readout: a small panel kept inside the chart. */
function Tip({ x, width, lines }: { x: number; width: number; lines: string[] }) {
  const left = Math.min(Math.max(x, 70), Math.max(70, width - 70))
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 whitespace-nowrap rounded-lg border border-[var(--border)] bg-[var(--popover)] px-2.5 py-1.5 text-[11.5px] shadow-sm"
      style={{ left }}
    >
      <div className="font-medium">{lines[0]}</div>
      {lines.slice(1).map(line => (
        <div key={line} className="text-[var(--muted-foreground)]">{line}</div>
      ))}
    </div>
  )
}

const PAD = { top: 22, bottom: 20, left: 38, right: 6 }

function ticks(max: number): number[] {
  if (max <= 0) return [0]
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000].find(s => max / s <= 3) ?? Math.ceil(max / 3)
  const out = []
  for (let v = 0; v <= max + 1e-9; v += step) out.push(v)
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step)
  return out
}

/** Columns for counts over days or weeks (one series). */
function Bars({ points, height = 140, label }: { points: Point[]; height?: number; label: string }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const max = Math.max(0, ...points.map(p => p.value ?? 0))
  const scale = ticks(max)
  const top = scale[scale.length - 1] || 1
  const plotW = Math.max(0, width - PAD.left - PAD.right)
  const plotH = height - PAD.top - PAD.bottom
  const slot = points.length ? plotW / points.length : 0
  const gap = slot > 8 ? 2 : 1
  const barW = Math.max(1, slot - gap)
  const y = (v: number) => PAD.top + plotH - (v / top) * plotH
  const labelEvery = Math.ceil(points.length / Math.max(1, Math.floor(plotW / 70)))
  return (
    <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={label}>
          {scale.map(v => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--viz-grid)" />
              <text x={PAD.left - 6} y={y(v) + 3.5} textAnchor="end" fontSize="10" fill="var(--muted-foreground)">{v}</text>
            </g>
          ))}
          {points.map((p, i) => {
            const v = p.value ?? 0
            const x = PAD.left + i * slot + gap / 2
            const h = Math.max(0, y(0) - y(v))
            const r = Math.min(4, barW / 2, h)
            return (
              <g key={p.key}>
                {v > 0 && (
                  <path
                    d={`M${x},${y(0)} V${y(v) + r} Q${x},${y(v)} ${x + r},${y(v)} H${x + barW - r} Q${x + barW},${y(v)} ${x + barW},${y(v) + r} V${y(0)} Z`}
                    fill="var(--viz-series)"
                    opacity={hover === null || hover === i ? 1 : 0.45}
                  />
                )}
                {i % labelEvery === 0 && (
                  <text x={x + barW / 2} y={height - 5} textAnchor="middle" fontSize="10" fill="var(--muted-foreground)">{p.axis}</text>
                )}
                <rect x={PAD.left + i * slot} y={PAD.top} width={slot} height={plotH} fill="transparent" onMouseEnter={() => setHover(i)} />
              </g>
            )
          })}
        </svg>
      )}
      {hover !== null && points[hover] && <Tip x={PAD.left + (hover + 0.5) * slot} width={width} lines={points[hover].tip} />}
    </div>
  )
}

/** A line over weeks (retention as a share, or a running total), with an optional target. */
function Line({
  points,
  height = 150,
  label,
  share = false,
  target,
  targetLabel,
  area = false,
}: {
  points: Point[]
  height?: number
  label: string
  share?: boolean
  target?: number
  targetLabel?: string
  area?: boolean
}) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const values = points.map(p => p.value).filter((v): v is number => v !== null)
  // Retention lives between 50% and 100% for anyone studying: don't waste the chart on 0-50.
  const floor = share ? Math.min(0.5, Math.floor(Math.min(1, ...values) * 4) / 4) : 0
  const scale = share ? [0, 0.25, 0.5, 0.75, 1].filter(v => v >= floor) : ticks(Math.max(0, ...values))
  const top = scale[scale.length - 1] || 1
  const plotW = Math.max(0, width - PAD.left - PAD.right)
  const plotH = height - PAD.top - PAD.bottom
  const step = points.length > 1 ? plotW / (points.length - 1) : 0
  const x = (i: number) => PAD.left + (points.length > 1 ? i * step : plotW / 2)
  const y = (v: number) => PAD.top + plotH - ((v - floor) / (top - floor)) * plotH
  // Break the line where a week had nothing to measure.
  const runs: { i: number; v: number }[][] = []
  points.forEach((p, i) => {
    if (p.value === null) return
    const last = runs[runs.length - 1]
    if (last && last[last.length - 1].i === i - 1) last.push({ i, v: p.value })
    else runs.push([{ i, v: p.value }])
  })
  const labelEvery = Math.ceil(points.length / Math.max(1, Math.floor(plotW / 70)))
  const nearest = (clientX: number, box: DOMRect) =>
    Math.min(points.length - 1, Math.max(0, Math.round((clientX - box.left - PAD.left) / (step || 1))))
  return (
    <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={label}
          onMouseMove={event => setHover(nearest(event.clientX, event.currentTarget.getBoundingClientRect()))}
        >
          {scale.map(v => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--viz-grid)" />
              <text x={PAD.left - 6} y={y(v) + 3.5} textAnchor="end" fontSize="10" fill="var(--muted-foreground)">
                {share ? `${Math.round(v * 100)}%` : v}
              </text>
            </g>
          ))}
          {target !== undefined && (
            <g>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(target)} y2={y(target)} stroke="var(--viz-target)" strokeDasharray="4 4" />
              {targetLabel && (
                <text x={width - PAD.right} y={y(target) - 5} textAnchor="end" fontSize="10" fill="var(--muted-foreground)">{targetLabel}</text>
              )}
            </g>
          )}
          {area &&
            runs.map(run => (
              <path
                key={`a${run[0].i}`}
                d={`M${x(run[0].i)},${y(floor)} ${run.map(p => `L${x(p.i)},${y(p.v)}`).join(' ')} L${x(run[run.length - 1].i)},${y(floor)} Z`}
                fill="var(--viz-series)"
                opacity={0.12}
              />
            ))}
          {runs.map(run => (
            <path
              key={`l${run[0].i}`}
              d={run.map((p, k) => `${k ? 'L' : 'M'}${x(p.i)},${y(p.v)}`).join(' ')}
              fill="none"
              stroke="var(--viz-series)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}
          {/* Lone weeks would be invisible as a line: mark them. */}
          {runs.filter(run => run.length === 1).map(run => (
            <circle key={`d${run[0].i}`} cx={x(run[0].i)} cy={y(run[0].v)} r={4} fill="var(--viz-series)" stroke="var(--card)" strokeWidth={2} />
          ))}
          {points.map((p, i) =>
            i % labelEvery === 0 ? (
              <text key={p.key} x={x(i)} y={height - 5} textAnchor={i === points.length - 1 && points.length > 1 ? 'end' : i === 0 ? 'start' : 'middle'} fontSize="10" fill="var(--muted-foreground)">{p.axis}</text>
            ) : null,
          )}
          {hover !== null && (
            <g>
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--viz-target)" strokeWidth={1} />
              {points[hover].value !== null && (
                <circle cx={x(hover)} cy={y(points[hover].value as number)} r={4.5} fill="var(--viz-series)" stroke="var(--card)" strokeWidth={2} />
              )}
            </g>
          )}
        </svg>
      )}
      {hover !== null && points[hover] && <Tip x={x(hover)} width={width} lines={points[hover].tip} />}
    </div>
  )
}

/** The same numbers as a table, for screen readers and exact values. */
function TableView({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  const { t } = useTranslation()
  return (
    <details className="mt-2 text-[12px]">
      <summary className="cursor-pointer select-none text-[var(--muted-foreground)] hover:text-[var(--foreground)]">{t('progress.table')}</summary>
      <div className="mt-2 max-h-56 overflow-auto rounded-lg border border-[var(--border)]">
        <table className="w-full tabular-nums">
          <thead className="sticky top-0 bg-[var(--secondary)] text-left">
            <tr>{head.map(h => <th key={h} className="px-2.5 py-1 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map(row => (
              <tr key={String(row[0])} className="border-t border-[var(--border)]">
                {row.map((cell, i) => <td key={i} className="px-2.5 py-1">{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function Trend({ recent, earlier }: { recent: number; earlier: number }) {
  const { t } = useTranslation()
  if (recent < earlier) return <span className="inline-flex items-center gap-0.5 text-[var(--muted-foreground)]"><ArrowDownRight size={13} /><span className="max-sm:sr-only">{t('progress.fewer')}</span></span>
  if (recent > earlier) return <span className="inline-flex items-center gap-0.5 text-[var(--muted-foreground)]"><ArrowUpRight size={13} /><span className="max-sm:sr-only">{t('progress.more')}</span></span>
  return <span className="inline-flex items-center gap-0.5 text-[var(--muted-foreground)]"><Minus size={13} /><span className="max-sm:sr-only">{t('progress.same')}</span></span>
}

function Mastery({ grammar, lang }: { grammar: ProgressReport['grammar']; lang: LangCode }) {
  const { t } = useTranslation()
  const total = grammar.points.length
  if (!total) return <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.grammarEmpty')}</p>
  return (
    <>
      <div className="flex h-2.5 gap-[2px] overflow-hidden rounded-full" role="img" aria-label={MASTERY.map(s => `${t(`progress.status.${s}`)} ${grammar.counts[s] ?? 0}`).join(', ')}>
        {MASTERY.filter(s => grammar.counts[s]).map(s => (
          <span key={s} style={{ flexGrow: grammar.counts[s], background: `var(--viz-m-${s})` }} />
        ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
        {MASTERY.map(s => (
          <li key={s} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: `var(--viz-m-${s})` }} />
            {t(`progress.status.${s}`)} <span className="tabular-nums text-[var(--muted-foreground)]">{grammar.counts[s] ?? 0}</span>
          </li>
        ))}
      </ul>
      <ul className="mt-3 max-h-72 divide-y divide-[var(--border)] overflow-auto rounded-xl border border-[var(--border)]">
        {grammar.points.map(point => (
          <li key={point.point} className="flex items-center gap-3 px-3 py-2 text-[12.5px]">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: `var(--viz-m-${point.status})` }} />
            <span className="min-w-0 flex-1">
              <span className="block">{point.point}</span>
              <span className="block truncate text-[11.5px] text-[var(--muted-foreground)]">
                {point.seen_in.map(where => (where === 'drill' ? t('progress.drill') : where)).join(' · ')}
              </span>
            </span>
            <span className="shrink-0 text-[11.5px] text-[var(--muted-foreground)]">
              {t(`progress.status.${point.status}`)}
              {point.score !== null && <span className="ml-1 tabular-nums">{Math.round(point.score * 100)}%</span>}
            </span>
            {point.status !== 'mastered' && (
              <Link
                href={`/languages/${lang}?tab=plan&drillTopic=${encodeURIComponent(point.point)}`}
                className="shrink-0 rounded-md border border-[var(--border)] px-2 py-0.5 text-[11.5px] font-medium hover:bg-[var(--muted)]"
              >
                {t('mistakes.drill')}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}

export default function Progress({ lang }: { lang: LangCode }) {
  const { t, i18n } = useTranslation()
  // Each answer remembers its language, so switching languages shows the loader
  // instead of the previous language's numbers.
  const [loaded, setLoaded] = useState<{ lang: LangCode; report: ProgressReport | null; failed: boolean } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getProgress(lang, controller.signal)
      .then(report => setLoaded({ lang, report, failed: false }))
      .catch(() => { if (!controller.signal.aborted) setLoaded({ lang, report: null, failed: true }) })
    return () => controller.abort()
  }, [lang])

  const current = loaded?.lang === lang ? loaded : null
  const report = current?.report ?? null
  const failed = current?.failed ?? false

  if (failed) return <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13.5px] text-[var(--muted-foreground)]">{t('progress.failed')}</p>
  if (!report) return <div className="h-64 animate-pulse rounded-2xl bg-[var(--secondary)]" aria-busy="true" />

  const locale = i18n.language
  const { activity, retention, growth, forecast, grammar, mistakes, listening, schedule } = report
  const hours = activity.minutes_total >= 90 ? t('progress.hours', { n: Math.round(activity.minutes_total / 6) / 10 }) : t('progress.minutes', { n: activity.minutes_total })

  const dayPoints: Point[] = activity.days.map(d => ({
    key: d.date,
    axis: shortDate(d.date, locale),
    value: d.reviews,
    tip: [shortDate(d.date, locale), t('progress.tipReviews', { n: d.reviews }), t('progress.tipNew', { n: d.new }), t('progress.minutes', { n: Math.round(d.minutes) })],
  }))
  const retentionPoints: Point[] = retention.weeks.map(w => ({
    key: w.week,
    axis: shortDate(w.week, locale),
    value: w.rate,
    tip: [t('progress.weekOf', { date: shortDate(w.week, locale) }), w.rate === null ? t('progress.noTests') : t('progress.tipRetention', { percent: percent(w.rate), passed: w.passed, total: w.total })],
  }))
  const growthPoints: Point[] = growth.weeks.map(w => ({
    key: w.week,
    axis: shortDate(w.week, locale),
    value: w.words,
    tip: [t('progress.weekOf', { date: shortDate(w.week, locale) }), t('progress.tipWords', { n: w.words })],
  }))
  const forecastPoints: Point[] = forecast.days.map((d, i) => ({
    key: d.date,
    axis: i === 0 ? t('progress.today') : shortDate(d.date, locale),
    value: d.due,
    tip: [i === 0 ? t('progress.today') : shortDate(d.date, locale), t('progress.tipDue', { n: d.due })],
  }))
  const hasRetention = retention.weeks.some(w => w.rate !== null)

  return (
    <div className="dg-viz flex flex-col gap-4">
      <style>{VIZ_STYLE}</style>
      <div className={`grid grid-cols-2 gap-3 ${listening.sentences ? 'md:grid-cols-5' : 'md:grid-cols-4'}`}>
        <Tile label={t('progress.streak')} value={String(activity.streak)} sub={t('progress.bestStreak', { n: activity.best_streak })} />
        <Tile label={t('progress.words')} value={String(growth.words)} sub={t('progress.wordsSub', { mature: growth.mature, known: growth.known })} />
        <Tile label={t('progress.retention')} value={percent(retention.recent.rate)} sub={retention.recent.total ? t('progress.retentionSub', { n: retention.recent.total }) : t('progress.retentionNone')} />
        <Tile label={t('progress.time')} value={hours} sub={t('progress.timeSub', { days: activity.study_days, reviews: activity.reviews_total })} />
        {listening.sentences > 0 && (
          <Tile label={t('progress.listening')} value={percent(listening.average)} sub={t('progress.listeningSub', { caught: listening.caught, total: listening.sentences })} />
        )}
      </div>

      <Card title={t('progress.activity')} note={t('progress.activityNote')}>
        {activity.days.some(d => d.reviews) ? (
          <>
            <Bars points={dayPoints} label={t('progress.activity')} />
            <TableView head={[t('progress.date'), t('Review'), t('progress.new'), t('progress.minutesHead')]} rows={activity.days.filter(d => d.reviews).map(d => [d.date, d.reviews, d.new, d.minutes])} />
          </>
        ) : (
          <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.activityEmpty')}</p>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card
          title={t('progress.retentionTitle')}
          note={t('progress.retentionNote', { young: percent(retention.young.rate), mature: percent(retention.mature.rate) })}
        >
          {hasRetention ? (
            <Line points={retentionPoints} label={t('progress.retentionTitle')} share target={retention.target} targetLabel={t('progress.target', { percent: Math.round(retention.target * 100) })} />
          ) : (
            <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.retentionEmpty')}</p>
          )}
          {hasRetention && <TableView head={[t('progress.week'), t('progress.retention'), t('progress.tests')]} rows={retention.weeks.filter(w => w.total).map(w => [w.week, percent(w.rate), w.total])} />}
        </Card>
        <Card title={t('progress.growth')} note={t('progress.growthNote')}>
          {growthPoints.length ? (
            <Line points={growthPoints} label={t('progress.growth')} area />
          ) : (
            <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.growthEmpty')}</p>
          )}
        </Card>
      </div>

      <Card title={t('progress.forecast')} note={forecast.due_now ? t('progress.forecastNow', { n: forecast.due_now }) : t('progress.forecastNote')}>
        {forecast.days.some(d => d.due) ? (
          <Bars points={forecastPoints} height={120} label={t('progress.forecast')} />
        ) : (
          <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.forecastEmpty')}</p>
        )}
        {schedule && (
          <p className="mt-2 text-[12px] text-[var(--muted-foreground)]">
            {schedule.personal
              ? t('progress.schedulePersonal', { reviews: schedule.fitted_reviews })
              : t('progress.scheduleDefault', { needed: schedule.needed, reviews: schedule.reviews })}
          </p>
        )}
      </Card>

      <Card title={t('progress.grammar')} note={t('progress.grammarNote')}>
        <Mastery grammar={grammar} lang={lang} />
        {grammar.areas.length > 0 && (
          <>
            <h4 className="mb-1.5 mt-4 text-[12.5px] font-semibold">{t('progress.areas')}</h4>
            <ul className="space-y-1 text-[12.5px]">
              {grammar.areas.map(area => (
                <li key={area.type} className="flex items-center gap-3">
                  <span className="w-24 shrink-0 sm:w-32">{t(`mistake.${area.type}`)}</span>
                  <span className="whitespace-nowrap tabular-nums text-[var(--muted-foreground)]">{t('progress.areaCount', { recent: area.recent, total: area.total })}</span>
                  <span className="ml-auto text-[11.5px]"><Trend recent={area.recent} earlier={area.earlier} /></span>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>

      <Card
        title={t('progress.mistakes')}
        note={mistakes.total ? t('progress.mistakesNote', { n: mistakes.total }) : t('progress.mistakesEmpty')}
        action={mistakes.total ? <Link href={`/languages/${lang}?tab=mistakes`} className="text-[12px] text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline">{t('progress.allMistakes')}</Link> : undefined}
      >
        {mistakes.repeated.length > 0 ? (
          <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
            {mistakes.repeated.map(item => (
              <li key={`${item.right}-${item.type}`} className="flex items-center gap-3 px-3 py-2 text-[12.5px]">
                <span className="min-w-0 flex-1">
                  <span lang={lang} className="text-[var(--dt-good)]">{item.right}</span>
                  <span className="ml-2 text-[var(--muted-foreground)]">
                    {t('progress.insteadOf')} <span lang={lang} className="line-through">{item.wrong.slice(0, 3).join(', ')}</span>
                  </span>
                </span>
                <span className="shrink-0 rounded bg-[var(--muted)] px-1.5 py-px text-[10.5px] uppercase tracking-wide text-[var(--muted-foreground)]">{t(`mistake.${item.type}`)}</span>
                <span className="shrink-0 tabular-nums text-[var(--muted-foreground)]">×{item.count}</span>
              </li>
            ))}
          </ul>
        ) : mistakes.total ? (
          <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('progress.noRepeats')}</p>
        ) : null}
      </Card>
    </div>
  )
}
