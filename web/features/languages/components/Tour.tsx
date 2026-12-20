'use client'

import { useEffect, useRef, useState } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { ChevronLeft, ChevronRight, Sparkles, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { endTour, nextStep, previousStep, skipStep, useTour } from '../tour'

const CARD_W = 340
const CARD_H_EST = 210
const PAD = 8
const ATTEMPTS = 30 // × 100 ms: pages that load their data first get three seconds
const GAP = 14

type Found = { key: string; rect: DOMRect | null }

/**
 * The first-run tour overlay. Mounted once in the workspace layout so it survives
 * navigation: each step opens its page, waits for the element it explains, dims the rest
 * of the screen and puts a short card next to it. If the element never shows up (a page
 * still loading, a narrow screen hiding it), the card shows centered instead.
 */
export default function Tour() {
  const { t } = useTranslation()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const { steps, index, lang } = useTour()
  const step = index >= 0 ? steps[index] : null
  const href = step ? step.href(lang) : null
  // Only the path and the tab matter: the app adds its own parameters (the workspace).
  const tab = searchParams?.get('tab') ?? ''
  const here = `${pathname}${tab ? `?tab=${tab}` : ''}`
  const arrived = href !== null && here === href
  const wantKey = step && arrived ? `${step.id}@${here}` : null

  const [found, setFound] = useState<Found | null>(null)
  if (found && found.key !== wantKey) setFound(null)

  // Open the step's page once per step (not on every pathname change).
  const opened = useRef<string | null>(null)
  useEffect(() => {
    if (!step || !href) {
      opened.current = null
      return
    }
    if (opened.current === step.id) return
    opened.current = step.id
    if (here !== href) router.push(href)
  }, [step, href, here, router])

  // Find the element, scroll it into view and measure it.
  useEffect(() => {
    if (!step || !wantKey) return
    let cancelled = false
    let attempt = 0
    let timer = 0
    const look = () => {
      if (cancelled) return
      const el = document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)
      if (el && el.getClientRects().length > 0) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })
        timer = window.setTimeout(() => {
          if (!cancelled) setFound({ key: wantKey, rect: el.getBoundingClientRect() })
        }, 250)
        return
      }
      attempt += 1
      if (attempt < ATTEMPTS) timer = window.setTimeout(look, 100)
      else if (step.optional) skipStep()
      else setFound({ key: wantKey, rect: null })
    }
    timer = window.setTimeout(look, 0)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [step, wantKey])

  // Follow the element when the window resizes or the page scrolls.
  useEffect(() => {
    if (!step || !wantKey) return
    const remeasure = () => {
      const el = document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)
      if (el) setFound({ key: wantKey, rect: el.getBoundingClientRect() })
    }
    window.addEventListener('resize', remeasure)
    window.addEventListener('scroll', remeasure, true)
    return () => {
      window.removeEventListener('resize', remeasure)
      window.removeEventListener('scroll', remeasure, true)
    }
  }, [step, wantKey])

  // Keys: Esc ends the tour, arrows move through it.
  useEffect(() => {
    if (!step) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        endTour()
      } else if (e.key === 'ArrowRight') {
        e.preventDefault()
        nextStep()
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault()
        previousStep()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step])

  if (!step || !found) return null

  const width = Math.min(CARD_W, window.innerWidth - 32)
  const rect = found.rect
  let top: number
  let left: number
  if (rect) {
    const below = rect.bottom + PAD + GAP
    top = below + CARD_H_EST <= window.innerHeight - 16 ? below : Math.max(16, rect.top - PAD - GAP - CARD_H_EST)
    left = Math.max(16, Math.min(rect.left, window.innerWidth - width - 16))
  } else {
    top = Math.max(16, window.innerHeight / 2 - CARD_H_EST / 2)
    left = (window.innerWidth - width) / 2
  }
  const isFirst = index === 0
  const isLast = index === steps.length - 1

  return (
    <div className="fixed inset-0 z-[9999]" data-testid="tour">
      {/* The dimmed screen catches clicks: the tour is short and Skip is always there. */}
      {rect ? (
        <div
          aria-hidden
          className="absolute rounded-xl ring-2 ring-[var(--primary)] transition-all duration-300"
          style={{
            left: rect.left - PAD,
            top: rect.top - PAD,
            width: rect.width + PAD * 2,
            height: rect.height + PAD * 2,
            boxShadow: '0 0 0 9999px rgba(0,0,0,0.45)',
          }}
        />
      ) : (
        <div aria-hidden className="absolute inset-0 bg-black/45" />
      )}
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        className="absolute overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--card)] shadow-[0_24px_60px_-12px_rgba(0,0,0,0.35)]"
        style={{ top, left, width }}
      >
        <div className="h-1 w-full bg-[var(--muted)]">
          <div className="h-full bg-[var(--primary)] transition-all duration-500" style={{ width: `${((index + 1) / steps.length) * 100}%` }} />
        </div>
        <div className="px-5 pb-3 pt-4">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--muted)] px-2.5 py-1 text-[11px] font-medium text-[var(--muted-foreground)]">
              <Sparkles size={12} /> {t('tour.step', { current: index + 1, total: steps.length })}
            </span>
            <button
              type="button"
              onClick={endTour}
              aria-label={t('tour.skip')}
              className="rounded-md p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <X size={14} />
            </button>
          </div>
          <h2 id="tour-title" className="mb-1.5 text-[15px] font-semibold text-[var(--foreground)]">
            {t(step.titleKey)}
          </h2>
          <p className="text-[13px] leading-relaxed text-[var(--muted-foreground)]">{t(step.bodyKey)}</p>
        </div>
        <div className="flex items-center justify-between gap-2 border-t border-[var(--border)] px-5 py-3">
          <button
            type="button"
            onClick={previousStep}
            disabled={isFirst}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[12.5px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft size={14} /> {t('Back')}
          </button>
          {!isLast && (
            <button type="button" onClick={endTour} className="text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
              {t('tour.skip')}
            </button>
          )}
          <button
            type="button"
            onClick={nextStep}
            autoFocus
            className="inline-flex items-center gap-1 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90"
          >
            {isLast ? t('tour.done') : t('Next')} {!isLast && <ChevronRight size={14} />}
          </button>
        </div>
      </div>
    </div>
  )
}
