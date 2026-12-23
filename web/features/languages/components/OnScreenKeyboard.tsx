'use client'

import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowBigUp, ChevronDown, Delete } from 'lucide-react'
import { languageName, type LangCode } from '../api'
import { applyEdit, deleteBack, insertText, KEYBOARDS, keyboard, markBefore, shifted, type Edit, type Field } from '../lib/keyboards'

const KEY = 'flex h-10 min-w-0 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--card)] text-[16px] text-[var(--foreground)] shadow-sm select-none hover:bg-[var(--muted)] active:translate-y-px active:bg-[var(--muted)] sm:h-11'

export default function OnScreenKeyboard({ field, lang }: { field: Field; lang: LangCode }) {
  const { t, i18n } = useTranslation()
  const [shift, setShift] = useState(false)
  const layout = KEYBOARDS[lang]

  // The page has just become shorter: keep the field in what is left of it.
  useEffect(() => {
    const frame = requestAnimationFrame(() => field.scrollIntoView({ block: 'nearest' }))
    return () => cancelAnimationFrame(frame)
  }, [field])

  function edit(change: (value: string, start: number, end: number) => Edit) {
    if (!field.isConnected || field.disabled) return
    const end = field.selectionEnd ?? field.value.length
    applyEdit(field, change(field.value, field.selectionStart ?? end, end))
  }

  function type(key: string) {
    edit((value, start, end) => insertText(value, start, end, key, field.maxLength))
    // Shift is for one letter; katakana stays until switched back.
    if (!layout.kana) setShift(false)
  }

  const button = (id: string, label: ReactNode, press: () => void, options: { name?: string; grow?: number; pressed?: boolean } = {}) => (
    <button
      key={id}
      type="button"
      aria-label={options.name}
      aria-pressed={options.pressed}
      onClick={press}
      style={{ flex: `${options.grow ?? 1} 1 0` }}
      className={`${KEY} ${options.pressed ? 'border-[var(--primary)] bg-[var(--muted)]' : ''}`}
    >
      {label}
    </button>
  )
  const letter = (key: string, index: number) => {
    if (!key) return <span key={`gap${index}`} style={{ flex: '1 1 0' }} />
    const shown = shift ? shifted(key) : key
    return button(key, shown, () => type(shown))
  }
  const last = layout.rows.length - 1
  const backspace = button('back', <Delete size={18} />, () => edit(deleteBack), { name: t('keyboard.backspace'), grow: 1.6 })
  const capitals = button('shift', <ArrowBigUp size={18} fill={shift ? 'currentColor' : 'none'} />, () => setShift(s => !s), { name: t('keyboard.shift'), grow: 1.6, pressed: shift })

  return (
    <div
      data-keyboard-dock
      role="group"
      aria-label={t('keyboard.of', { language: languageName(lang, i18n.language) })}
      // Clicking a key must not take the focus (and the caret) from the field.
      onPointerDown={event => event.preventDefault()}
      onMouseDown={event => event.preventDefault()}
      // Space on a focused key types; it isn't the review page's "show answer".
      onKeyDown={event => event.stopPropagation()}
      className="shrink-0 border-t border-[var(--border)] bg-[var(--secondary)] px-1.5 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
    >
      <div className="mx-auto flex max-w-[680px] flex-col gap-1.5">
        <div className="flex items-center justify-between px-1 text-[12px] text-[var(--muted-foreground)]">
          <span>{t('keyboard.of', { language: languageName(lang, i18n.language) })}</span>
          <button type="button" aria-label={t('keyboard.hide')} onClick={() => keyboard.set(false)} className="rounded-md p-1 hover:bg-[var(--muted)]">
            <ChevronDown size={16} />
          </button>
        </div>
        <div lang={lang} className="flex flex-col gap-1 sm:gap-1.5">
          {layout.rows.map((row, i) => (
            <div key={i} className="flex gap-1 sm:gap-1.5">
              {i === last && !layout.kana && capitals}
              {row.map(letter)}
              {i === last && !layout.kana && backspace}
            </div>
          ))}
          <div className="flex gap-1 sm:gap-1.5">
            {layout.kana && button('kana', shift ? 'あ' : 'ア', () => setShift(s => !s), { name: shift ? t('keyboard.hiragana') : t('keyboard.katakana'), grow: 1.4 })}
            {layout.kana && button('marks', '゛゜小', () => edit((value, _start, end) => markBefore(value, end)), { name: t('keyboard.marks'), grow: 1.8 })}
            {layout.left.map(key => button(key, key, () => type(key)))}
            {button('space', <span className="text-[12px] text-[var(--muted-foreground)]">{t('Space')}</span>, () => type(layout.kana ? '　' : ' '), { grow: layout.kana ? 2.5 : 5 })}
            {layout.right.map(key => button(key, key, () => type(key)))}
            {layout.kana && backspace}
          </div>
        </div>
      </div>
    </div>
  )
}
