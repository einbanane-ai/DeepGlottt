'use client'

import { useEffect, useState } from 'react'
import { getChatFocus, type LangCode } from '../api'

export type LessonRef = { id: string; title: string; passed: boolean; current: boolean }

/** This language's textbook lessons and the one the learner is on. Null while loading. */
export function useLessons(lang: LangCode, refresh = 0): { lessons: LessonRef[]; current: LessonRef | undefined } | null {
  const [found, setFound] = useState<{ lang: LangCode; lessons: LessonRef[] } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getChatFocus(controller.signal)
      .then(data => setFound({ lang, lessons: data.languages.find(row => row.code === lang)?.lessons ?? [] }))
      .catch(() => undefined)
    return () => controller.abort()
  }, [lang, refresh])
  if (found?.lang !== lang) return null
  return { lessons: found.lessons, current: found.lessons.find(lesson => lesson.current) }
}
