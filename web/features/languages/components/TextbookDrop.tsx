'use client'

import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FileUp } from 'lucide-react'

/** A drop zone for a PDF textbook (also opens the file picker on click). */
export default function TextbookDrop({
  onFile,
  busy,
  compact = false,
}: {
  onFile: (file: File) => void
  busy: boolean
  compact?: boolean
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [wrong, setWrong] = useState(false)

  function take(file: File | undefined) {
    if (!file) return
    const pdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
    setWrong(!pdf)
    if (pdf) onFile(file)
  }

  return (
    <div>
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={e => {
          take(e.target.files?.[0])
          e.target.value = ''
        }}
      />
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        onDragOver={e => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={e => {
          e.preventDefault()
          setOver(false)
          take(e.dataTransfer.files?.[0])
        }}
        className={`flex w-full flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 text-center transition-colors disabled:opacity-60 ${compact ? 'py-6' : 'py-10'} ${over ? 'border-[var(--primary)] bg-[var(--primary)]/5' : 'border-[var(--border)] hover:border-[var(--foreground)]/30 hover:bg-[var(--muted)]/30'}`}
      >
        <FileUp size={compact ? 22 : 28} className="text-[var(--muted-foreground)]" />
        <span className="text-[14px] font-medium text-[var(--foreground)]">{busy ? t('course.uploading') : t('textbook.drop')}</span>
        <span className="text-[12px] text-[var(--muted-foreground)]">{t('textbook.hint')}</span>
      </button>
      {wrong && <p role="alert" className="mt-2 text-[12.5px] text-[var(--destructive)]">{t('textbook.notPdf')}</p>}
    </div>
  )
}
