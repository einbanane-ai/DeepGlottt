'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import { AlertTriangle, ArrowDownLeft, Equal, Eye, Link2, Sprout, Volume2 } from 'lucide-react'
import { getSetup, LANGUAGE_ACCENT, languageName, LINK_LANGUAGE, type LangCode, type Ruby, type Word, type WordLink } from '../api'
import { SpeakButton } from './Speak'

const TutorTools = dynamic(() => import('./TutorTools'))

/** Gender colours follow the common learner convention: blue m, red f, green n. */
const GENDER_STYLE: Record<string, string> = {
  m: 'text-[#3b82f6]',
  f: 'text-[#e0525a]',
  n: 'text-[var(--dt-good)]',
  c: 'text-[#8b5cf6]',
}

const ARTICLES: Partial<Record<LangCode, Record<string, string>>> = {
  de: { m: 'der', f: 'die', n: 'das', 'm pl': 'die', 'f pl': 'die', 'n pl': 'die' },
  fr: { m: 'le', f: 'la', 'm pl': 'les', 'f pl': 'les' },
  // Dutch: "de" for common (m/f) nouns, "het" for neuter; every plural takes "de".
  nl: { m: 'de', f: 'de', c: 'de', n: 'het', 'm pl': 'de', 'f pl': 'de', 'c pl': 'de', 'n pl': 'de' },
}

const POS_LABEL: Record<string, string> = {
  noun: 'noun', verb: 'verb', adj: 'adjective', adv: 'adverb', pron: 'pronoun', det: 'determiner',
  article: 'article', prep: 'preposition', postp: 'postposition', conj: 'conjunction', particle: 'particle',
  num: 'numeral', intj: 'interjection', contraction: 'contraction', counter: 'counter', adnominal: 'adnominal',
  kana: 'kana',
}

function genderKey(gender?: string): string | undefined {
  return gender?.split(' ')[0]
}

/** French nouns with an "h aspiré" keep le/la: "le héros", never "l'héros". */
const H_ASPIRE = /^(hache|hachis|haie|haillon|haine|hall(?!u)|halo(?!g)|halte|hamac|hamburger|hameau|hamster|hanche|hand|handicap|hangar|hanneton|hantise|haras|harcèlement|hardiesse|harem|hareng|haricot|harnais|harpe|hasard|hâte|hausse|haut|hauteur|havre|hérisson|hernie|héron|héros|hêtre|heurt|hibou|hiérarchie|hippie|hobby|hochet|hockey|hollandais|homard|hongrois|honte|hoquet|horde|hors|hot-dog|hotte|houblon|houle|housse|houx|hublot|huée|huit|hurlement|hutte)/i

export function articleFor(word: Word): string | null {
  if (!word.gender || word.pos !== 'noun') return null
  const table = ARTICLES[word.lang]
  if (!table) return null
  const article = table[word.gender] ?? table[word.gender.split(' ')[0]]
  if (!article) return null
  if (word.lang === 'fr' && (article === 'le' || article === 'la') && /^[aeiouhàâæéèêëîïôœûù]/i.test(word.word) && !/^(onze|oui|ouistiti)/i.test(word.word) && !H_ASPIRE.test(word.word)) return "l'"
  return article
}

/** Render text with furigana: each [kanji, reading] segment becomes <ruby>. */
export function RubyText({ text, ruby, show = true }: { text: string; ruby?: Ruby; show?: boolean }) {
  if (!ruby?.length || !show) return <>{text}</>
  const parts: ReactNode[] = []
  let rest = text
  ruby.forEach(([base, reading], index) => {
    const at = rest.indexOf(base)
    if (at < 0) return
    if (at > 0) parts.push(rest.slice(0, at))
    parts.push(
      <ruby key={index}>
        {base}
        <rt className="text-[0.45em] font-normal tracking-normal text-[var(--muted-foreground)]">{reading}</rt>
      </ruby>,
    )
    rest = rest.slice(at + base.length)
  })
  if (rest) parts.push(rest)
  return <>{parts}</>
}

