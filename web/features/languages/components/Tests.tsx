'use client'

import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import type { LangCode } from '../api'
import { useLessons } from '../lib/useCurrentLesson'
import { TestRunner, TestsPanel, TestWriting, useLessonTest } from './LessonTests'

/** Practice › Tests: tests the instructor writes from the textbook lessons. */
export default function Tests({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const router = useRouter()
  // A plan test session (…&test=<session id>) opens its test, writing it the first time.
  const linked = useSearchParams()?.get('test') || null
  const tests = useLessonTest(lang)
  const { open } = tests
  const openedFor = useRef<string | null>(null)
  const lessons = useLessons(lang)
  useEffect(() => {
    if (!linked || openedFor.current === linked) return
    openedFor.current = linked
    open({ body: { session_id: linked } })
  }, [linked, open])

  if (tests.test) {
    const current = tests.test
    const last = current.lessons[current.lessons.length - 1]?.id
    return (
      <TestRunner
        key={current.id}
        lang={lang}
        test={current}
        onBack={() => {
          tests.close()
          if (linked) router.replace(`/languages/${lang}?tab=tests`)
        }}
        onRetake={() => open({ body: { scope: current.scope, lesson_id: last } })}
      />
    )
  }
  if (tests.writing) return <TestWriting lang={lang} />
  return (
    <div className="flex flex-col gap-3">
      {tests.error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{tests.error}</p>}
      <TestsPanel lang={lang} onStart={body => open({ body })} onOpen={id => open({ id })} refresh={tests.queued} />
      {lessons && !lessons.lessons.length && (
        <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13.5px] text-[var(--muted-foreground)]">
          {t('tabs.testsNeedBook')}{' '}
          <Link href={`/languages/${lang}?tab=course`} className="font-medium text-[var(--foreground)] underline underline-offset-2">{t('tabs.textbook')}</Link>
        </p>
      )}
    </div>
  )
}
