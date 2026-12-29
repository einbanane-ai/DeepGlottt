'use client'

import { useSyncExternalStore } from 'react'
import { browserStorage } from '@/shared/storage'
import { getOverview } from './api'

/**
 * The first-run tour: a few steps that move through the app and point at the part each
 * one explains. It starts once, after the welcome setup, and can be replayed from the
 * guide. The overlay (components/Tour.tsx) owns navigation and drawing; this module only
 * holds which step is open.
 */

export type TourStep = {
  id: string
  /** Where the step happens; language steps use the learner's first active language. */
  href: (lang: string) => string
  /** `data-tour` value of the element to point at. Missing: the card shows centered. */
  target: string
  titleKey: string
  bodyKey: string
  needsLanguage?: boolean
  /** Only on screen sometimes (a touch device, a card due): skipped when it isn't there. */
  optional?: boolean
}

const lang = (code: string, tab?: string) => `/languages/${code}${tab ? `?tab=${tab}` : ''}`

const step = (
  id: string,
  href: TourStep['href'],
  target: string,
  extra: Partial<TourStep> = {},
): TourStep => ({ id, href, target, titleKey: `tour.${id}.title`, bodyKey: `tour.${id}.body`, ...extra })
const home = () => '/languages'
const inLanguage = { needsLanguage: true }

export const TOUR_STEPS: TourStep[] = [
  // The dashboard
  step('today', home, 'tour-today'),
  step('pet', home, 'tour-pet'),
  step('ai', home, 'tour-ai', { optional: true }),
  step('tools', home, 'tour-tools'),
  step('install', home, 'tour-install', { optional: true }),
  step('languages', home, 'tour-language', inLanguage),
  // Inside a language
  step('review', code => lang(code), 'tour-tabs', inLanguage),
  step('card', code => lang(code), 'tour-card', { ...inLanguage, optional: true }),
  step('plan', code => lang(code, 'plan'), 'tour-section-plan', inLanguage),
  step('talk', code => lang(code, 'talk'), 'tour-tab-talk', inLanguage),
  step('read', code => lang(code, 'read'), 'tour-tab-read', inLanguage),
  step('listen', code => lang(code, 'listen'), 'tour-tab-listen', inLanguage),
  step('course', code => lang(code, 'course'), 'tour-section-course', inLanguage),
  step('words', code => lang(code, 'words'), 'tour-tab-review', inLanguage),
  step('progress', code => lang(code, 'progress'), 'tour-tab-progress', inLanguage),
  step('mistakes', code => lang(code, 'mistakes'), 'tour-tab-mistakes', inLanguage),
  step('settings', code => lang(code, 'settings'), 'tour-tab-settings', inLanguage),
  // The rest of the app
  step('calendar', () => '/calendar', 'tour-calendar'),
  step('guide', () => '/languages/guide', 'tour-replay'),
]

export const TOUR_DONE_KEY = 'deepglottt.tourDone'

type TourState = { steps: TourStep[]; index: number; lang: string; direction: 1 | -1 }

const IDLE: TourState = { steps: [], index: -1, lang: '', direction: 1 }
let state: TourState = IDLE
const listeners = new Set<() => void>()

function set(next: TourState) {
  state = next
  listeners.forEach(listener => listener())
}

function markDone() {
  try {
    browserStorage.writeRaw('local', TOUR_DONE_KEY, '1')
  } catch {
    // Storage blocked: the tour may start again after the next setup, which is harmless.
  }
}

export function tourSeen(): boolean {
  try {
    return browserStorage.readRaw('local', TOUR_DONE_KEY) === '1'
  } catch {
    return false
  }
}

export function stepsFor(code: string | null): TourStep[] {
  return TOUR_STEPS.filter(step => code || !step.needsLanguage)
}

/** Start at step one with the given language (null skips the language steps). */
export function beginTour(code: string | null) {
  set({ steps: stepsFor(code), index: 0, lang: code ?? '', direction: 1 })
}

/** Start the tour with the learner's first active language. */
export async function startTour() {
  let code: string | null = null
  try {
    const overview = await getOverview()
    code = overview.languages.find(row => row.profile.active)?.code ?? null
  } catch {
    // Without the overview the tour still covers chat, calendar and the guide.
  }
  beginTour(code)
}

export function nextStep() {
  if (state.index < 0) return
  if (state.index + 1 >= state.steps.length) endTour()
  else set({ ...state, index: state.index + 1, direction: 1 })
}

export function previousStep() {
  if (state.index > 0) set({ ...state, index: state.index - 1, direction: -1 })
}

/** Leave a step whose element is not on screen, the way the learner was going. */
export function skipStep() {
  if (state.direction < 0 && state.index > 0) previousStep()
  else nextStep()
}

export function endTour() {
  markDone()
  set(IDLE)
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function useTour(): TourState {
  return useSyncExternalStore(subscribe, () => state, () => IDLE)
}

/** Only for tests. */
export function resetTour() {
  set(IDLE)
}
