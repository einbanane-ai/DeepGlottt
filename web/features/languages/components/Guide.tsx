'use client'

import { browserStorage } from '@/shared/storage'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { ArrowLeft, CircleHelp, Map as MapIcon, X } from 'lucide-react'
import { FeaturePage, PageHeader, pageActionClass } from '@/components/layout/FeaturePage'
import { startTour } from '../tour'

const SEEN_KEY = 'deepglottt.guideSeen'

const SECTIONS: { title: string; body: string[] }[] = [
  { title: 'guide.dailyTitle', body: ['guide.daily'] },
  { title: 'guide.newTitle', body: ['guide.new'] },
  { title: 'guide.backTitle', body: ['guide.back'] },
  { title: 'guide.tabsTitle', body: ['guide.tabPlan', 'guide.tabTalk', 'guide.tabRead', 'guide.tabListen', 'guide.speak', 'guide.tabCourse', 'guide.tabWords', 'guide.tabProgress', 'guide.tabMistakes', 'guide.tabSettings'] },
  { title: 'guide.homeTitle', body: ['guide.home', 'guide.install'] },
  { title: 'guide.routineTitle', body: ['guide.routine'] },
]

function markSeen() {
  // Storage blocked: the banner just shows again next time.
  browserStorage.writeRaw('local', SEEN_KEY, '1')
}

/** A plain explanation of what each part of DeepGlottt is for. */
export default function Guide() {
  const { t } = useTranslation()
  useEffect(markSeen, [])
  return (
    <FeaturePage>
      <PageHeader
        icon={CircleHelp}
        title={t('guide.title')}
        description={t('guide.intro')}
        action={
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" data-tour="tour-replay" onClick={() => void startTour()} className={pageActionClass('secondary')}>
              <MapIcon size={15} /> {t('tour.replay')}
            </button>
            <Link href="/languages" className="inline-flex items-center gap-1.5 text-[13px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
              <ArrowLeft size={14} /> {t('Back to all languages')}
            </Link>
          </div>
        }
      />
      <div className="flex max-w-2xl flex-col gap-4">
        {SECTIONS.map((section, i) => (
          <section key={section.title} className={`rounded-2xl border border-[var(--border)] bg-[var(--card)] px-5 py-4 ${i === 0 ? 'border-l-4 border-l-[var(--primary)]' : ''}`}>
            <h2 className="mb-1.5 text-[15px] font-semibold text-[var(--foreground)]">{t(section.title)}</h2>
            {section.body.length > 1 ? (
              <ul className="list-disc space-y-1 pl-5 text-[13.5px] leading-relaxed text-[var(--muted-foreground)]">
                {section.body.map(key => <li key={key}>{t(key)}</li>)}
              </ul>
            ) : (
              <p className="text-[13.5px] leading-relaxed text-[var(--muted-foreground)]">{t(section.body[0])}</p>
            )}
          </section>
        ))}
      </div>
    </FeaturePage>
  )
}

/** Shown on the dashboard until the guide has been opened or dismissed once. */
export function GuideBanner() {
  const { t } = useTranslation()
  const [dismissed, setDismissed] = useState(false)
  // Read on the client only; the server render never shows the banner.
  const unseen = useSyncExternalStore(
    () => () => undefined,
    () => {
      try {
        return browserStorage.readRaw('local', SEEN_KEY) !== '1'
      } catch {
        return true
      }
    },
    () => false,
  )
  if (!unseen || dismissed) return null
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5 text-[13px]">
      <Link href="/languages/guide" className="inline-flex items-center gap-2 font-medium text-[var(--foreground)] hover:underline">
        <CircleHelp size={15} /> {t('guide.banner')}
      </Link>
      <button type="button" aria-label={t('guide.dismiss')} onClick={() => { markSeen(); setDismissed(true) }} className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
        <X size={14} />
      </button>
    </div>
  )
}
