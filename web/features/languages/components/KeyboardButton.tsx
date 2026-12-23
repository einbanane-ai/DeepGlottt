'use client'

import { useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'
import { Keyboard } from 'lucide-react'
import { Tooltip } from '@/shared/ui/Tooltip'
import { fieldNear, keyboard } from '../lib/keyboards'

/** Shows or hides the on-screen keyboard for the field next to it. */
export default function KeyboardButton({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  const on = useSyncExternalStore(keyboard.subscribe, keyboard.isOn, () => false)
  const label = on ? t('keyboard.hide') : t('keyboard.show')
  return (
    <Tooltip label={label} className={className}>
      <button
        type="button"
        aria-label={label}
        aria-pressed={on}
        // Keep the caret where it is.
        onPointerDown={event => event.preventDefault()}
        onMouseDown={event => event.preventDefault()}
        onClick={event => {
          keyboard.set(!on)
          if (!on) fieldNear(event.currentTarget)?.focus()
        }}
        className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border)] hover:bg-[var(--muted)] ${on ? 'bg-[var(--muted)] text-[var(--foreground)]' : 'text-[var(--muted-foreground)]'}`}
      >
        <Keyboard size={16} />
      </button>
    </Tooltip>
  )
}
