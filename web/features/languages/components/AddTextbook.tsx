'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRouter } from 'next/navigation'
import { uploadCourse, type LanguageSummary, type LangCode } from '../api'
import TextbookDrop from './TextbookDrop'

/** Dashboard panel: choose the language, drop a PDF, land on that language's Textbook tab. */
export default function AddTextbook({ languages, onClose }: { languages: LanguageSummary[]; onClose: () => void }) {
  const { t } = useTranslation()
  const router = useRouter()
  const choices = languages.filter(l => l.profile.active).length ? languages.filter(l => l.profile.active) : languages
  const [lang, setLang] = useState<LangCode>(choices[0]?.code ?? 'de')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function upload(file: File) {
    setBusy(true)
    setError(null)
    try {
      await uploadCourse(lang, file)
      router.push(`/languages/${lang}?tab=course`)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setBusy(false)
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[15px] font-semibold">{t('textbook.title')}</h2>
        <button type="button" onClick={onClose} className="text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">{t('Cancel')}</button>
      </div>
      <p className="text-[13px] text-[var(--muted-foreground)]">{t('course.intro')}</p>
      <label className="flex items-center gap-2 text-[13px]">
        {t('textbook.language')}
        <select value={lang} onChange={e => setLang(e.target.value as LangCode)} className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-2 py-1.5 text-[13px]">
          {choices.map(l => <option key={l.code} value={l.code}>{l.native_name} · {t(l.name)}</option>)}
        </select>
      </label>
      <TextbookDrop busy={busy} onFile={file => void upload(file)} />
      {error && <p role="alert" className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
    </section>
  )
}
