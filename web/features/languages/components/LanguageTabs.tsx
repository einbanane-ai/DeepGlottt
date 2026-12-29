'use client'

import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { BookOpen, ChevronRight } from 'lucide-react'
import type { LangCode } from '../api'
import { sectionOf, SECTIONS, TAB_LABEL, type Tab } from '../lib/tabs'
import { useLessons } from '../lib/useCurrentLesson'

/** The sections of a language, and under them the parts of the open one. */
export default function LanguageTabs({ tab, accent, onSelect }: { tab: Tab; accent: string; onSelect: (tab: Tab) => void }) {
  const { t } = useTranslation()
  const open = sectionOf(tab)
  const parts = (open?.tabs ?? []).filter(name => TAB_LABEL[name])
  return (
    <div className="mb-5 flex flex-col gap-3">
      <div role="tablist" data-tour="tour-tabs" className="-mx-4 flex gap-1 overflow-x-auto max-sm:gap-0 border-b border-[var(--border)] px-4 [scrollbar-width:none] sm:mx-0 sm:px-0">
        {SECTIONS.map(section => {
          const active = section === open
          return (
            <button
              key={section.id}
              role="tab"
              type="button"
              data-tour={`tour-section-${section.id}`}
              aria-selected={active}
              onClick={() => onSelect(section.tabs[0])}
              className={`-mb-px shrink-0 whitespace-nowrap border-b-2 px-3 py-2 text-[13.5px] font-medium transition-colors max-sm:px-1.5 max-sm:text-[13px] ${active ? 'text-[var(--foreground)]' : 'border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
              style={active ? { borderColor: accent } : undefined}
            >
              {t(section.label)}
            </button>
          )
        })}
      </div>
      {open && parts.length > 1 && (
        <div role="tablist" aria-label={t(open.label)} className="flex flex-wrap gap-1.5">
          {parts.map(name => {
            const active = tab === name || (name === 'review' && tab === 'words')
            return (
              <button
                key={name}
                role="tab"
                type="button"
                data-tour={`tour-tab-${name}`}
                aria-selected={active}
                onClick={() => onSelect(name)}
                className={`rounded-full border px-3 py-1 text-[12.5px] font-medium transition-colors ${active ? 'text-[var(--foreground)]' : 'border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
                style={active ? { borderColor: accent, background: `${accent}22` } : undefined}
              >
                {t(TAB_LABEL[name]!)}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

/** On Learn and Practice: the textbook lesson all of it supports. */
export function LessonStrip({ lang, accent }: { lang: LangCode; accent: string }) {
  const { t } = useTranslation()
  const current = useLessons(lang)?.current
  if (!current) return null
  return (
    <Link href={`/languages/${lang}?tab=course&lesson=${encodeURIComponent(current.id)}`} className="mb-4 flex items-center gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3.5 py-2.5 text-[13px] hover:bg-[var(--muted)]/40">
      <BookOpen size={15} className="shrink-0" style={{ color: accent }} />
      <span className="shrink-0 text-[var(--muted-foreground)]">{t('lesson.yours')}</span>
      <span lang={lang} className="min-w-0 flex-1 truncate font-medium">{current.title}</span>
      <ChevronRight size={14} className="shrink-0 text-[var(--muted-foreground)]" />
    </Link>
  )
}
