'use client'

import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import type { Badge, Overview } from '../api'
import StripeRow, { rackSpots, Stripe } from './Stripes'
import styles from './pet.module.css'

/** Reviews that fill the food bar for the day. */
export const DAILY_FOOD = 20

type Mood = 'new' | 'thriving' | 'content' | 'hungry' | 'sad' | 'asleep'

const BODY = ['#d4a72c', '#4f7fd6', '#d9534f', '#c2477a'] // de, fr, pl, ja: the brand mark

function daysSinceStudy(overview: Overview): number | null {
  const days = overview.activity.days
  for (let i = days.length - 1; i >= 0; i -= 1) {
    const total = Object.values(days[i].by_lang).reduce((a, b) => a + (b ?? 0), 0)
    if (total > 0) return days.length - 1 - i
  }
  return null
}

export function petMood(overview: Overview, hour = new Date().getHours()): Mood {
  const reviewsToday = overview.totals.reviews_today
  const since = daysSinceStudy(overview)
  if (since === null) return 'new'
  if (reviewsToday >= DAILY_FOOD) return hour >= 22 || hour < 6 ? 'asleep' : 'thriving'
  if (reviewsToday > 0) return 'content'
  if (since >= 2) return 'sad'
  if (hour >= 23 || hour < 6) return 'asleep'
  return hour >= 15 ? 'hungry' : 'content'
}

function PetSvg({ mood, streak, badges, hopping }: { mood: Mood; streak: number; badges: Badge[]; hopping: boolean }) {
  const spots = rackSpots(badges.length)
  const eyes =
    mood === 'asleep' ? (
      <g stroke="#1b1b1f" strokeWidth="3" strokeLinecap="round" fill="none">
        <path d="M44 62 q6 5 12 0" />
        <path d="M72 62 q6 5 12 0" />
      </g>
    ) : mood === 'sad' ? (
      <g fill="#1b1b1f">
        <ellipse cx="50" cy="63" rx="5" ry="6" />
        <ellipse cx="78" cy="63" rx="5" ry="6" />
        <path d="M42 54 l14 4 M86 54 l-14 4" stroke="#1b1b1f" strokeWidth="3" strokeLinecap="round" />
      </g>
    ) : mood === 'thriving' ? (
      <g stroke="#1b1b1f" strokeWidth="3.5" strokeLinecap="round" fill="none">
        <path d="M43 64 q7 -9 14 0" />
        <path d="M71 64 q7 -9 14 0" />
      </g>
    ) : (
      <g className={styles.blink} fill="#1b1b1f">
        <ellipse cx="50" cy="62" rx="5.5" ry={mood === 'hungry' ? 7.5 : 6.5} />
        <ellipse cx="78" cy="62" rx="5.5" ry={mood === 'hungry' ? 7.5 : 6.5} />
        <circle cx="52" cy="59" r="1.8" fill="#fff" />
        <circle cx="80" cy="59" r="1.8" fill="#fff" />
      </g>
    )
  const mouth =
    mood === 'sad' ? <path d="M54 84 q10 -8 20 0" stroke="#1b1b1f" strokeWidth="3" fill="none" strokeLinecap="round" />
      : mood === 'hungry' ? <ellipse cx="64" cy="82" rx="6" ry="7" fill="#1b1b1f" />
        : mood === 'asleep' ? <path d="M58 80 q6 3 12 0" stroke="#1b1b1f" strokeWidth="3" fill="none" strokeLinecap="round" />
          : <path d="M52 78 q12 12 24 0" stroke="#1b1b1f" strokeWidth="3.5" fill={mood === 'thriving' ? '#e35d6a' : 'none'} strokeLinecap="round" />
  const motion = hopping ? styles.hop : mood === 'hungry' ? styles.hungry : mood === 'sad' ? styles.sad : mood === 'asleep' ? styles.asleep : styles.bob
  return (
    <svg viewBox="0 0 128 128" className="h-full w-full overflow-visible" aria-hidden>
      <g className={motion}>
        <ellipse cx="64" cy="118" rx="34" ry="5" fill="#000" opacity="0.18" />
        {/* Body: the four language circles from the logo, squeezed into one round friend. */}
        <g opacity={mood === 'sad' ? 0.75 : 0.95}>
          <circle cx="64" cy="50" r="34" fill={BODY[0]} />
          <circle cx="84" cy="70" r="34" fill={BODY[1]} opacity="0.85" />
          <circle cx="64" cy="86" r="30" fill={BODY[2]} opacity="0.85" />
          <circle cx="44" cy="70" r="34" fill={BODY[3]} opacity="0.85" />
        </g>
        <ellipse cx="64" cy="72" rx="34" ry="30" fill="#fff" opacity="0.2" />
        <circle cx="38" cy="76" r="6" fill="#ff8a9a" opacity={mood === 'sad' ? 0.2 : 0.55} />
        <circle cx="90" cy="76" r="6" fill="#ff8a9a" opacity={mood === 'sad' ? 0.2 : 0.55} />
        {eyes}
        {mouth}
        {mood === 'sad' && <path d="M84 70 q3 6 0 10 q-3 -4 0 -10" fill="#7cc4ff" />}
        {badges.map((badge, i) => <Stripe key={badge.code} code={badge.code} rank={badge.rank} {...spots[i]} />)}
        {/* Days in a row over all languages: a cap at 7, a crown at 30. */}
        {streak >= 7 && streak < 30 && (
          <g strokeLinejoin="round">
            <path d="M40 31 L52 12 L90 20 L88 33 Q64 22 40 31 z" fill="#4f7fd6" stroke="#fff" strokeWidth="1.5" />
            <path d="M46 27 Q66 19 88 27" fill="none" stroke="#f5c542" strokeWidth="2" />
          </g>
        )}
        {streak >= 30 && (
          <path d="M44 22 l8 12 l12 -16 l12 16 l8 -12 l-2 18 h-36 z" fill="#f5c542" stroke="#b8860b" strokeWidth="1.5" />
        )}
      </g>
      {mood === 'asleep' && (
        <text x="96" y="30" className={styles.float} fill="currentColor" fontSize="16" fontWeight="700">z</text>
      )}
      {mood === 'thriving' && (
        <g fill="#f5c542">
          <path className={styles.sparkle} d="M18 30 l3 7 l7 3 l-7 3 l-3 7 l-3 -7 l-7 -3 l7 -3 z" />
          <path className={styles.sparkle} style={{ animationDelay: '0.6s' }} d="M108 22 l2 5 l5 2 l-5 2 l-2 5 l-2 -5 l-5 -2 l5 -2 z" />
        </g>
      )}
      {hopping && <text x="88" y="24" className={styles.float} fontSize="18">♥</text>}
    </svg>
  )
}

