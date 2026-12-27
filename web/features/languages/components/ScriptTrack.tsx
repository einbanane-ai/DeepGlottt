'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, PenLine, X } from 'lucide-react'
import {
  getScript,
  getScriptCharacter,
  LANGUAGE_ACCENT,
  recordScriptPractice,
  type KanaCell,
  type ScriptCharacter,
  type ScriptOverview,
} from '../api'
import { DrawPad, StrokeOrder } from './StrokePad'

const ACCENT = LANGUAGE_ACCENT.ja

const KANA_STYLE: Record<string, string> = {
  known: 'bg-[#22a06b1f] text-[var(--dt-good)]',
  learning: 'bg-[#d4882c1f] text-[var(--dt-warn)]',
}

/** One character opened: stroke order, what it means and is made of, and writing practice. */
function CharacterPanel({ char, onClose, onPractised }: { char: string; onClose: () => void; onPractised: () => void }) {
  const { t } = useTranslation()
  const [info, setInfo] = useState<ScriptCharacter | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [trace, setTrace] = useState(true)
  const [round, setRound] = useState(0)
  const panel = useRef<HTMLElement>(null)

  // The page scrolls inside the app's own container, so bring the panel itself into view.
  useEffect(() => {
    panel.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [char])

  // The panel is keyed by its character, so everything here starts fresh for the next one.
  useEffect(() => {
    getScriptCharacter(char)
      .then(setInfo)
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [char])

  async function done(mistakes: number) {
    try {
      const practice = await recordScriptPractice(char, mistakes)
      setInfo(current => (current ? { ...current, practice } : current))
      onPractised()
    } catch {
      /* the drawing still counted for the learner; the tally just didn't save */
    }
  }

  return (
    <section ref={panel} className="scroll-mt-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5" aria-label={char}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <span lang="ja" className="text-[40px] leading-none">{char}</span>
          {info?.kind === 'kana' && <span className="text-[15px] text-[var(--muted-foreground)]">{info.romaji}</span>}
          {info?.kind === 'kanji' && info.meanings && <span className="text-[14px]">{info.meanings.slice(0, 4).join(', ')}</span>}
        </div>
        <button type="button" onClick={onClose} aria-label={t('script.close')} className="rounded-md p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
          <X size={16} />
        </button>
      </div>
      {error && <p role="alert" className="mt-3 text-[12.5px] text-[var(--destructive)]">{error}</p>}
      {!info && !error && <Loader2 size={16} className="mt-4 animate-spin text-[var(--muted-foreground)]" />}
      {info && (
        <div className="mt-4 grid gap-5 sm:grid-cols-2">
          <div className="flex flex-col gap-4">
            <StrokeOrder strokes={info.strokes} accent={ACCENT} />
            {info.kind === 'kanji' && (
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
                {!!info.on?.length && (
                  <>
                    <dt className="text-[var(--muted-foreground)]">{t('script.on')}</dt>
                    <dd lang="ja">{info.on.join('、')}</dd>
                  </>
                )}
                {!!info.kun?.length && (
                  <>
                    <dt className="text-[var(--muted-foreground)]">{t('script.kun')}</dt>
                    <dd lang="ja">{info.kun.join('、')}</dd>
                  </>
                )}
                <dt className="text-[var(--muted-foreground)]">{t('script.strokesLabel')}</dt>
                <dd className="tabular-nums">
                  {info.strokes.length}
                  {info.grade ? ` · ${t('script.grade', { n: info.grade })}` : ''}
                  {info.jlpt ? ` · ${t('script.jlptOld', { n: info.jlpt })}` : ''}
                </dd>
              </dl>
            )}
            {!!info.parts?.length && (
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold">{t('script.parts')}</h3>
                <ul className="flex flex-wrap gap-2">
                  {info.parts.map((part, i) => (
                    <li key={i} className="flex items-center gap-2 rounded-lg border border-[var(--border)] px-2.5 py-1 text-[12.5px]">
                      <span lang="ja" className="text-[18px] leading-none">{part.char}</span>
                      <span>{part.meanings?.[0] ?? ''}</span>
                      {part.radical && (
                        <span className="rounded px-1 text-[10.5px] font-medium" style={{ background: `${ACCENT}1f`, color: ACCENT }}>
                          {t('script.radical')}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {!!info.words?.length && (
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold">{t('script.words')}</h3>
                <ul className="flex flex-col gap-1 text-[13px]">
                  {info.words.map(word => (
                    <li key={word.word} className="flex items-baseline gap-2">
                      <span lang="ja" className={`text-[15px] ${word.status ? 'font-medium' : ''}`}>{word.word}</span>
                      {word.reading && word.reading !== word.word && <span lang="ja" className="text-[12px] text-[var(--muted-foreground)]">{word.reading}</span>}
                      <span className="min-w-0 truncate text-[12px] text-[var(--muted-foreground)]">{word.gloss}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          <div className="flex flex-col items-center gap-3">
            <div className="flex items-center gap-2 text-[12.5px]">
              <PenLine size={13} className="text-[var(--muted-foreground)]" />
              <span className="font-semibold">{t('script.write')}</span>
              <div className="ml-2 inline-flex rounded-lg border border-[var(--border)] p-0.5" role="group">
                {([true, false] as const).map(mode => (
                  <button
                    key={String(mode)}
                    type="button"
                    aria-pressed={trace === mode}
                    onClick={() => {
                      setTrace(mode)
                      setRound(r => r + 1)
                    }}
                    className={`rounded-md px-2 py-0.5 ${trace === mode ? 'bg-[var(--muted)] font-medium' : 'text-[var(--muted-foreground)]'}`}
                  >
                    {mode ? t('script.trace') : t('script.memory')}
                  </button>
                ))}
              </div>
            </div>
            <DrawPad key={`${char}-${round}`} strokes={info.strokes} accent={ACCENT} trace={trace} onDone={mistakes => void done(mistakes)} />
            <p className="text-[12px] text-[var(--muted-foreground)]">
              {info.practice.drawn ? t('script.practised', { drawn: info.practice.drawn, clean: info.practice.clean }) : t('script.notYet')}
            </p>
          </div>
        </div>
      )}
    </section>
  )
}

function KanaGrid({ title, cells, onOpen }: { title: string; cells: KanaCell[]; onOpen: (char: string) => void }) {
  return (
    <div>
      <h3 className="mb-1.5 text-[12.5px] font-medium text-[var(--muted-foreground)]">{title}</h3>
      <ul className="grid grid-cols-5 gap-1 sm:grid-cols-10">
        {cells.map(cell => (
          <li key={cell.char}>
            <button
              type="button"
              onClick={() => onOpen(cell.char)}
              className={`relative flex w-full flex-col items-center rounded-lg py-1.5 hover:ring-1 hover:ring-[var(--border)] ${KANA_STYLE[cell.status ?? ''] ?? 'bg-[var(--muted)]/40'}`}
            >
              <span lang="ja" className="text-[19px] leading-tight">{cell.char}</span>
              <span className="text-[10.5px]">{cell.romaji}</span>
              {cell.clean > 0 && <span aria-hidden className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full" style={{ background: ACCENT }} />}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Japanese script: kana first, then the kanji of the learner's own words. */
export default function ScriptTrack() {
  const { t } = useTranslation()
  const [data, setData] = useState<ScriptOverview | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    getScript()
      .then(setData)
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [])
  useEffect(load, [load])

  const openChar = (char: string) => setOpen(char)

  if (error) return <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>
  if (!data) return <Loader2 size={16} className="animate-spin text-[var(--muted-foreground)]" />

  const hiragana = data.kana.filter(k => k.script === 'hiragana')
  const katakana = data.kana.filter(k => k.script === 'katakana')

  return (
    <div className="flex flex-col gap-6">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('script.intro')}</p>
      {open && <CharacterPanel key={open} char={open} onClose={() => setOpen(null)} onPractised={load} />}

      <section>
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <h2 className="text-[13px] font-semibold">{t('script.kana')}</h2>
          <span className="text-[12px] tabular-nums text-[var(--muted-foreground)]">{t('script.kanaLearned', { n: data.kana_learned, total: data.kana.length })}</span>
        </div>
        <div className="flex flex-col gap-3">
          <KanaGrid title={t('script.hiragana')} cells={hiragana} onOpen={openChar} />
          <KanaGrid title={t('script.katakana')} cells={katakana} onOpen={openChar} />
        </div>
      </section>

      <section>
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <h2 className="text-[13px] font-semibold">{t('script.yourKanji')}</h2>
          <span className="text-[12px] tabular-nums text-[var(--muted-foreground)]">{data.kanji.length}</span>
        </div>
        <p className="mb-2 text-[12.5px] text-[var(--muted-foreground)]">{data.kanji.length ? t('script.kanjiIntro') : t('script.noKanji')}</p>
        {data.kanji.length > 0 && (
          <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5">
            {data.kanji.map(kanji => (
              <li key={kanji.char}>
                <button
                  type="button"
                  onClick={() => openChar(kanji.char)}
                  className="relative flex w-full flex-col items-center rounded-xl border border-[var(--border)] px-2 py-2 text-center hover:bg-[var(--muted)]/40"
                >
                  <span lang="ja" className="text-[26px] leading-tight">{kanji.char}</span>
                  <span className="w-full truncate text-[11.5px]">{kanji.meanings[0] ?? ''}</span>
                  <span lang="ja" className="w-full truncate text-[11px] text-[var(--muted-foreground)]">{kanji.words.join('・')}</span>
                  {kanji.clean > 0 && <span aria-hidden className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full" style={{ background: ACCENT }} />}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {data.coming.length > 0 && (
        <section>
          <h2 className="mb-1 text-[13px] font-semibold">{t('script.coming')}</h2>
          <p className="mb-2 text-[12.5px] text-[var(--muted-foreground)]">{t('script.comingIntro')}</p>
          <ul className="flex flex-wrap gap-2">
            {data.coming.map(kanji => (
              <li key={kanji.char}>
                <button
                  type="button"
                  onClick={() => openChar(kanji.char)}
                  className="flex items-center gap-2 rounded-lg border border-dashed border-[var(--border)] px-2.5 py-1.5 text-[12.5px] hover:bg-[var(--muted)]/40"
                >
                  <span lang="ja" className="text-[18px] leading-none">{kanji.char}</span>
                  <span className="text-[var(--muted-foreground)]">{kanji.meanings[0] ?? ''}</span>
                  <span lang="ja" className="text-[11.5px] text-[var(--muted-foreground)]">{kanji.word}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="text-[11px] text-[var(--muted-foreground)]">{t('script.credits')}</p>
    </div>
  )
}
