'use client'

import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { Check, Loader2, Search, Table2, X } from 'lucide-react'
import {
  checkForms,
  getFormParadigms,
  getFormTable,
  LANGUAGE_ACCENT,
  newFormSet,
  type FormCheck,
  type FormParadigm,
  type FormSet,
  type FormTable,
  type LangCode,
  accentText,
} from '../api'
import KeyboardButton from './KeyboardButton'

const percent = (score: number) => `${Math.round(score * 100)}%`

/** Same comparison as the server: spacing and capitals don't count, accents do. */
export function normalizeForm(text: string): string {
  return text.normalize('NFC').trim().split(/\s+/).join(' ').toLocaleLowerCase()
}

const stripAccents = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '')

export function gradeForm(given: string, answers: string[]): { correct: boolean; close: boolean } {
  const said = normalizeForm(given)
  if (answers.some(answer => normalizeForm(answer) === said)) return { correct: true, close: false }
  return { correct: false, close: answers.some(answer => stripAccents(normalizeForm(answer)) === stripAccents(said)) }
}

/** Every table of one word. */
function Tables({ lang, tables }: { lang: LangCode; tables: FormTable[] }) {
  return (
    <div className="flex flex-col gap-3">
      {tables.map(table => {
        // When every row has the same label ("present"), the pronoun or frame tells rows apart.
        const sameLabel = new Set(table.rows.map(row => row.label)).size === 1 && table.rows.some(row => row.before)
        return (
        <div key={table.paradigm} className="rounded-xl border border-[var(--border)]">
          <h4 className="border-b border-[var(--border)] px-3 py-1.5 text-[12.5px] font-semibold">{table.name}</h4>
          <table className="w-full text-[13px]">
            <tbody>
              {table.rows.map(row => (
                <tr key={row.cell} className="border-b border-[var(--border)] last:border-0">
                  <td lang={sameLabel ? lang : undefined} className="w-2/5 px-3 py-1 text-[12px] text-[var(--muted-foreground)]">{sameLabel ? row.before : row.label}</td>
                  <td lang={lang} className="px-3 py-1">
                    {!sameLabel && row.before && <span className="text-[var(--muted-foreground)]">{row.before} </span>}
                    <span className="font-medium">{row.forms[0]}</span>
                    {row.forms.length > 1 && <span className="text-[var(--muted-foreground)]"> · {row.forms.slice(1).join(' · ')}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )
      })}
    </div>
  )
}

function WordTables({ lang, word }: { lang: LangCode; word: string }) {
  const { t } = useTranslation()
  const [tables, setTables] = useState<FormTable[] | null>(null)
  useEffect(() => {
    getFormTable(lang, word)
      .then(data => setTables(data.tables))
      .catch(() => setTables([]))
  }, [lang, word])
  if (!tables) return <Loader2 size={14} className="animate-spin text-[var(--muted-foreground)]" />
  if (!tables.length) return <p className="text-[12.5px] text-[var(--muted-foreground)]">{t('forms.noTable')}</p>
  return <Tables lang={lang} tables={tables} />
}

/** What the set will ask for: the pattern, then each word with all its forms. */
function Lesson({ lang, set, lesson, onReady }: { lang: LangCode; set: FormSet; lesson: NonNullable<FormSet['lesson']>; onReady: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <div>
        <h2 className="text-[16px] font-semibold">{set.name}</h2>
        <p className="mt-1.5 text-[13.5px] leading-relaxed">{lesson.tip}</p>
      </div>
      {lesson.words.map(({ word, gloss, rows }) => (
        <section key={word}>
          <h3 className="mb-1.5 text-[14px]">
            <span lang={lang} className="text-[17px] font-semibold">{word}</span>
            {gloss && <span className="ml-2 text-[12.5px] text-[var(--muted-foreground)]">{gloss}</span>}
          </h3>
          <Tables lang={lang} tables={[{ paradigm: set.paradigm, name: set.name, rows }]} />
        </section>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={onReady} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
          {t('forms.lessonReady')}
        </button>
        <p className="min-w-0 flex-1 text-[12.5px] text-[var(--muted-foreground)]">{t('forms.lessonHint')}</p>
      </div>
    </div>
  )
}

/** A set of gaps, one at a time, then the score. A set with a lesson teaches it first. */
function Drill({ lang, set, onAgain, onBack }: { lang: LangCode; set: FormSet; onAgain: () => void; onBack: () => void }) {
  const { t } = useTranslation()
  const [learning, setLearning] = useState(!!set.lesson)
  const [index, setIndex] = useState(0)
  const [answer, setAnswer] = useState('')
  const [given, setGiven] = useState<string[]>([])
  const [shown, setShown] = useState<{ correct: boolean; close: boolean } | null>(null)
  const [table, setTable] = useState(false)
  const [result, setResult] = useState<FormCheck | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const next = useRef<HTMLButtonElement>(null)
  const item = set.items[index]
  const accent = LANGUAGE_ACCENT[lang]

  useEffect(() => {
    if (shown) next.current?.focus()
    else input.current?.focus()
  }, [shown, index, learning])

  function submit(text: string) {
    setShown(gradeForm(text, item.answers))
    setGiven(list => [...list, text])
  }

  async function advance() {
    setTable(false)
    if (index + 1 < set.items.length) {
      setIndex(index + 1)
      setAnswer('')
      setShown(null)
      return
    }
    setBusy(true)
    try {
      setResult(await checkForms(lang, set.paradigm, set.items.map((it, i) => ({ word: it.word, cell: it.cell, given: given[i] ?? '' }))))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (learning && set.lesson) return <Lesson lang={lang} set={set} lesson={set.lesson} onReady={() => setLearning(false)} />

  if (result) {
    return (
      <div className="flex flex-col gap-4">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
          <p className="text-[13px] text-[var(--muted-foreground)]">{set.name}</p>
          <p className="mt-1 text-[28px] font-semibold tabular-nums">{percent(result.score)}</p>
          <p className="text-[12.5px] text-[var(--muted-foreground)]">
            {t('forms.done', { right: result.right, total: result.total })}
            {result.new_best && result.sets > 1 && <span className="ml-2 font-medium" style={{ color: accentText(accent) }}>{t('forms.newBest')}</span>}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={onAgain} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)]">
              {t('forms.again')}
            </button>
            <button type="button" onClick={onBack} className="rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
              {t('forms.back')}
            </button>
          </div>
        </div>
        <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
          {result.results.map((row, i) => (
            <li key={i} className="flex items-center gap-3 px-4 py-2 text-[13px]">
              {row.correct ? <Check size={14} className="shrink-0 text-[var(--dt-good)]" /> : <X size={14} className="shrink-0 text-[var(--destructive)]" />}
              <span lang={lang} className="min-w-0 flex-1">
                <span className="font-medium">{row.answer}</span>
                <span className="ml-2 text-[12px] text-[var(--muted-foreground)]">{row.word} · {set.items[i]?.label}</span>
              </span>
              {!row.correct && row.given && <span lang={lang} className="shrink-0 text-[12px] text-[var(--muted-foreground)] line-through">{row.given}</span>}
            </li>
          ))}
        </ul>
      </div>
    )
  }

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <div className="flex items-center justify-between text-[12px] text-[var(--muted-foreground)]">
        <span>{set.name}</span>
        <span className="tabular-nums">{t('forms.progress', { n: index + 1, total: set.items.length })}</span>
      </div>
      <div className="mt-4">
        <p lang={lang} className="text-[20px] font-semibold">{item.word}</p>
        {item.gloss && <p className="text-[12.5px] text-[var(--muted-foreground)]">{item.gloss}</p>}
        <p className="mt-2 inline-block rounded-md px-2 py-0.5 text-[12px] font-medium" style={{ background: `${accent}1f`, color: accentText(accent) }}>
          {item.label}
        </p>
      </div>
      <form
        onSubmit={event => {
          event.preventDefault()
          if (!shown && answer.trim()) submit(answer)
        }}
        className="mt-4 flex flex-wrap items-center gap-2 text-[17px]"
        lang={lang}
      >
        {item.before && <span className="text-[var(--muted-foreground)]">{item.before}</span>}
        <input
          ref={input}
          value={answer}
          onChange={event => setAnswer(event.target.value)}
          disabled={!!shown}
          lang={lang}
          aria-label={item.label}
          autoCapitalize="off"
          autoCorrect="off"
          autoComplete="off"
          spellCheck={false}
          className={`min-w-0 basis-40 rounded-lg border bg-[var(--background)] px-3 py-1.5 outline-none focus:border-[var(--primary)] ${shown ? (shown.correct ? 'border-[#22a06b]' : 'border-[var(--destructive)]') : 'border-[var(--border)]'}`}
        />
        {item.after && <span className="text-[var(--muted-foreground)]">{item.after}</span>}
        {!shown && <KeyboardButton />}
        {!shown && (
          <div className="flex w-full items-center gap-2 pt-1 text-[13px]">
            <button type="submit" disabled={!answer.trim()} className="rounded-lg bg-[var(--primary)] px-4 py-2 font-medium text-[var(--primary-foreground)] disabled:opacity-50">
              {t('forms.check')}
            </button>
            {set.lesson && (
              <button type="button" onClick={() => setTable(v => !v)} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 hover:bg-[var(--muted)]">
                <Table2 size={13} /> {table ? t('forms.hideTable') : t('forms.showTable')}
              </button>
            )}
            <button type="button" onClick={() => submit('')} className="ml-auto text-[12.5px] text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline">
              {t('forms.reveal')}
            </button>
          </div>
        )}
      </form>
      {!shown && table && <div className="mt-4"><WordTables lang={lang} word={item.word} /></div>}
      {shown && (
        <div className="mt-4 flex flex-col gap-3">
          <p className="text-[13.5px]" role="status">
            {shown.correct ? (
              <span className="font-medium text-[var(--dt-good)]">{t('forms.right')}</span>
            ) : (
              <>
                {t('forms.answer')} <span lang={lang} className="font-semibold">{item.answers[0]}</span>
                {shown.close && <span className="ml-2 text-[12.5px] text-[var(--muted-foreground)]">{t('forms.accents')}</span>}
              </>
            )}
            {shown.correct && item.answers.length > 1 && normalizeForm(answer) !== normalizeForm(item.answers[0]) && (
              <span lang={lang} className="ml-2 text-[12.5px] text-[var(--muted-foreground)]">({item.answers[0]})</span>
            )}
          </p>
          <div className="flex flex-wrap gap-2">
            <button ref={next} type="button" disabled={busy} onClick={() => void advance()} className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-[13px] font-medium text-[var(--primary-foreground)] disabled:opacity-60">
              {busy && <Loader2 size={14} className="animate-spin" />}
              {index + 1 < set.items.length ? t('forms.next') : t('forms.finish')}
            </button>
            <button type="button" onClick={() => setTable(v => !v)} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-[13px] hover:bg-[var(--muted)]">
              <Table2 size={13} /> {table ? t('forms.hideTable') : t('forms.showTable')}
            </button>
          </div>
          {table && <WordTables lang={lang} word={item.word} />}
          {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
        </div>
      )}
    </div>
  )
}

const POS_HEADING: Record<FormParadigm['pos'], string> = { verb: 'forms.verbs', noun: 'forms.nouns', adj: 'forms.adjectives' }

/** Conjugation and declension practice from the Wiktionary tables. */
export default function FormsTrainer({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [paradigms, setParadigms] = useState<FormParadigm[] | null>(null)
  const [set, setSet] = useState<FormSet | null>(null)
  const [loading, setLoading] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lookup, setLookup] = useState('')
  const [looked, setLooked] = useState('')
  const planned = useSearchParams()?.get('paradigm') // from a plan session
  const startedPlanned = useRef(false)

  const load = () => {
    getFormParadigms(lang)
      .then(data => setParadigms(data.paradigms))
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }
  useEffect(load, [lang])
  useEffect(() => {
    if (!planned || startedPlanned.current) return
    startedPlanned.current = true
    void start(planned)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, for the planned paradigm
  }, [planned])

  async function start(paradigm: string, word?: string) {
    setLoading(paradigm)
    setError(null)
    try {
      setSet(await newFormSet(lang, paradigm, word))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(null)
    }
  }

  if (set) {
    return (
      <div className="flex flex-col gap-3">
        <button
          type="button"
          onClick={() => {
            setSet(null)
            load()
          }}
          className="self-start text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
        >
          ← {t('forms.back')}
        </button>
        <Drill
          key={`${set.paradigm}-${set.items.map(i => i.word + i.cell).join()}`}
          lang={lang}
          set={set}
          onAgain={() => void start(set.paradigm)}
          onBack={() => {
            setSet(null)
            load()
          }}
        />
      </div>
    )
  }

  if (paradigms && !paradigms.length) {
    return <p className="rounded-xl bg-[var(--secondary)] p-4 text-[13.5px] text-[var(--muted-foreground)]">{t('forms.none')}</p>
  }

  return (
    <div className="flex flex-col gap-5">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('forms.intro')}</p>
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {!paradigms && <Loader2 size={16} className="animate-spin text-[var(--muted-foreground)]" />}
      {(['verb', 'noun', 'adj'] as const).map(pos => {
        const group = (paradigms ?? []).filter(p => p.pos === pos)
        if (!group.length) return null
        return (
          <section key={pos}>
            <h2 className="mb-2 text-[13px] font-semibold">{t(POS_HEADING[pos])}</h2>
            <ul className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)]">
              {group.map(p => (
                <li key={p.key}>
                  <button
                    type="button"
                    disabled={loading !== null}
                    onClick={() => void start(p.key)}
                    className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-[13px] hover:bg-[var(--muted)]/40 disabled:opacity-60"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{p.name}</span>
                      <span className="block text-[12px] text-[var(--muted-foreground)]">
                        {p.level}
                        {p.suggested ? ` · ${t('forms.forLevel')}` : ''}
                        {p.own_words > 0 ? ` · ${t('forms.ownWords', { count: p.own_words })}` : ''}
                      </span>
                    </span>
                    <span className="shrink-0 text-[12px] tabular-nums text-[var(--muted-foreground)]">
                      {loading === p.key ? <Loader2 size={14} className="animate-spin" /> : p.best !== null ? t('forms.best', { percent: Math.round(p.best * 100) }) : t('forms.start')}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )
      })}
      {paradigms && (
        <section>
          <h2 className="mb-2 text-[13px] font-semibold">{t('forms.lookup')}</h2>
          <form
            onSubmit={event => {
              event.preventDefault()
              setLooked(lookup.trim())
            }}
            className="flex gap-2"
          >
            <input
              value={lookup}
              onChange={event => setLookup(event.target.value)}
              lang={lang}
              maxLength={100}
              placeholder={t('forms.lookupPlaceholder')}
              autoCapitalize="off"
              className="min-w-0 flex-1 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-[13px] outline-none focus:border-[var(--primary)]"
            />
            <KeyboardButton className="self-center" />
            <button type="submit" disabled={!lookup.trim()} aria-label={t('forms.lookup')} className="rounded-lg border border-[var(--border)] px-3 py-2 hover:bg-[var(--muted)] disabled:opacity-50">
              <Search size={14} />
            </button>
          </form>
          {looked && (
            <div className="mt-3">
              <WordTables key={looked} lang={lang} word={looked} />
            </div>
          )}
        </section>
      )}
    </div>
  )
}
