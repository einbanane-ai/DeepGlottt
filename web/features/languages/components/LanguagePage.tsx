'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, Rocket, Settings as SettingsIcon, X } from 'lucide-react'
import { browserStorage } from '@/shared/storage'
import { FeaturePage, PageHeader } from '@/components/layout/FeaturePage'
import {
  getOverview,
  accentText,
  LANGUAGE_ACCENT,
  leaveFastTrack,
  LEVELS,
  listWords,
  setWordStatus,
  updateProfile,
  type LangCode,
  type LanguageSummary,
  type LinkFilter,
  type Profile,
  type Word,
  type WordStatus,
} from '../api'
import ReviewSession from './ReviewSession'

// Review is the default tab; the others load when they are opened, so the page
// doesn't download every tab's code up front.
const Conversation = dynamic(() => import('./Conversation'))
const Courses = dynamic(() => import('./Courses'))
const MistakeLog = dynamic(() => import('./MistakeLog'))
const Progress = dynamic(() => import('./Progress'))
const GradedReading = dynamic(() => import('./GradedReading'))
const Listening = dynamic(() => import('./Listening'))
const Instructor = dynamic(() => import('./Instructor'))
const FormsTrainer = dynamic(() => import('./FormsTrainer'))
const ScriptTrack = dynamic(() => import('./ScriptTrack'))
const Journal = dynamic(() => import('./Journal'))
const OwnMaterial = dynamic(() => import('./OwnMaterial'))
const PlacementTest = dynamic(() => import('./PlacementTest'))
import { articleFor, RubyText, WordBack } from './WordFace'
import KeyboardButton from './KeyboardButton'

type Tab = 'review' | 'plan' | 'forms' | 'script' | 'talk' | 'journal' | 'material' | 'read' | 'listen' | 'course' | 'words' | 'progress' | 'mistakes' | 'settings'
const TABS: Tab[] = ['review', 'plan', 'forms', 'script', 'talk', 'journal', 'material', 'read', 'listen', 'course', 'words', 'progress', 'mistakes', 'settings']
/** The tab row in three groups; Settings opens from the header instead. */
const TAB_GROUPS: Tab[][] = [
  ['review', 'plan', 'course', 'forms', 'script'],
  ['talk', 'journal', 'read', 'listen', 'material'],
  ['words', 'progress', 'mistakes'],
]
const TAB_LABEL: Record<Tab, string> = { review: 'Review', plan: 'instructor.tab', forms: 'forms.tab', script: 'script.tab', journal: 'journal.tab', material: 'material.tab', talk: 'talk.tab', read: 'read.tab', listen: 'listen.tab', course: 'course.tab', words: 'Words', progress: 'progress.tab', mistakes: 'Mistakes', settings: 'Settings' }

