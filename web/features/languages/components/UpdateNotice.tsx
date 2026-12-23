'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { Sparkles, X } from 'lucide-react'
import { browserStorage } from '@/shared/storage'
import { fetchAppUpdateStatus } from '@/lib/app-update'

const DISMISSED_KEY = 'deepglottt.update.dismissed'

interface Update {
  version: string
  url: string
  desktop: boolean
}

/** "DeepGlottt 3.5 is out", for whoever runs this install, until they dismiss that version. */
export default function UpdateNotice() {
  const { t } = useTranslation()
  const [update, setUpdate] = useState<Update | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchAppUpdateStatus(controller.signal)
      .then(status => {
        const release = status.release
        if (controller.signal.aborted || !status.is_admin || !status.check_enabled || !status.update_available || !release) return
        if (browserStorage.readRaw('local', DISMISSED_KEY) === release.version) return
        setUpdate({ version: release.version, url: release.url, desktop: status.installation.mode === 'desktop' })
      })
      .catch(() => {}) // offline: Settings › About says so
    return () => controller.abort()
  }, [])

  if (!update) return null

  const link = 'font-medium text-[var(--foreground)] underline underline-offset-2'
  return (
    <div role="status" className="mb-5 flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5 text-[13px]">
      <Sparkles size={15} className="shrink-0 text-[var(--muted-foreground)]" />
      <p className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
        <span>{t('update.out', { version: update.version.replace(/\.0$/, '') })}</span>
        <a href={update.url} target="_blank" rel="noreferrer noopener" className={link}>
          {update.desktop ? t('Download') : t('Release notes')}
        </a>
        {!update.desktop && (
          <Link href="/settings/about" className={link}>
            {t('update.how')}
          </Link>
        )}
      </p>
      <button
        type="button"
        aria-label={t('Dismiss')}
        onClick={() => {
          browserStorage.writeRaw('local', DISMISSED_KEY, update.version)
          setUpdate(null)
        }}
        className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
      >
        <X size={14} />
      </button>
    </div>
  )
}
