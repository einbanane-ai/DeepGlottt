/**
 * Offline reviews: cards kept on the device for when the server can't be reached
 * (the Pi's nightly halt, no connection), and the ratings given meanwhile.
 *
 * While online the Review tab saves a pack per language (cards due in the next 24 h
 * plus today's new words, from GET /{lang}/offline-pack). The offline page reviews
 * from those packs and puts each rating in an outbox with the time it was given;
 * the outbox is sent (POST /{lang}/review with reviewed_at) as soon as the server
 * answers again, and the server applies the ratings at their real times.
 */
import { browserStorage } from '@/shared/storage'
import { apiFetch } from '@/shared/api/client'
import type { LangCode, Word } from './api'

export type OfflineCard = Word & { is_new: boolean }

export interface OfflinePack {
  lang: LangCode
  saved_at: string
  cards: OfflineCard[]
}

export interface OfflineRating {
  lang: LangCode
  lexeme_id: string
  rating: 1 | 2 | 3 | 4
  duration_ms: number
  reviewed_at: string
}

const PACK_PREFIX = 'deepglottt:offline-pack:'
const OUTBOX = 'deepglottt:offline-outbox'

function read<T>(name: string): T | null {
  const raw = browserStorage.readRaw('local', name)
  if (!raw) return null
  try {
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

function write(name: string, value: unknown): void {
  browserStorage.writeRaw('local', name, JSON.stringify(value))
}

export function loadPack(lang: LangCode): OfflinePack | null {
  const pack = read<OfflinePack>(PACK_PREFIX + lang)
  return pack && Array.isArray(pack.cards) ? pack : null
}

export function loadPacks(langs: readonly LangCode[]): OfflinePack[] {
  return langs.map(loadPack).filter((pack): pack is OfflinePack => !!pack && pack.cards.length > 0)
}

export function savePack(pack: OfflinePack): void {
  write(PACK_PREFIX + pack.lang, pack)
}

/** Take a reviewed card out of its pack so it isn't shown again offline. */
export function dropFromPack(lang: LangCode, lexemeId: string): void {
  const pack = loadPack(lang)
  if (!pack) return
  savePack({ ...pack, cards: pack.cards.filter(card => card.id !== lexemeId) })
}

/** Fetch a fresh pack while online (failures are fine: the old pack stays). */
export async function refreshPack(lang: LangCode): Promise<void> {
  try {
    // Not imported from ./api on purpose: this module also loads in the root app shell.
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
    const response = await apiFetch(
      `/api/languages/${lang}/offline-pack?tz=${encodeURIComponent(tz)}`,
      { cache: 'no-store' },
    )
    if (response.ok) savePack((await response.json()) as OfflinePack)
  } catch {
    /* offline: keep what we have */
  }
}

/**
 * A string that changes whenever the saved packs or the outbox change: a stable
 * snapshot for useSyncExternalStore (raw storage values, compared by value).
 */
export function storageSnapshot(langs: readonly LangCode[]): string {
  return [...langs.map(lang => browserStorage.readRaw('local', PACK_PREFIX + lang) ?? ''), browserStorage.readRaw('local', OUTBOX) ?? ''].join('\u0000')
}

/** Notifies when another tab changes the saved packs or outbox. */
export function subscribeStorage(onChange: () => void): () => void {
  window.addEventListener('storage', onChange)
  return () => window.removeEventListener('storage', onChange)
}

export function outbox(): OfflineRating[] {
  return read<OfflineRating[]>(OUTBOX) ?? []
}

export function recordOfflineRating(rating: OfflineRating): void {
  write(OUTBOX, [...outbox(), rating])
  dropFromPack(rating.lang, rating.lexeme_id)
}

let syncing: Promise<number> | null = null

/**
 * Send the saved ratings in the order they were given. Stops at the first network
 * failure (still offline) and keeps the rest; a rating the server refuses (e.g. too
 * old, word gone) is dropped. Returns how many were sent.
 */
export function syncOutbox(): Promise<number> {
  syncing ??= (async () => {
    let sent = 0
    try {
      for (const item of outbox()) {
        let response: Response
        try {
          response = await apiFetch(`/api/languages/${item.lang}/review`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              lexeme_id: item.lexeme_id,
              rating: item.rating,
              duration_ms: item.duration_ms,
              reviewed_at: item.reviewed_at,
            }),
          })
        } catch {
          break // still offline
        }
        // Struggling, or signed out, or asked to slow down: keep the ratings and try again later.
        if (response.status >= 500 || [401, 403, 408, 429].includes(response.status)) break
        write(OUTBOX, outbox().filter(r => !(r.lexeme_id === item.lexeme_id && r.reviewed_at === item.reviewed_at)))
        if (response.ok) sent += 1
      }
    } finally {
      syncing = null
    }
    return sent
  })()
  return syncing
}
