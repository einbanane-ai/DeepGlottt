import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  apiFetch: vi.fn(),
  converse: vi.fn(),
  getUserMedia: vi.fn(),
}))
vi.mock('@/shared/api/client', async original => ({ ...(await original<object>()), apiFetch: api.apiFetch }))
vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/languages/fr',
}))
vi.mock('@/features/languages/api', async original => ({
  ...(await original<object>()),
  converse: api.converse,
  getPersonas: vi.fn().mockResolvedValue({ personas: [] }),
  getAiStatus: vi.fn().mockResolvedValue({ tutor: null }),
}))

import Conversation from '@/features/languages/components/Conversation'
import ExerciseSet from '@/features/languages/components/ExerciseSet'
import HandsFree from '@/features/languages/components/HandsFree'
import { articleFor } from '@/features/languages/components/WordFace'
import { confirmAction } from '@/shared/ui/confirm'
import { outbox, recordOfflineRating, syncOutbox } from '@/features/languages/offline'
import type { QueueCard, Word } from '@/features/languages/api'
import { initI18n } from '@/i18n/init'

initI18n('en')
beforeEach(() => {
  window.localStorage.clear()
  window.sessionStorage.clear()
  Element.prototype.scrollIntoView = vi.fn()
})
afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

const rating = { lang: 'fr' as const, lexeme_id: 'fr:eau', rating: 3 as const, duration_ms: 900, reviewed_at: '2026-12-20T10:00:00Z' }

describe('offline ratings', () => {
  it.each([401, 403, 429, 503])('stay on the device when the server answers %s', async status => {
    recordOfflineRating(rating)
    api.apiFetch.mockResolvedValue(new Response('{}', { status }))
    expect(await syncOutbox()).toBe(0)
    expect(outbox()).toHaveLength(1)
  })

  it('leave once accepted, or refused for good', async () => {
    recordOfflineRating(rating)
    recordOfflineRating({ ...rating, lexeme_id: 'fr:gone' })
    api.apiFetch.mockResolvedValueOnce(new Response('{}', { status: 200 })).mockResolvedValueOnce(new Response('{}', { status: 404 }))
    expect(await syncOutbox()).toBe(1)
    expect(outbox()).toHaveLength(0)
  })
})

it('an answer to a conversation that was closed is dropped', async () => {
  let answer!: (value: object) => void
  api.converse.mockReturnValueOnce(new Promise(resolve => { answer = resolve }))
  render(<Conversation lang="fr" />)
  fireEvent.click(screen.getAllByRole('button')[0])
  fireEvent.click(await screen.findByRole('button', { name: /New conversation|New topic/i }))
  await act(async () => answer({ reply: 'Bonjour trop tard', corrections: [], translation: '' }))
  expect(screen.queryByText('Bonjour trop tard')).toBeNull()
})

it('says so when exercises could not be checked', async () => {
  render(<ExerciseSet lang="fr" exercises={[{ type: 'fill', prompt: '___', answer: 'x' }]} onCheck={() => Promise.reject(new Error('No connection'))} />)
  fireEvent.click(screen.getByRole('button', { name: 'Check' }))
  expect((await screen.findByRole('alert')).textContent).toBe('No connection')
})

it('switches the microphone off when hands-free was closed while asking for it', async () => {
  let allow!: (stream: object) => void
  const stop = vi.fn()
  vi.stubGlobal('MediaRecorder', class {})
  vi.stubGlobal('isSecureContext', true)
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: () => new Promise(resolve => { allow = resolve }) } })
  const card = { id: 'fr:eau', word: 'eau', lang: 'fr', glosses: [{ text: 'water', tags: [] }] } as unknown as QueueCard
  const view = render(<HandsFree lang="fr" card={card} remaining={1} turn={0} onRate={() => undefined} onStop={() => undefined} />)
  view.unmount()
  await act(async () => allow({ getTracks: () => [{ stop }] }))
  await waitFor(() => expect(stop).toHaveBeenCalled())
  vi.unstubAllGlobals()
})

it.each([
  ['eau', 'f', "l'"],
  ['homme', 'm', "l'"],
  ['héros', 'm', 'le'],
  ['héroïne', 'f', "l'"],
  ['hallucination', 'f', "l'"],
  ['yaourt', 'm', 'le'],
])('French article of %s', (word, gender, article) => {
  expect(articleFor({ word, gender, pos: 'noun', lang: 'fr' } as Word)).toBe(article)
})

describe('asking before deleting', () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
  })
  it.each([['Delete', true], ['Cancel', false]])('%s answers %s and closes', async (label, expected) => {
    const answer = confirmAction('Delete this book?')
    fireEvent.click(screen.getByRole('button', { name: label }))
    expect(await answer).toBe(expected)
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })
})

it('Enter that confirms a kanji conversion does not send the message', async () => {
  api.converse.mockResolvedValue({ reply: 'はい', corrections: [], translation: '' })
  render(<Conversation lang="ja" />)
  fireEvent.click(screen.getAllByRole('button')[0])
  const field = await screen.findByRole('textbox')
  await waitFor(() => expect(field).not.toBeDisabled())
  const before = api.converse.mock.calls.length
  fireEvent.change(field, { target: { value: '日本' } })
  fireEvent.keyDown(field, { key: 'Enter', isComposing: true, keyCode: 229 })
  expect(api.converse.mock.calls.length).toBe(before)
  fireEvent.keyDown(field, { key: 'Enter' })
  await waitFor(() => expect(api.converse.mock.calls.length).toBe(before + 1))
})
