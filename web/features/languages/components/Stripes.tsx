'use client'

import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { Tooltip } from '@/shared/ui/Tooltip'
import { languageName, type Badge, type BadgeRank, type LangCode } from '../api'

// The Mac pet draws the same flags and borders (apps/mac/Pet.swift): change both.
const FLAGS: Record<LangCode, { colors: string[]; upright?: boolean; disc?: string }> = {
  de: { colors: ['#1b1b1f', '#dd1f26', '#ffce00'] },
  fr: { colors: ['#1f3f95', '#ffffff', '#e1303d'], upright: true },
  pl: { colors: ['#ffffff', '#dc143c'] },
  ja: { colors: ['#ffffff'], disc: '#bc002d' },
  nl: { colors: ['#ae1c28', '#ffffff', '#21468b'] },
}

export const RANK_BORDER: Record<BadgeRank, string> = {
  plain: '#5b6470',
  bronze: '#b5682c',
  silver: '#c9d1db',
  gold: '#f5c542',
  diamond: '#5fe0f5',
}

export const STRIPE = { width: 15, height: 10 }

/** One stripe, 15 × 10, drawn at (x, y) of the surrounding svg. */
export function Stripe({ code, rank, x = 0, y = 0 }: { code: LangCode; rank: BadgeRank; x?: number; y?: number }) {
  const flag = FLAGS[code]
  const [w, h] = [STRIPE.width - 3, STRIPE.height - 3]
  const n = flag.colors.length
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect width={STRIPE.width} height={STRIPE.height} rx="1.6" fill={RANK_BORDER[rank]} stroke="#1b1b1f" strokeWidth="0.5" />
      {flag.colors.map((color, i) => (
        <rect
          key={i}
          x={1.5 + (flag.upright ? (i * w) / n : 0)}
          y={1.5 + (flag.upright ? 0 : (i * h) / n)}
          width={flag.upright ? w / n : w}
          height={flag.upright ? h : h / n}
          fill={color}
        />
      ))}
      {flag.disc && <circle cx={STRIPE.width / 2} cy={STRIPE.height / 2} r="2.1" fill={flag.disc} />}
      {/* The top rank has a double border. */}
      {rank === 'diamond' && <rect x="1.5" y="1.5" width={w} height={h} fill="none" stroke="#fff" strokeWidth="0.8" />}
    </g>
  )
}

/** Where each stripe sits on the pet's chest (its 128 × 128 drawing): rows of three, centred. */
export function rackSpots(count: number): { x: number; y: number }[] {
  return Array.from({ length: count }, (_, i) => {
    const row = Math.floor(i / 3)
    const inRow = Math.min(3, count - row * 3)
    const width = inRow * STRIPE.width + (inRow - 1) * 1.5
    return { x: 64 - width / 2 + (i % 3) * (STRIPE.width + 1.5), y: 91 + row * (STRIPE.height + 1.5) }
  })
}

/** The stripes next to the pet, large enough to read, each explained and leading to its progress. */
export default function StripeRow({ badges, name }: { badges: Badge[]; name: string }) {
  const { t, i18n } = useTranslation()
  if (!badges.length) return null
  return (
    <ul aria-label={t('badge.list', { name })} className="mt-2.5 flex flex-wrap gap-2">
      {badges.map(badge => {
        const label = `${languageName(badge.code, i18n.language)} · ${t(`badge.rank.${badge.rank}`)}`
        const detail = [
          t('badge.streak', { streak: badge.streak, best: badge.best }),
          badge.next && t('badge.next', { rank: t(`badge.rank.${badge.next.rank}`), days: badge.next.days }),
        ].filter(Boolean).join('. ')
        return (
          <li key={badge.code}>
            <Tooltip label={label} description={detail}>
              <Link href={`/languages/${badge.code}?tab=progress`} aria-label={label} className="block rounded-[4px] transition-transform hover:-translate-y-0.5">
                <svg viewBox="-0.3 -0.3 15.6 10.6" className="block h-[22px] w-[33px]" aria-hidden>
                  <Stripe code={badge.code} rank={badge.rank} />
                </svg>
              </Link>
            </Tooltip>
          </li>
        )
      })}
    </ul>
  )
}
