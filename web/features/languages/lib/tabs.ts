/** How a language page is laid out: the textbook is the core, Learn and Practice support it. */
import type { LangCode } from '../api'

export type Tab = 'review' | 'plan' | 'forms' | 'script' | 'talk' | 'journal' | 'material' | 'read' | 'listen' | 'course' | 'tests' | 'words' | 'progress' | 'mistakes' | 'settings'
export type Section = { id: string; label: string; tabs: Tab[] }

/** The top row. A section with several tabs shows them as a second row. */
export const SECTIONS: Section[] = [
  { id: 'plan', label: 'instructor.tab', tabs: ['plan'] },
  { id: 'course', label: 'tabs.textbook', tabs: ['course'] },
  // Words is the list behind Vocabulary, reached from there.
  { id: 'learn', label: 'tabs.learn', tabs: ['review', 'forms', 'script', 'words'] },
  { id: 'practice', label: 'tabs.practice', tabs: ['tests', 'talk', 'listen', 'read', 'journal', 'material'] },
  { id: 'progress', label: 'progress.tab', tabs: ['progress', 'mistakes'] },
]

export const TAB_LABEL: Partial<Record<Tab, string>> = {
  review: 'course.vocabulary',
  forms: 'course.grammar',
  script: 'tabs.alphabet',
  tests: 'test.heading',
  talk: 'tabs.speaking',
  listen: 'tabs.listening',
  read: 'tabs.reading',
  journal: 'tabs.writing',
  material: 'material.tab',
  progress: 'progress.tab',
  mistakes: 'Mistakes',
}

const TABS: Tab[] = [...SECTIONS.flatMap(section => section.tabs), 'settings']

export const sectionOf = (tab: Tab): Section | undefined => SECTIONS.find(section => section.tabs.includes(tab))

/** The tab a link asks for. Tests used to open on the textbook tab; calendar entries still say so. */
export function tabFrom(params: { get: (name: string) => string | null } | null): Tab {
  const asked = params?.get('tab') as Tab | null
  if (asked === 'course' && params?.get('test')) return 'tests'
  return asked && TABS.includes(asked) ? asked : 'review'
}

export const tabHref = (lang: LangCode, tab: Tab) => (tab === 'review' ? `/languages/${lang}` : `/languages/${lang}?tab=${tab}`)

/** A talk or reading about one textbook lesson. */
export const lessonTopic = (lessonId: string) => `lesson:${lessonId}`
