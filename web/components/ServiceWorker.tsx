'use client'

import { useEffect } from 'react'
import { outbox, syncOutbox } from '@/features/languages/offline'

/** Registers the service worker that makes DeepGlottt installable (https only), and sends
 *  reviews given offline as soon as the server answers again. */
export default function ServiceWorker() {
  useEffect(() => {
    const send = () => {
      if (outbox().length) void syncOutbox()
    }
    send()
    window.addEventListener('online', send)
    return () => window.removeEventListener('online', send)
  }, [])

  useEffect(() => {
    if (process.env.NODE_ENV !== 'production') return
    if (!window.isSecureContext || !('serviceWorker' in navigator)) return
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {})
  }, [])
  return null
}
