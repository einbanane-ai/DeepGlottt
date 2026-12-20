'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, ChevronDown, X } from 'lucide-react'

export interface Option {
  value: string
  label: string
}

/** A dropdown with checkboxes and a search box; selected values show as removable chips. */
export default function MultiSelect({
  options,
  value,
  onChange,
  placeholder,
  label,
}: {
  options: Option[]
  value: string[]
  onChange: (next: string[]) => void
  placeholder: string
  label: string
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (event: MouseEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false)
    }
    const escape = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  const shown = useMemo(() => {
    const q = query.trim().toLocaleLowerCase()
    return options.filter(o => !q || o.label.toLocaleLowerCase().includes(q))
  }, [options, query])
  const byValue = new Map(options.map(o => [o.value, o.label]))
  const toggle = (v: string) => onChange(value.includes(v) ? value.filter(x => x !== v) : [...value, v])

  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen(o => !o)}
        className="flex min-h-[44px] w-full flex-wrap items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-left text-[13.5px] hover:border-[var(--foreground)]/30"
      >
        {value.length === 0 && <span className="text-[var(--muted-foreground)]">{placeholder}</span>}
        {value.map(v => (
          <span key={v} className="inline-flex items-center gap-1 rounded-md bg-[var(--muted)] px-2 py-0.5 text-[12.5px] text-[var(--foreground)]">
            {byValue.get(v) ?? v}
            <span
              role="button"
              tabIndex={0}
              aria-label={t('Remove {{name}}', { name: byValue.get(v) ?? v })}
              onClick={event => {
                event.stopPropagation()
                toggle(v)
              }}
              onKeyDown={event => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  event.stopPropagation()
                  toggle(v)
                }
              }}
              className="rounded text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            >
              <X size={12} />
            </span>
          </span>
        ))}
        <ChevronDown size={16} className="ml-auto shrink-0 text-[var(--muted-foreground)]" />
      </button>
      {open && (
        <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] shadow-lg">
          {options.length > 8 && (
            <input
              autoFocus
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder={t('Search')}
              className="w-full border-b border-[var(--border)] bg-transparent px-3 py-2 text-[13px] outline-none"
            />
          )}
          <ul role="listbox" aria-multiselectable="true" className="max-h-64 overflow-y-auto py-1">
            {shown.map(option => {
              const selected = value.includes(option.value)
              return (
                <li key={option.value}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={selected}
                    onClick={() => toggle(option.value)}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13.5px] hover:bg-[var(--muted)]"
                  >
                    <span className={`flex h-4 w-4 items-center justify-center rounded border ${selected ? 'border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]' : 'border-[var(--border)]'}`}>
                      {selected && <Check size={11} />}
                    </span>
                    {option.label}
                  </button>
                </li>
              )
            })}
            {shown.length === 0 && <li className="px-3 py-2 text-[12.5px] text-[var(--muted-foreground)]">{t('No matches')}</li>}
          </ul>
        </div>
      )}
    </div>
  )
}
