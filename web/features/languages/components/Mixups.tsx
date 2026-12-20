'use client'

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Link from 'next/link'
import { ArrowLeftRight } from 'lucide-react'
import { getMixups, type LangCode, type Mixups as Data } from '../api'

const drillLink = (lang: LangCode, mixup: string) => `/languages/${lang}?tab=plan&drillMixup=${encodeURIComponent(mixup)}`
const button = 'shrink-0 rounded-md border border-[var(--border)] px-2 py-0.5 text-[11.5px] font-medium hover:bg-[var(--muted)]'

/** Where your languages get mixed up: mistakes copied from another language, and
 * look-alike words that mean something else elsewhere. Each can become a drill. */
export default function Mixups({ lang }: { lang: LangCode }) {
  const { t } = useTranslation()
  const [data, setData] = useState<Data | null>(null)

  useEffect(() => {
    getMixups(lang).then(setData).catch(() => setData(null))
  }, [lang])

  if (!data || (!data.groups.length && !data.lookalikes.length)) return null

  return (
    <section className="rounded-xl border border-[#d4882c55] bg-[#d4882c0f] p-4">
      <h2 className="flex items-center gap-2 text-[13px] font-semibold">
        <ArrowLeftRight size={14} className="text-[var(--dt-warn)]" /> {t('mixups.title')}
      </h2>
      <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">{t('mixups.intro')}</p>

      {data.groups.length > 0 && (
        <ul className="mt-3 space-y-3">
          {data.groups.map(group => (
            <li key={group.source} className="rounded-lg bg-[var(--card)] p-3">
              <div className="flex items-center gap-3">
                <span className="flex-1 text-[13px] font-medium">
                  {t('mixups.from', { lang: group.source })}{' '}
                  <span className="font-normal tabular-nums text-[var(--muted-foreground)]">{t('mixups.count', { n: group.count, recent: group.recent })}</span>
                </span>
                <Link href={drillLink(lang, group.source)} className={button}>{t('mistakes.drill')}</Link>
              </div>
              <ul className="mt-1.5 space-y-0.5 text-[12.5px]">
                {group.examples.map((example, i) => (
                  <li key={i}>
                    <span lang={lang} className="text-[#e0525a] line-through">{example.wrong}</span> → <span lang={lang} className="text-[var(--dt-good)]">{example.right}</span>
                    <span className="ml-1.5 text-[var(--muted-foreground)]">{example.why}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}

      {data.lookalikes.length > 0 && (
        <div className="mt-3 rounded-lg bg-[var(--card)] p-3">
          <div className="flex items-center gap-3">
            <span className="flex-1 text-[13px] font-medium">{t('mixups.lookalikes')}</span>
            <Link href={drillLink(lang, 'lookalikes')} className={button}>{t('mistakes.drill')}</Link>
          </div>
          <ul className="mt-1.5 divide-y divide-[var(--border)] text-[12.5px]">
            {data.lookalikes.map(item => (
              <li key={item.lexeme_id} className="py-1.5">
                <span lang={lang} className="font-medium">{item.word}</span>
                <span className="text-[var(--muted-foreground)]"> = {item.meaning}</span>
                <span className="block text-[12px] text-[var(--muted-foreground)]">
                  {item.other_meaning
                    ? t('mixups.looksLikeMeaning', { lang: item.other_name, word: item.term, meaning: item.other_meaning })
                    : t('mixups.looksLike', { lang: item.other_name, word: item.term })}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
