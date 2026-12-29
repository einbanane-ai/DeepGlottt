'use client'

import { useTranslation } from 'react-i18next'
import type { LangCode } from '../api'
import { ALPHABETS } from '../lib/alphabets'
import { SpeakButton } from './Speak'

/** Learn › Alphabet: the letters, and the ones that sound different from what you'd expect. */
export default function Alphabet({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const alphabet = ALPHABETS[lang]
  if (!alphabet) return null
  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('alphabet.intro')}</p>
      <p lang={lang} className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4 text-[18px] leading-relaxed tracking-wide">{alphabet.letters}</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {alphabet.sounds.map(([letters, ipa, word, meaning]) => (
          <li key={letters} className="flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3.5 py-2">
            <span lang={lang} className="w-20 shrink-0 text-[17px] font-semibold">{letters}</span>
            <span className="w-14 shrink-0 text-[13px] text-[var(--muted-foreground)]">{ipa === '–' ? '–' : `[${ipa}]`}</span>
            <span className="min-w-0 flex-1 text-[13.5px]">
              <span lang={lang} className="font-medium">{word}</span> <span className="text-[12.5px] text-[var(--muted-foreground)]">{meaning}</span>
            </span>
            <SpeakButton text={word} lang={lang} size={15} />
          </li>
        ))}
      </ul>
    </div>
  )
}
