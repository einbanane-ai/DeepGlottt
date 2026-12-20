'use client'

import { useTranslation } from 'react-i18next'
import { WifiOff } from 'lucide-react'
import OfflineReview from '@/features/languages/components/OfflineReview'

/** Shown by the service worker when the Pi can't be reached. */
export default function OfflinePage() {
  const { t } = useTranslation()
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-3 px-6 text-center">
      <WifiOff size={28} strokeWidth={1.6} className="text-[var(--muted-foreground)]" />
      <h1 className="text-[18px] font-semibold">{t('offline.title')}</h1>
      <p className="max-w-sm text-[13.5px] text-[var(--muted-foreground)]">{t('offline.body')}</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="mt-2 rounded-lg border border-[var(--border)] px-4 py-2 text-[13px] font-medium hover:bg-[var(--muted)]"
      >
        {t('offline.retry')}
      </button>
      {/* Cards saved on this device while online can still be reviewed; ratings sync later. */}
      <div className="mt-6 flex w-full flex-col items-center gap-2">
        <OfflineReview />
      </div>
    </main>
  )
}
