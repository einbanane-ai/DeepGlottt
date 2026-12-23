'use client'

import dynamic from 'next/dynamic'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { asField, fieldLang, keyboard, type Field } from '../lib/keyboards'

const OnScreenKeyboard = dynamic(() => import('./OnScreenKeyboard'), { ssr: false })

/**
 * The row at the bottom of the app that holds the on-screen keyboard: there while it is
 * switched on and a field in a language you're learning has the focus. Being part of the
 * layout, it makes the page shorter instead of covering the field.
 */
export default function KeyboardDock() {
  const on = useSyncExternalStore(keyboard.subscribe, keyboard.isOn, () => false)
  const [field, setField] = useState<Field | null>(null)

  useEffect(() => {
    if (!on) return
    const follow = () => {
      const active = document.activeElement
      // Tabbing onto the keys themselves keeps the field.
      if (active?.closest('[data-keyboard-dock]')) return
      setField(asField(active))
    }
    // The next field is focused only after the old one has let go.
    const later = () => window.setTimeout(follow)
    follow()
    document.addEventListener('focusin', later)
    document.addEventListener('focusout', later)
    // A field that leaves the page doesn't always say so.
    const gone = window.setInterval(() => setField(f => (f && (!f.isConnected || f.disabled) ? null : f)), 500)
    return () => {
      document.removeEventListener('focusin', later)
      document.removeEventListener('focusout', later)
      window.clearInterval(gone)
      setField(null)
    }
  }, [on])

  // One keyboard at a time: keep the phone's own away while ours is up.
  useEffect(() => {
    if (!field) return
    const before = field.getAttribute('inputmode')
    field.setAttribute('inputmode', 'none')
    if (window.matchMedia('(pointer: coarse)').matches && document.activeElement === field) {
      field.blur()
      field.focus()
    }
    return () => {
      if (before === null) field.removeAttribute('inputmode')
      else field.setAttribute('inputmode', before)
    }
  }, [field])

  if (!on || !field) return null
  const lang = fieldLang(field)
  return <OnScreenKeyboard key={lang} field={field} lang={lang as keyof typeof import('../lib/keyboards').KEYBOARDS} />
}