const SAYINGS = ['companion.say1', 'companion.say2', 'companion.say3', 'companion.say4']

/** A small companion that stays happy while the learning streak lives. */
export default function Companion({ overview }: { overview: Overview }) {
  const { t } = useTranslation()
  const [hopping, setHopping] = useState(false)
  const [saying, setSaying] = useState<string | null>(null)
  const name = overview.learner?.pet_name || 'Glotti'
  const streak = overview.activity.streak
  const badges = overview.badges ?? []
  const reviews = overview.totals.reviews_today
  const mood = useMemo(() => petMood(overview), [overview])
  const left = Math.max(0, DAILY_FOOD - reviews)
  const busiest = [...overview.languages]
    .filter(l => l.profile.active)
    .sort((a, b) => b.counts.due + b.counts.new_available - (a.counts.due + a.counts.new_available))[0]

  const line =
    saying ? t(saying, { name })
      : mood === 'new' ? t('companion.new', { name })
        : mood === 'thriving' ? t('companion.thriving', { name, days: streak })
          : mood === 'content' ? t('companion.content', { name, left })
            : mood === 'hungry' ? t('companion.hungry', { name, days: Math.max(streak, 1) })
              : mood === 'sad' ? t('companion.sad', { name })
                : t('companion.asleep', { name })

  return (
    <section data-tour="tour-pet" className="flex items-center gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4 sm:gap-6 sm:p-5">
      <button
        type="button"
        aria-label={t('companion.pet', { name })}
        onClick={() => {
          setHopping(true)
          setSaying(SAYINGS[Math.floor(Math.random() * SAYINGS.length)])
          window.setTimeout(() => setHopping(false), 650)
        }}
        className="h-24 w-24 shrink-0 text-[var(--muted-foreground)] sm:h-28 sm:w-28"
      >
        <PetSvg mood={mood} streak={streak} badges={badges} hopping={hopping} />
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <h2 className="text-[16px] font-semibold text-[var(--foreground)]">{name}</h2>
          <span className="text-[12px] text-[var(--muted-foreground)]">{t(`companion.mood.${mood}`)}</span>
        </div>
        <p className="mt-1 text-[13.5px] leading-snug text-[var(--foreground)]">{line}</p>
        <div className="mt-3 flex items-center gap-3">
          <div className="h-2 flex-1 overflow-hidden rounded-full bg-[var(--muted)]" role="meter" aria-valuemin={0} aria-valuemax={DAILY_FOOD} aria-valuenow={Math.min(reviews, DAILY_FOOD)} aria-label={t('companion.food')}>
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#d4a72c] via-[#d9534f] to-[#c2477a] transition-[width] duration-500"
              style={{ width: `${Math.min(100, (reviews / DAILY_FOOD) * 100)}%` }}
            />
          </div>
          <span className="shrink-0 text-[11.5px] tabular-nums text-[var(--muted-foreground)]">
            {Math.min(reviews, DAILY_FOOD)}/{DAILY_FOOD}
          </span>
          {busiest && left > 0 && mood !== 'asleep' && (
            <Link
              href={`/languages/${busiest.code}`}
              className="shrink-0 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[12px] font-medium text-[var(--primary-foreground)] hover:opacity-90"
            >
              {t('companion.feed')}
            </Link>
          )}
        </div>
        <StripeRow badges={badges} name={name} />
      </div>
    </section>
  )
}
