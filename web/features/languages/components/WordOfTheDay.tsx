'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getWordOfTheDay, type DeskWord } from '../api'
import { SpeakButton } from './Speak'

/** The same word all day (Glotti says it on the Mac too); the languages take turns. */
export default function WordOfTheDay() {
  const { t } = useTranslation()
  const [word, setWord] = useState<DeskWord | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getWordOfTheDay(controller.signal)
      .then(answer => setWord(answer.word))
      .catch(() => setWord(null))
    return () => controller.abort()
  }, [])

  if (!word) return null
  const sentence = word.context || word.example
  return (
    <section
      data-testid="word-of-the-day"
      className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5"
    >
      <p className="text-[12px] text-[var(--muted-foreground)]">
        {t('wotd.title')} · {t(word.language)}
        {word.is_new ? ` · ${t('wotd.comingUp')}` : ''}
      </p>
      <div className="mt-1 flex items-center gap-2">
        <h2 lang={word.lang} className="text-[22px] font-semibold">
          {word.article ? `${word.article} ` : ''}
          {word.word}
        </h2>
        <SpeakButton text={`${word.article ? `${word.article} ` : ''}${word.word}`} lang={word.lang} />
        {word.reading && (
          <span lang={word.lang} className="text-[14px] text-[var(--muted-foreground)]">
            {word.reading}
          </span>
        )}
      </div>
      <p className="text-[13.5px]">{word.meaning}</p>
      {sentence && (
        <p className="mt-2 text-[13px] text-[var(--muted-foreground)]">
          <span lang={word.lang} className="italic">
            {sentence}
          </span>
          {!word.context && word.translation ? ` — ${word.translation}` : ''}
        </p>
      )}
    </section>
  )
}
