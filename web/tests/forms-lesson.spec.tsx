import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('next/navigation', () => ({ useSearchParams: () => new URLSearchParams('paradigm=present') }))
vi.mock('@/features/languages/components/KeyboardButton', () => ({ default: () => null }))

const row = { cell: '1s', forms: ['jestem'], before: 'ja', after: '', label: 'present' }
const api = vi.hoisted(() => ({
  LANGUAGE_ACCENT: { pl: '#d4882c' },
  accentText: (color: string) => color,
  checkForms: vi.fn(),
  getFormParadigms: vi.fn(async () => ({ paradigms: [] })),
  getFormTable: vi.fn(),
  newFormSet: vi.fn(),
}))
vi.mock('@/features/languages/api', () => api)

import FormsTrainer from '@/features/languages/components/FormsTrainer'

it('teaches the pattern and the tables before asking for a form', async () => {
  api.newFormSet.mockResolvedValue({
    paradigm: 'present',
    name: 'Present tense',
    items: [{ ...row, word: 'być', gloss: 'to be', answers: ['jestem'] }],
    lesson: { tip: 'The ending shows who.', words: [{ word: 'być', gloss: 'to be', rows: [row] }] },
  })
  render(<FormsTrainer lang="pl" />)
  expect(await screen.findByText('The ending shows who.')).toBeInTheDocument()
  expect(screen.getByText('jestem')).toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'forms.lessonReady' }))
  expect(screen.getByRole('textbox')).toHaveFocus()
  expect(screen.queryByText('jestem')).not.toBeInTheDocument()
})

it('goes straight to the gaps once a paradigm is learned', async () => {
  api.newFormSet.mockResolvedValue({
    paradigm: 'present',
    name: 'Present tense',
    items: [{ ...row, word: 'być', gloss: 'to be', answers: ['jestem'] }],
    lesson: null,
  })
  render(<FormsTrainer lang="pl" />)
  expect(await screen.findByRole('textbox')).toHaveFocus()
})
