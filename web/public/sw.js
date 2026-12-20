/* DeepGlottt service worker: makes the app installable, keeps the built JS/CSS/fonts
 * cached (their names change with every build, so cached copies never go stale) and shows
 * an offline page when the Pi can't be reached. Pages and /api are never cached: your
 * study data always comes live from the server. The offline page can review the cards the
 * app saved on this device (features/languages/offline.ts); those ratings sync later. */

const STATIC = 'dg-static-v1'
const SHELL = 'dg-shell-v2'
const OFFLINE = '/offline'
const MAX_STATIC = 400
// Re-cache the offline page now and then while online, so a new build reaches it.
const OFFLINE_REFRESH_MS = 6 * 60 * 60 * 1000
let offlineCachedAt = 0

/** The offline page and every script/stylesheet it loads, so it still renders without the Pi. */
async function cacheOfflinePage() {
  const response = await fetch(OFFLINE, { cache: 'reload' })
  if (!response.ok) throw new Error('offline page unavailable')
  const html = await response.clone().text()
  const shell = await caches.open(SHELL)
  await shell.put(OFFLINE, response)
  const assets = [...new Set(html.match(/\/_next\/static\/[^"'\s)\\]+/g) || [])]
  const statics = await caches.open(STATIC)
  await Promise.all(assets.map(url => statics.add(url).catch(() => {})))
  offlineCachedAt = Date.now()
}

self.addEventListener('install', event => {
  event.waitUntil(cacheOfflinePage().then(() => self.skipWaiting()))
})

self.addEventListener('activate', event => {
  event.waitUntil(
    caches
      .keys()
      .then(keys => Promise.all(keys.filter(key => key !== STATIC && key !== SHELL).map(key => caches.delete(key))))
      .then(() => self.clients.claim()),
  )
})

async function trim(cache) {
  const keys = await cache.keys()
  await Promise.all(keys.slice(0, Math.max(0, keys.length - MAX_STATIC)).map(key => cache.delete(key)))
}

async function cacheFirst(request) {
  const cache = await caches.open(STATIC)
  const hit = await cache.match(request)
  if (hit) return hit
  const response = await fetch(request)
  if (response.ok) {
    await cache.put(request, response.clone())
    trim(cache)
  }
  return response
}

async function page(request, event) {
  try {
    const response = await fetch(request)
    if (response.ok && Date.now() - offlineCachedAt > OFFLINE_REFRESH_MS) {
      offlineCachedAt = Date.now()
      event.waitUntil(cacheOfflinePage().catch(() => {}))
    }
    return response
  } catch {
    return (await caches.match(OFFLINE)) || new Response('Offline', { status: 503, headers: { 'Content-Type': 'text/plain' } })
  }
}

self.addEventListener('fetch', event => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/ws')) return
  if (url.pathname.startsWith('/_next/static/') || url.pathname.startsWith('/pwa/')) {
    event.respondWith(cacheFirst(request))
    return
  }
  if (request.mode === 'navigate') event.respondWith(page(request, event))
})
