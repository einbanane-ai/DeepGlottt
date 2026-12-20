import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const apiFetch = vi.fn()
vi.mock('@/shared/api/client', () => ({ apiFetch: (...args: unknown[]) => apiFetch(...args) }))

import {
  loadPack,
  outbox,
  recordOfflineRating,
  refreshPack,
  savePack,
  syncOutbox,
  type OfflineCard,
} from '@/features/languages/offline'

const card = (id: string): OfflineCard =>
  ({ id, lang: 'de', word: id, rank: 1, pos: 'noun', glosses: [], card: null, is_new: true }) as OfflineCard

function rating(id: string, at: string) {
  return { lang: 'de' as const, lexeme_id: id, rating: 3 as const, duration_ms: 1000, reviewed_at: at }
}

describe('offline reviews', () => {
  beforeEach(() => {
    window.localStorage.clear()
    apiFetch.mockReset()
  })
  afterEach(() => window.localStorage.clear())

  it('takes a rated card out of its pack and keeps the rating for later', () => {
    savePack({ lang: 'de', saved_at: '2026-11-24T00:00:00Z', cards: [card('a'), card('b')] })
    recordOfflineRating(rating('a', '2026-11-24T03:10:00Z'))

    expect(loadPack('de')?.cards.map(c => c.id)).toEqual(['b'])
    expect(outbox()).toEqual([rating('a', '2026-11-24T03:10:00Z')])
  })

  it('sends ratings in order with their times and stops while still offline', async () => {
    recordOfflineRating(rating('a', '2026-11-24T03:10:00Z'))
    recordOfflineRating(rating('b', '2026-11-24T03:11:00Z'))
    apiFetch.mockResolvedValueOnce(new Response('{}', { status: 200 })).mockRejectedValueOnce(new TypeError('offline'))

    expect(await syncOutbox()).toBe(1)
    const body = JSON.parse(apiFetch.mock.calls[0][1].body)
    expect(apiFetch.mock.calls[0][0]).toBe('/api/languages/de/review')
    expect(body).toMatchObject({ lexeme_id: 'a', rating: 3, reviewed_at: '2026-11-24T03:10:00Z' })
    expect(outbox().map(r => r.lexeme_id)).toEqual(['b'])

    // Back online: the rest goes; a refused rating (e.g. too old) is dropped, not retried forever.
    apiFetch.mockResolvedValueOnce(new Response('{"detail":"too old"}', { status: 400 }))
    expect(await syncOutbox()).toBe(0)
    expect(outbox()).toEqual([])
  })

  it('keeps ratings when the server errors', async () => {
    recordOfflineRating(rating('a', '2026-11-24T03:10:00Z'))
    apiFetch.mockResolvedValueOnce(new Response('', { status: 502 }))
    expect(await syncOutbox()).toBe(0)
    expect(outbox()).toHaveLength(1)
  })

  it('refreshes the pack while online and keeps the old one when offline', async () => {
    apiFetch.mockResolvedValueOnce(
      new Response(JSON.stringify({ lang: 'de', saved_at: 'now', cards: [card('x')] }), { status: 200 }),
    )
    await refreshPack('de')
    expect(loadPack('de')?.cards.map(c => c.id)).toEqual(['x'])

    apiFetch.mockRejectedValueOnce(new TypeError('offline'))
    await refreshPack('de')
    expect(loadPack('de')?.cards.map(c => c.id)).toEqual(['x'])
  })
})