function StatusBadge({ word }: { word: Word }) {
  const { t } = useTranslation()
  const status = word.card?.status
  if (!status) return <span className="text-[11px] text-[var(--muted-foreground)]">{t('New')}</span>
  const style =
    status === 'known'
      ? 'bg-[#22a06b1f] text-[var(--dt-good)]'
      : status === 'skipped'
        ? 'bg-[var(--muted)] text-[var(--muted-foreground)]'
        : (word.card?.stability ?? 0) >= 21
          ? 'bg-[#3b82f61f] text-[#3b82f6]'
          : 'bg-[#d4882c1f] text-[var(--dt-warn)]'
  const label =
    status === 'learning' ? ((word.card?.stability ?? 0) >= 21 ? 'Mature' : 'Learning') : status === 'known' ? 'Known' : 'Skipped'
  return <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${style}`}>{t(label)}</span>
}

const LINK_FILTERS: { value: LinkFilter; label: string }[] = [
  { value: 'false_friend', label: 'False friends' },
  { value: 'cognate_same', label: 'Same in English' },
  { value: 'borrowed', label: 'Borrowed words' },
  { value: 'shared', label: 'In your other languages' },
  { value: 'look_alike', label: 'Look-alikes' },
]

function WordList({
  lang,
  counts,
  initialQuery = '',
  initialLink = '',
}: {
  lang: LangCode
  counts?: LanguageSummary['links']
  initialQuery?: string
  initialLink?: LinkFilter
}) {
  const { t } = useTranslation()
  const [query, setQuery] = useState(initialQuery)
  const [status, setStatus] = useState<'' | 'new' | WordStatus>('')
  const [link, setLink] = useState<LinkFilter>(initialLink)
  const [words, setWords] = useState<Word[]>([])
  const [total, setTotal] = useState(0)
  const [open, setOpen] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(0) // only the newest request may fill the list

  const load = useCallback(
    (offset: number, signal?: AbortSignal) => {
      const mine = ++latest.current
      setLoading(true)
      listWords(lang, { q: query, status, link, offset, limit: 60 }, signal)
        .then(data => {
          if (mine !== latest.current) return
          setError(null)
          setWords(current => (offset === 0 ? data.words : [...current, ...data.words]))
          setTotal(data.total)
        })
        .catch(err => {
          if (mine === latest.current && !signal?.aborted) setError(err instanceof Error ? err.message : String(err))
        })
        .finally(() => {
          if (mine === latest.current) setLoading(false)
        })
    },
    [lang, query, status, link],
  )

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => load(0, controller.signal), 200)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [load])

  async function change(word: Word, next: WordStatus | 'reset') {
    try {
      const updated = await setWordStatus(lang, word.id, next)
      setError(null)
      setWords(current => current.map(w => (w.id === word.id ? updated : w)))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  const filters: { value: '' | 'new' | WordStatus; label: string }[] = [
    { value: '', label: 'All' },
    { value: 'new', label: 'New' },
    { value: 'learning', label: 'Learning' },
    { value: 'known', label: 'Known' },
    { value: 'skipped', label: 'Skipped' },
  ]

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex min-w-0 flex-1 basis-full items-center gap-2 sm:basis-auto">
        <input
          type="search"
          // Words or English meanings, so no lang; the keyboard is for the words.
          data-keyboard={lang}
          value={query}
          onChange={event => setQuery(event.target.value)}
          placeholder={t('Search words or meanings')}
          className="min-w-0 flex-1 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]"
        />
        <KeyboardButton />
        </div>
        <div className="flex flex-wrap gap-1">
          {filters.map(filter => (
            <button
              key={filter.value}
              type="button"
              aria-pressed={status === filter.value}
              onClick={() => setStatus(filter.value)}
              className={`rounded-lg px-2.5 py-1.5 text-[12px] font-medium ${status === filter.value ? 'bg-[var(--muted)] text-[var(--foreground)]' : 'text-[var(--muted-foreground)] hover:bg-[var(--muted)]/60'}`}
            >
              {t(filter.label)}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-1" aria-label={t('Word connections')}>
        {LINK_FILTERS.filter(filter => (counts?.[filter.value as keyof typeof counts] ?? 0) > 0).map(filter => (
          <button
            key={filter.value}
            type="button"
            aria-pressed={link === filter.value}
            onClick={() => setLink(current => (current === filter.value ? '' : filter.value))}
            className={`rounded-full border px-2.5 py-1 text-[11.5px] font-medium transition-colors ${link === filter.value ? 'border-[var(--foreground)] text-[var(--foreground)]' : 'border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
          >
            {t(filter.label)} <span className="tabular-nums">{counts?.[filter.value as keyof typeof counts]}</span>
          </button>
        ))}
      </div>
      <p className="text-[12px] text-[var(--muted-foreground)]">{t('languages.wordCount', { count: total })}</p>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      <ul className="divide-y divide-[var(--border)] overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)]">
        {words.map(word => {
          const article = articleFor(word)
          const expanded = open === word.id
          return (
            <li key={word.id}>
              <button
                type="button"
                aria-expanded={expanded}
                onClick={() => setOpen(expanded ? null : word.id)}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-[var(--muted)]/40 sm:px-4"
              >
                <span className="hidden w-10 shrink-0 text-right text-[11px] tabular-nums text-[var(--muted-foreground)] sm:block">{word.rank}</span>
                <span lang={lang} className="w-28 shrink-0 truncate text-[14px] font-medium text-[var(--foreground)] sm:w-52">
                  {article && <span className="mr-1 font-normal text-[var(--muted-foreground)]">{article}</span>}
                  {lang === 'ja' ? <RubyText text={word.word} ruby={word.ruby} /> : word.word}
                </span>
                <span className="min-w-0 flex-1 truncate text-[13px] text-[var(--muted-foreground)]">
                  {listMeaning(word.glosses)}
                </span>
                <StatusBadge word={word} />
              </button>
              {expanded && (
                <div className="border-t border-[var(--border)] bg-[var(--background)] px-6 py-5">
                  <WordBack word={word} />
                  <div className="mt-4 flex flex-wrap gap-2">
                    {word.card?.status !== 'known' && (
                      <button type="button" onClick={() => void change(word, 'known')} className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12px] hover:bg-[var(--muted)]">
                        {t('Mark as known')}
                      </button>
                    )}
                    {word.card?.status !== 'skipped' && (
                      <button type="button" onClick={() => void change(word, 'skipped')} className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12px] hover:bg-[var(--muted)]">
                        {t('Skip word')}
                      </button>
                    )}
                    {word.card && (
                      <button type="button" onClick={() => void change(word, 'reset')} className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12px] hover:bg-[var(--muted)]">
                        {t('Reset progress')}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {words.length < total && (
        <button
          type="button"
          disabled={loading}
          onClick={() => load(words.length)}
          className="self-center rounded-lg px-4 py-2 text-[12.5px] font-medium text-[var(--muted-foreground)] hover:bg-[var(--muted)] disabled:opacity-50"
        >
          {t('Load more')}
        </button>
      )}
    </div>
  )
}

function ProfileSettings({ summary, onSaved }: { summary: LanguageSummary; onSaved: (profile: Profile) => void }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<Profile>(summary.profile)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const dirty = JSON.stringify(draft) !== JSON.stringify(summary.profile)

  async function save() {
    setSaving(true)
    try {
      const { lang: _lang, ...changes } = draft
      const profile = await updateProfile(summary.code, changes)
      onSaved(profile)
      setSaved(true)
      window.setTimeout(() => setSaved(false), 2000)
    } finally {
      setSaving(false)
    }
  }

  const field = 'w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]'
  return (
    <form
      className="flex max-w-xl flex-col gap-5"
      onSubmit={event => {
        event.preventDefault()
        void save()
      }}
    >
      <label className="flex items-center justify-between gap-4">
        <span>
          <span className="block text-[13.5px] font-medium text-[var(--foreground)]">{t('Studying this language')}</span>
          <span className="text-[12px] text-[var(--muted-foreground)]">{t('Paused languages stay out of daily totals.')}</span>
        </span>
        <input type="checkbox" checked={draft.active} onChange={e => setDraft({ ...draft, active: e.target.checked })} className="h-4 w-4" />
      </label>
      <div className="grid grid-cols-2 gap-4">
        <label className="flex flex-col gap-1.5">
          <span className="text-[12.5px] font-medium text-[var(--foreground)]">{t('Level')}</span>
          <select value={draft.level} onChange={e => setDraft({ ...draft, level: e.target.value as Profile['level'] })} className={field}>
            {LEVELS.map(level => (
              <option key={level} value={level}>
                {level}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="text-[12.5px] font-medium text-[var(--foreground)]">{t('Mode')}</span>
          <select value={draft.mode} onChange={e => setDraft({ ...draft, mode: e.target.value as Profile['mode'] })} className={field}>
            <option value="foundation">{t('Beginner')}</option>
            <option value="reactivation">{t('Refresher')}</option>
          </select>
        </label>
      </div>
      <label className="flex flex-col gap-1.5">
        <span className="text-[12.5px] font-medium text-[var(--foreground)]">{t('New words per day')}</span>
        <input
          type="number"
          min={0}
          max={100}
          value={draft.daily_new}
          onChange={e => setDraft({ ...draft, daily_new: Math.max(0, Math.min(100, Number(e.target.value) || 0)) })}
          className={`${field} w-32`}
        />
        <span className="text-[12px] text-[var(--muted-foreground)]">{t('languages.dailyNewHint')}</span>
        {summary.plan_new_limit != null && summary.plan_new_limit < draft.daily_new && (
          <span className="text-[12px] text-[var(--muted-foreground)]">
            {t('studyPlan.limitsNewWords', { n: summary.plan_new_limit })}{' '}
            <Link href="/languages/plan" className="underline hover:text-[var(--foreground)]">{t('studyPlan.open')}</Link>
          </span>
        )}
        {summary.easy_start && (
          <span className="text-[12px] text-[var(--muted-foreground)]">{t('languages.easyStart')}</span>
        )}
      </label>
      <label className="flex flex-col gap-1.5">
        <span className="text-[12.5px] font-medium text-[var(--foreground)]">{t('Goal')}</span>
        <textarea
          value={draft.goal}
          maxLength={500}
          rows={3}
          onChange={e => setDraft({ ...draft, goal: e.target.value })}
          placeholder={t('languages.goalPlaceholder')}
          className={`${field} resize-y`}
        />
      </label>
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={!dirty || saving}
          className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50"
        >
          {t('Save')}
        </button>
        {saved && <span className="text-[12.5px] text-[var(--dt-good)]">{t('Saved')}</span>}
      </div>
    </form>
  )
}

/** Back into a dormant language: a short high-level test, then advanced practice in the plan. */
/** Text without bracketed notes, nested ones included ("(first-person (subject) pronoun)"). */
export function stripNotes(text: string): string {
  let out = text
  for (let previous = ''; previous !== out; ) {
    previous = out
    out = out.replace(/\s*\([^()]*\)/g, '').replace(/\s*\[[^[\]]*\]/g, '')
  }
  return out.replace(/\s{2,}/g, ' ').replace(/^[\s;,]+|[\s;,]+$/g, '').trim()
}

/** The meanings in one line, without the usage notes in brackets that would push them out
 *  of view ("(with a predicate adjective) to be" → "to be"); the open row shows everything. */
function listMeaning(glosses: { text: string }[]): string {
  const parts = glosses.map(g => stripNotes(g.text)).filter(Boolean)
  return [...new Set(parts)].join('; ') || glosses.map(g => g.text).join('; ')
}

function fastTrackKey(lang: LangCode): string {
  return `deepglottt.fastTrackDismissed.${lang}`
}

function FastTrack({ summary, onDone }: { summary: LanguageSummary; onDone: () => void }) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const track = summary.fast_track
  if (!track?.offered) return null
  const name = summary.native_name
  async function leave() {
    setBusy(true)
    try {
      await leaveFastTrack(summary.code)
      onDone()
    } finally {
      setBusy(false)
    }
  }
  return (
    <section id="fast-track" className="flex max-w-xl flex-col gap-3 border-t border-[var(--border)] pt-6">
      <div>
        <h2 className="flex items-center gap-1.5 text-[13.5px] font-medium"><Rocket size={14} /> {t('fastTrack.title', { name })}</h2>
        <p className="text-[12px] text-[var(--muted-foreground)]">
          {track.on && track.at
            ? t('fastTrack.onSince', { date: new Date(track.at).toLocaleDateString(i18n.language, { day: 'numeric', month: 'short', year: 'numeric' }), level: track.level })
            : t('fastTrack.hint')}
        </p>
      </div>
      {open ? (
        <PlacementTest fast lang={summary.code} name={name} onDone={() => { setOpen(false); onDone() }} />
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setOpen(true)} className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)]">
            {track.on ? t('fastTrack.retake') : t('fastTrack.start')}
          </button>
          {track.on && (
            <button type="button" disabled={busy} onClick={() => void leave()} className="rounded-lg px-3 py-1.5 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-50">
              {t('fastTrack.leave')}
            </button>
          )}
        </div>
      )}
    </section>
  )
}

function RetakeTest({ lang, name, onDone }: { lang: LangCode; name: string; onDone: () => void }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <section className="flex max-w-xl flex-col gap-3 border-t border-[var(--border)] pt-6">
      <div>
        <h2 className="text-[13.5px] font-medium">{t('placement.retakeTitle')}</h2>
        <p className="text-[12px] text-[var(--muted-foreground)]">{t('placement.retakeHint')}</p>
      </div>
      {open ? (
        <PlacementTest lang={lang} name={name} onDone={() => { setOpen(false); onDone() }} />
      ) : (
        <button type="button" onClick={() => setOpen(true)} className="self-start rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium hover:bg-[var(--muted)]">
          {t('placement.retake')}
        </button>
      )}
    </section>
  )
}

/** The tab row. On a phone it scrolls sideways: the open tab is kept in view and a fade
 * at the edge shows that more tabs follow. */
/** Tabs only some languages have. */
const TAB_LANGS: Partial<Record<Tab, LangCode[]>> = { script: ['ja'] }
const hasTab = (name: Tab, lang: LangCode) => !TAB_LANGS[name] || TAB_LANGS[name]!.includes(lang)

function TabBar({ tab, lang, accent, onSelect }: { tab: Tab; lang: LangCode; accent: string; onSelect: (tab: Tab) => void }) {
  const { t } = useTranslation()
  const bar = useRef<HTMLDivElement>(null)
  const [more, setMore] = useState(false)
  const measure = useCallback(() => {
    const el = bar.current
    if (el) setMore(el.scrollLeft + el.clientWidth < el.scrollWidth - 4)
  }, [])
  useEffect(() => {
    const el = bar.current
    if (!el) return
    const active = el.querySelector<HTMLElement>('[aria-selected="true"]')
    if (active) {
      const left = active.offsetLeft - el.offsetLeft
      if (left < el.scrollLeft || left + active.offsetWidth > el.scrollLeft + el.clientWidth) {
        el.scrollTo({ left: Math.max(0, left - 16), behavior: 'smooth' })
      }
    }
    measure()
  }, [tab, measure])
  useEffect(() => {
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [measure])
  return (
    <div className="relative -mx-4 mb-5 sm:mx-0">
      <div
        ref={bar}
        role="tablist"
        data-tour="tour-tabs"
        onScroll={measure}
        className="flex gap-1 overflow-x-auto border-b border-[var(--border)] px-4 [scrollbar-width:none] sm:px-0"
      >
        {TAB_GROUPS.map((group, index) => (
          <div key={group[0]} className="flex shrink-0 items-stretch gap-1">
            {index > 0 && <span aria-hidden className="mx-1 my-2.5 w-px bg-[var(--border)]" />}
            {group.filter(name => hasTab(name, lang)).map(name => (
              <button
                key={name}
                role="tab"
                type="button"
                data-tour={`tour-tab-${name}`}
                aria-selected={tab === name}
                onClick={() => onSelect(name)}
                className={`-mb-px shrink-0 whitespace-nowrap border-b-2 px-3 py-2 text-[13px] font-medium transition-colors ${tab === name ? 'text-[var(--foreground)]' : 'border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
                style={tab === name ? { borderColor: accent } : undefined}
              >
                {t(TAB_LABEL[name])}
              </button>
            ))}
          </div>
        ))}
      </div>
      {more && <div aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l from-[var(--background)] to-transparent" />}
    </div>
  )
}

function fastTrackDismissed(lang: LangCode): boolean {
  try {
    return browserStorage.readRaw('local', fastTrackKey(lang)) === '1'
  } catch {
    return false
  }
}

export default function LanguagePage({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const requested = searchParams?.get('tab') as Tab | null
  const tab: Tab = requested && TABS.includes(requested) && hasTab(requested, lang) ? requested : 'review'
  const [summary, setSummary] = useState<LanguageSummary | null>(null)

  const refresh = useCallback(() => {
    getOverview()
      .then(data => setSummary(data.languages.find(row => row.code === lang) ?? null))
      .catch(() => undefined)
  }, [lang])

  useEffect(() => refresh(), [refresh])

  const accent = LANGUAGE_ACCENT[lang]
  // The fast-track offer shows on the review tab only, until it's taken or waved away.
  const [dismissed, setDismissed] = useState<LangCode | null>(null)
  const fastTrackHidden = dismissed === lang || fastTrackDismissed(lang)
  const meta = useMemo(
    () =>
      summary && (
        <span className="rounded-md px-2 py-0.5 text-[11px] font-semibold" style={{ background: `${accent}22`, color: accentText(accent) }}>
          {summary.profile.level} · {t(summary.profile.mode === 'reactivation' ? 'Refresher' : 'Beginner')}
        </span>
      ),
    [accent, summary, t],
  )

  return (
    <FeaturePage>
      <Link href="/languages" className="mb-3 inline-flex items-center gap-1 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <ArrowLeft size={14} /> {t('All languages')}
      </Link>
      <PageHeader
        title={<span lang={lang}>{summary?.native_name ?? lang.toUpperCase()}</span>}
        description={summary ? t(summary.name) : undefined}
        meta={meta}
        action={
          <button
            type="button"
            data-tour="tour-tab-settings"
            aria-pressed={tab === 'settings'}
            onClick={() => router.replace(tab === 'settings' ? pathname : `${pathname}?tab=settings`)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-[13px] font-medium transition-colors ${tab === 'settings' ? 'border-[var(--foreground)] text-[var(--foreground)]' : 'border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]'}`}
          >
            <SettingsIcon size={14} /> {t('Settings')}
          </button>
        }
      />
      {summary?.fast_track?.offered && !summary.fast_track.on && ['A0', 'A1', 'A2'].includes(summary.profile.level) && tab === 'review' && !fastTrackHidden && (
        <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5 text-[12.5px]">
          <Rocket size={14} className="shrink-0" style={{ color: accent }} />
          <span className="flex-1">{t('fastTrack.banner', { name: summary.native_name })}</span>
          <button type="button" onClick={() => router.replace(`${pathname}?tab=settings`)} className="font-medium underline-offset-2 hover:underline">
            {t('fastTrack.start')}
          </button>
          <button
            type="button"
            aria-label={t('fastTrack.dismiss')}
            onClick={() => {
              browserStorage.writeRaw('local', fastTrackKey(lang), '1')
              setDismissed(lang)
            }}
            className="rounded p-0.5 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <X size={14} />
          </button>
        </div>
      )}
      <TabBar
        tab={tab}
        lang={lang}
        accent={accent}
        onSelect={name => router.replace(name === 'review' ? pathname : `${pathname}?tab=${name}`)}
      />
      <div className="mx-auto w-full max-w-[760px]">
        {tab === 'review' && <ReviewSession lang={lang} onChange={refresh} />}
        {tab === 'words' && (
          <WordList
            key={`${searchParams?.get('q') ?? ''}|${searchParams?.get('link') ?? ''}`}
            lang={lang}
            counts={summary?.links}
            initialQuery={searchParams?.get('q') ?? ''}
            initialLink={(searchParams?.get('link') as LinkFilter | null) ?? ''}
          />
        )}
        {tab === 'plan' && <Instructor lang={lang} />}
        {tab === 'forms' && <FormsTrainer lang={lang} />}
        {tab === 'script' && lang === 'ja' && <ScriptTrack />}
        {tab === 'talk' && <Conversation lang={lang} />}
        {tab === 'journal' && <Journal lang={lang} />}
        {tab === 'material' && <OwnMaterial lang={lang} />}
        {tab === 'read' && <GradedReading lang={lang} />}
        {tab === 'listen' && <Listening lang={lang} />}
        {tab === 'course' && <Courses lang={lang} />}
        {tab === 'progress' && <Progress lang={lang} />}
        {tab === 'mistakes' && <MistakeLog lang={lang} />}
        {tab === 'settings' && summary && (
          <div className="flex flex-col gap-8">
            <ProfileSettings key={summary.profile.level} summary={summary} onSaved={profile => setSummary({ ...summary, profile })} />
            <FastTrack summary={summary} onDone={refresh} />
            <RetakeTest lang={lang} name={summary.native_name} onDone={refresh} />
          </div>
        )}
      </div>
    </FeaturePage>
  )
}
