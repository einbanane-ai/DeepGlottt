'use client'

import { browserStorage } from '@/shared/storage'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Smartphone, X } from 'lucide-react'
import { getSpeechStatus } from '../api'
import { secureAddress } from '../lib/speech'

const DISMISSED_KEY = 'deepglottt.install.dismissed'

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

type Way = 'prompt' | 'ios' | 'menu' | 'secure'

function standalone(): boolean {
  return window.matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
}

function dismissed(): boolean {
  return browserStorage.readRaw('local', DISMISSED_KEY) === '1'
}

/**
 * On a phone, offers to put DeepGlottt on the home screen (it then opens full screen like an
 * app). Installing needs the https address, the same one the microphone needs.
 */
export default function InstallApp() {
  const { t } = useTranslation()
  const [way, setWay] = useState<Way | null>(null)
  const [event, setEvent] = useState<InstallPromptEvent | null>(null)
  const [secure, setSecure] = useState<string | null>(null)

  useEffect(() => {
    if (standalone() || dismissed() || !window.matchMedia('(pointer: coarse)').matches) return
    if (!window.isSecureContext) {
      getSpeechStatus()
        .then(status => {
          const address = secureAddress(status.secure_url)
          if (address) {
            setSecure(address)
            setWay('secure')
          }
        })
        .catch(() => {})
      return
    }
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
    // Read after hydration, so the server render (nothing) and the first client render agree.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setWay(ios ? 'ios' : 'menu')
    const capture = (e: Event) => {
      e.preventDefault()
      setEvent(e as InstallPromptEvent)
      setWay('prompt')
    }
    const installed = () => setWay(null)
    window.addEventListener('beforeinstallprompt', capture)
    window.addEventListener('appinstalled', installed)
    return () => {
      window.removeEventListener('beforeinstallprompt', capture)
      window.removeEventListener('appinstalled', installed)
    }
  }, [])

  if (!way) return null

  const close = () => {
    browserStorage.writeRaw('local', DISMISSED_KEY, '1') // private mode: hidden for this visit only
    setWay(null)
  }

  return (
    <div data-tour="tour-install" className="mb-5 flex items-start gap-3 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-3 text-[13px]">
      <Smartphone size={17} className="mt-0.5 shrink-0 text-[var(--muted-foreground)]" />
      <div className="min-w-0 flex-1">
        <p className="font-medium">{t('install.title')}</p>
        <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">
          {way === 'prompt' && t('install.prompt')}
          {way === 'ios' && t('install.ios')}
          {way === 'menu' && t('install.menu')}
          {way === 'secure' && t('install.secure')}
        </p>
        {way === 'prompt' && event && (
          <button
            type="button"
            onClick={async () => {
              await event.prompt()
              const choice = await event.userChoice
              if (choice.outcome === 'accepted') setWay(null)
              setEvent(null)
            }}
            className="mt-2 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)]"
          >
            {t('install.button')}
          </button>
        )}
        {way === 'secure' && secure && (
          <a href={secure} className="mt-2 inline-block rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)]">
            {t('install.openSecure')}
          </a>
        )}
      </div>
      <button type="button" aria-label={t('guide.dismiss')} onClick={close} className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
        <X size={14} />
      </button>
    </div>
  )
}