export function AudioButton({ src, label }: { src?: string; label: string }) {
  const audio = useRef<HTMLAudioElement | null>(null)
  if (!src) return null
  return (
    <button
      type="button"
      aria-label={label}
      onClick={event => {
        event.stopPropagation()
        audio.current ??= new Audio(src)
        audio.current.currentTime = 0
        void audio.current.play().catch(() => undefined)
      }}
      className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
    >
      <Volume2 size={17} strokeWidth={1.7} />
    </button>
  )
}

/** The prompt side: the word itself (with article for gendered nouns). */
export function WordFront({ word, showReading = false }: { word: Word; showReading?: boolean }) {
  const { t } = useTranslation()
  const article = articleFor(word)
  const gender = genderKey(word.gender)
  const isKana = word.pos === 'kana'
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <div
        lang={word.lang}
        className={`font-semibold leading-tight tracking-[-0.01em] text-[var(--foreground)] ${isKana ? 'text-[88px]' : word.lang === 'ja' ? 'text-[48px]' : 'text-[42px]'}`}
      >
        {article && <span className={`mr-2 font-normal ${gender ? GENDER_STYLE[gender] ?? '' : ''}`}>{article}</span>}
        <span className={!article && gender && word.pos === 'noun' ? GENDER_STYLE[gender] ?? '' : ''}>
          {word.lang === 'ja' ? <RubyText text={word.word} ruby={word.ruby} show={showReading} /> : word.word}
        </span>
      </div>
      {word.lang === 'pl' && word.pos === 'noun' && word.gender && (
        <span className={`text-[12px] font-medium ${gender ? GENDER_STYLE[gender] ?? '' : ''}`}>
          {t(`gender.${gender}`)}
        </span>
      )}
      {word.parts_of_speech?.length ? (
        <div className="flex flex-wrap justify-center gap-1.5">
          {word.parts_of_speech.map(pos => (
            <span key={pos} className="rounded-md bg-[var(--muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted-foreground)]">
              {t(`pos.${POS_LABEL[pos] ?? 'other'}`)}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  )
}

const DECKS = new Set(['de', 'fr', 'pl', 'ja', 'nl'])
// Cognates in these always show; others only for languages the learner is fluent in.
const ALWAYS = new Set(['en', 'de', 'fr', 'pl', 'ja', 'nl', 'la', 'grc'])

let fluentCache: Promise<string[]> | null = null
function useFluent(): string[] {
  const [fluent, setFluent] = useState<string[]>(['en'])
  useEffect(() => {
    fluentCache ??= getSetup().then(s => s.fluent ?? ['en']).catch(() => ['en'])
    let live = true
    void fluentCache.then(value => live && setFluent(value))
    return () => {
      live = false
    }
  }, [])
  return fluent
}

function LinkTerm({ link }: { link: WordLink }) {
  const term = (
    <span lang={link.lang} className="font-semibold text-[var(--foreground)]">
      {link.term}
    </span>
  )
  if (!link.target || !DECKS.has(link.lang)) return term
  return (
    <Link
      href={`/languages/${link.lang}?tab=words&q=${encodeURIComponent(link.term)}`}
      onClick={event => event.stopPropagation()}
      className="underline decoration-dotted underline-offset-2 hover:decoration-solid"
      style={{ textDecorationColor: LANGUAGE_ACCENT[link.lang as LangCode] }}
    >
      {term}
    </Link>
  )
}

function LinkStatus({ link }: { link: WordLink }) {
  const { t } = useTranslation()
  if (!link.target || !link.status || link.status === 'new' || link.status === 'skipped') return null
  const known = link.status === 'known' || link.status === 'mature'
  return (
    <span className={`ml-1.5 rounded px-1.5 py-px text-[10.5px] font-medium ${known ? 'bg-[#22a06b1f] text-[var(--dt-good)]' : 'bg-[#d4882c1f] text-[var(--dt-warn)]'}`}>
      {t(known ? 'links.youKnowIt' : 'links.learningIt')}
    </span>
  )
}

/** Polyglott connections: false friends first, then borrowings, cognates and relatives. */
export function WordConnections({ links }: { links?: WordLink[] }) {
  const { t, i18n } = useTranslation()
  const fluent = useFluent()
  const shown = (links ?? []).filter(l => ALWAYS.has(l.lang) || fluent.includes(l.lang))
  if (!shown.length) return null
  const lang = (code: string) => (LINK_LANGUAGE[code] ? t(LINK_LANGUAGE[code]) : languageName(code, i18n.language))
  return (
    <section aria-label={t('Word connections')} className="space-y-1.5">
      {shown.map((link, index) => {
        if (link.kind === 'false_friend' && link.lang !== 'en') {
          // Between your languages: looks like a word in another deck, means something else.
          return (
            <p key={index} className="flex gap-2 rounded-lg bg-[#d4882c14] px-3 py-2 text-[13px] leading-snug text-[var(--foreground)]">
              <AlertTriangle size={15} className="mt-px shrink-0 text-[var(--dt-warn)]" />
              <span>
                <span className="font-semibold text-[var(--dt-warn)]">{t('links.falseFriendIn', { lang: lang(link.lang) })}: </span>
                <LinkTerm link={link} />
                {link.gloss && <span> · {link.gloss}</span>}
                <LinkStatus link={link} />
              </span>
            </p>
          )
        }
        if (link.kind === 'false_friend') {
          return (
            <p key={index} className="flex gap-2 rounded-lg bg-[#d4882c14] px-3 py-2 text-[13px] leading-snug text-[var(--foreground)]">
              <AlertTriangle size={15} className="mt-px shrink-0 text-[var(--dt-warn)]" />
              <span>
                <span className="font-semibold text-[var(--dt-warn)]">{t('links.falseFriend')}: </span>
                {t('links.notEnglish', { term: link.term, means: link.means ?? '' })}
              </span>
            </p>
          )
        }
        const Icon =
          link.kind === 'borrowed' ? ArrowDownLeft
            : link.kind === 'cognate' ? (link.same ? Equal : Link2)
              : link.kind === 'root' ? Sprout
                : link.kind === 'look_alike' ? Eye
                  : Link2
        const label =
          link.kind === 'borrowed' ? t('links.borrowedFrom', { lang: lang(link.lang) })
            : link.kind === 'cognate' && link.lang !== 'en' ? t('links.relatedIn', { lang: lang(link.lang) })
            : link.kind === 'cognate' ? t(link.same ? 'links.sameInEnglish' : 'links.relatedEnglish')
              : link.kind === 'root' ? t('links.rootFrom', { lang: lang(link.lang) })
                : link.kind === 'look_alike' ? t('links.lookAlike', { lang: lang(link.lang) })
                  : t('links.relatedIn', { lang: lang(link.lang) })
        return (
          <p key={index} className="flex items-start gap-2 px-1 text-[13px] leading-snug text-[var(--muted-foreground)]">
            <Icon size={14} className="mt-0.5 shrink-0" />
            <span>
              {label}: <LinkTerm link={link} />
              {link.gloss && <span> · {link.gloss}</span>}
              <LinkStatus link={link} />
            </span>
          </p>
        )
      })}
    </section>
  )
}

/** The main meaning of each part of speech; the rest (idioms, rare or regional uses) behind a toggle. */
function Meanings({ word }: { word: Word }) {
  const { t } = useTranslation()
  const [all, setAll] = useState(false)
  const multiplePos = (word.parts_of_speech?.length ?? 0) > 1
  const seen = new Set<string>()
  const main: number[] = []
  word.glosses.forEach((gloss, index) => {
    const pos = gloss.pos || word.pos
    if (index === 0 || !seen.has(pos)) main.push(index)
    seen.add(pos)
  })
  const shown = all ? word.glosses.map((_, i) => i) : main
  const hidden = word.glosses.length - main.length
  return (
    <div>
      <ol className="space-y-1.5">
        {shown.map(index => {
          const gloss = word.glosses[index]
          const extra = !main.includes(index)
          return (
            <li key={index} className={`flex gap-2.5 leading-snug ${extra ? 'text-[13.5px] text-[var(--muted-foreground)]' : 'text-[15px] text-[var(--foreground)]'}`}>
              <span className="mt-0.5 w-4 shrink-0 text-right text-[12px] tabular-nums text-[var(--muted-foreground)]">{index + 1}</span>
              <span>
                {gloss.text}
                {(gloss.tags.length > 0 || multiplePos) && (
                  <span className="ml-2 text-[11.5px] text-[var(--muted-foreground)]">
                    {[multiplePos ? t(`pos.${POS_LABEL[gloss.pos] ?? 'other'}`) : null, ...gloss.tags].filter(Boolean).join(' · ')}
                  </span>
                )}
              </span>
            </li>
          )
        })}
      </ol>
      {hidden > 0 && (
        <button type="button" onClick={e => { e.stopPropagation(); setAll(a => !a) }} className="mt-1.5 pl-6 text-[12px] text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline">
          {all ? t('meanings.fewer') : t('meanings.more', { n: hidden })}
        </button>
      )}
    </div>
  )
}

/** The answer side: meaning, pronunciation, forms, examples, word origin. */
export function WordBack({ word }: { word: Word }) {
  const { t } = useTranslation()
  const [showForms, setShowForms] = useState(false)
  const isKana = word.pos === 'kana'
  return (
    <div className="flex flex-col gap-5 text-left">
      <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center text-[13px] text-[var(--muted-foreground)]">
        {word.lang === 'ja' && word.reading && word.reading !== word.word && (
          <span lang="ja" className="text-[16px] text-[var(--foreground)]">{word.reading}</span>
        )}
        {word.romanization && !isKana && <span className="italic">{word.romanization}</span>}
        {word.ipa && <span className="font-mono text-[12.5px]">{word.ipa}</span>}
        {word.audio ? <AudioButton src={word.audio} label={t('Play pronunciation')} /> : !isKana && <SpeakButton text={word.word} lang={word.lang} size={17} />}
      </div>

      {!isKana && <Meanings word={word} />}
      {isKana && (
        <p className="text-center text-[28px] font-medium text-[var(--foreground)]">{word.romanization}</p>
      )}

      <WordConnections links={word.links} />

      {word.alt_spellings?.length ? (
        <p className="-mt-2 text-[12px] text-[var(--muted-foreground)]">
          {t('Also written')}: <span lang={word.lang}>{word.alt_spellings.join(', ')}</span>
        </p>
      ) : null}

      {word.contexts?.length ? (
        <div className="space-y-2 rounded-xl border border-[var(--border)] px-4 py-3">
          <p className="text-[11.5px] font-medium text-[var(--muted-foreground)]">{t('material.fromYourReading')}</p>
          {word.contexts.map((context, index) => (
            <div key={index}>
              <p lang={word.lang} className="text-[14.5px] leading-relaxed">{context.text}</p>
              <p className="text-[11.5px] text-[var(--muted-foreground)]">{context.source}</p>
            </div>
          ))}
        </div>
      ) : null}

      {word.examples?.length ? (
        <div className="space-y-2.5 rounded-xl bg-[var(--secondary)] px-4 py-3">
          {word.examples.map((example, index) => (
            <div key={index}>
              <div className="flex items-start gap-1">
                <p lang={word.lang} className="min-w-0 flex-1 text-[14.5px] leading-relaxed text-[var(--foreground)]">
                  <RubyText text={example.text} ruby={example.ruby} />
                </p>
                <SpeakButton text={example.text} lang={word.lang} size={14} />
              </div>
              {example.roman && <p className="text-[12px] italic text-[var(--muted-foreground)]">{example.roman}</p>}
              <p className="text-[12.5px] text-[var(--muted-foreground)]">{example.en}</p>
            </div>
          ))}
        </div>
      ) : null}

      {word.forms?.length ? (
        <div>
          <button
            type="button"
            onClick={() => setShowForms(value => !value)}
            className="text-[12px] font-medium text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline"
          >
            {showForms ? t('Hide forms') : t('Show forms')}
          </button>
          {showForms && (
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
              {word.forms.map((form, index) => (
                <div key={index} className="contents">
                  <dt className="text-[var(--muted-foreground)]">{form.tags.join(' ')}</dt>
                  <dd lang={word.lang} className="text-[var(--foreground)]">{form.form}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      ) : null}

      {word.etymology && (
        <p className="border-l-2 border-[var(--border)] pl-3 text-[12.5px] leading-relaxed text-[var(--muted-foreground)]">
          <span className="font-medium text-[var(--foreground)]">{t('Origin')}: </span>
          {word.etymology}
        </p>
      )}

      <TutorTools word={word} />
    </div>
  )
}
