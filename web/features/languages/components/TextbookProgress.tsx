'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { BookOpen } from 'lucide-react'
import { getTextbookProgress, LANGUAGE_ACCENT, languageName, type TextbookProgress as Row } from '../api'

/** v1.4: per language, the textbook in progress, lessons done and the lesson to do next. */
export default function TextbookProgress() {
  const { t, i18n } = useTranslation()
  const [rows, setRows] = useState<Row[] | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getTextbookProgress(controller.signal).then(data => setRows(data.textbooks)).catch(() => undefined)
    return () => controller.abort()
  }, [])

  if (!rows?.length) return null
  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <h2 className="mb-3 flex items-center gap-2 text-[14px] font-semibold text-[var(--foreground)]">
        <BookOpen size={16} className="text-[var(--primary)]" /> {t('textbooks.title')}
      </h2>
      <ul className="flex flex-col gap-4">
        {rows.map(row => {
          const pct = row.total ? Math.round((row.done / row.total) * 100) : 0
          const lessonLink = (id: string) => `/languages/${row.lang}?tab=course&lesson=${encodeURIComponent(id)}`
          return (
            <li key={row.course_id} className="flex flex-col gap-1.5">
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                <span className="h-2 w-2 shrink-0 translate-y-[-1px] rounded-full" style={{ background: LANGUAGE_ACCENT[row.lang] }} title={languageName(row.lang, i18n.language)} />
                <Link href={`/languages/${row.lang}?tab=course`} className="text-[13.5px] font-medium text-[var(--foreground)] hover:underline">{row.title}</Link>
                {row.books > 1 && <span className="text-[12px] text-[var(--muted-foreground)]">{t('textbooks.book', { n: row.book, total: row.books })}</span>}
                <span className="ml-auto text-[12px] tabular-nums text-[var(--muted-foreground)]">
                  {t('textbooks.lessons', { done: row.done, total: row.total })}
                  {row.last_test && <> · {t('textbooks.lastTest', { pct: Math.round(row.last_test.score * 100) })}</>}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-[var(--muted)]">
                <div className="h-full rounded-full" style={{ width: `${pct}%`, background: LANGUAGE_ACCENT[row.lang] }} />
              </div>
              {row.finished ? (
                <p className="text-[12.5px] text-[var(--dt-good)]">{t('textbooks.finished')}</p>
              ) : row.current ? (
                <p className="text-[12.5px] text-[var(--muted-foreground)]">
                  {t('textbooks.next')}{' '}
                  <Link href={lessonLink(row.current.id)} className="font-medium text-[var(--foreground)] hover:underline">{row.current.title}</Link>
                  {row.current.topic && <> · {row.current.topic}</>}
                  {row.next && <span className="block text-[12px]">{t('textbooks.then', { title: row.next.title })}</span>}
                </p>
              ) : (
                <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('textbooks.preparing', { n: row.preparing })}</p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
