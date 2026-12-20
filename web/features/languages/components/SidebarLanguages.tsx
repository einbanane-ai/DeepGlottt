'use client'

import { useEffect, useState } from 'react'
import { usePathname } from 'next/navigation'
import { NavigationRow } from '@/components/sidebar/NavigationPrimitives'
import { getOverview, LANGUAGE_ACCENT, type LanguageSummary } from '../api'

/** The languages being studied, each one click from the sidebar, with what's due. */
export default function SidebarLanguages() {
  const pathname = usePathname()
  const [languages, setLanguages] = useState<LanguageSummary[]>([])

  // Refresh on navigation, so a finished review or a newly added language shows up.
  useEffect(() => {
    const controller = new AbortController()
    getOverview(controller.signal)
      .then(overview => setLanguages(overview.languages.filter(language => language.profile.active)))
      .catch(() => undefined)
    return () => controller.abort()
  }, [pathname])

  return (
    <div className="flex flex-col">
      {languages.map(language => {
        const href = `/languages/${language.code}`
        const due = language.counts.due + language.counts.new_available
        return (
          <NavigationRow
            key={language.code}
            href={href}
            label={language.native_name}
            active={pathname === href || pathname?.startsWith(`${href}/`)}
            trailing={due > 0 ? <span className="text-[11px] tabular-nums text-muted-foreground">{due}</span> : undefined}
          >
            <span aria-hidden className="ml-1 mr-0.5 h-2 w-2 shrink-0 rounded-full" style={{ background: LANGUAGE_ACCENT[language.code] }} />
          </NavigationRow>
        )
      })}
    </div>
  )
}
