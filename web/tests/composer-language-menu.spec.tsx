import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
const lessons = Array.from({ length: 6 }, (_, i) => ({ id: `c-${i}`, title: `Lektion ${i}`, passed: i === 0, current: i === 1 }))
vi.mock('@/features/languages/api', () => ({
  LANGUAGE_ACCENT: { de: '#000', pl: '#111' },
  getChatFocus: async () => ({
    languages: [
      { code: 'de', native_name: 'Deutsch', level: 'A1', lessons },
      { code: 'pl', native_name: 'Polski', level: 'A0', lessons: [] },
    ],
  }),
}))

import LanguageMenu, { formatFocus, parseFocus } from '@/components/chat/home/LanguageMenu'

it('reads and writes the saved choice', () => {
  expect(parseFocus('de:c-1,c-2')).toEqual({ code: 'de', lessons: ['c-1', 'c-2'] })
  expect(parseFocus(null)).toEqual({ code: '', lessons: [] })
  expect(formatFocus('de', ['c-1'])).toBe('de:c-1')
  expect(formatFocus('de', [])).toBe('de')
})

it('picks a language, its lessons and the language of the answers', async () => {
  const onFocus = vi.fn()
  const onReply = vi.fn()
  const reply = {
    value: '', onChange: onReply, defaultLabel: 'English',
    options: [{ value: 'de', label: 'Deutsch' }, { value: 'es', label: 'Español' }],
  }
  const { rerender } = render(<LanguageMenu focus={null} onFocusChange={onFocus} reply={reply} placement="down" />)
  fireEvent.click(await screen.findByRole('button', { name: /Language/ }))
  // No lessons until a language is chosen; only the learner's own languages to answer in.
  expect(screen.queryByText('Lektion 1')).not.toBeInTheDocument()
  expect(screen.queryByText('Español')).not.toBeInTheDocument()
  fireEvent.click(screen.getAllByRole('option', { name: /Deutsch/ })[0])
  expect(onFocus).toHaveBeenLastCalledWith('de')

  rerender(<LanguageMenu focus="de" onFocusChange={onFocus} reply={reply} placement="down" />)
  fireEvent.click(screen.getByRole('option', { name: /Lektion 1/ }))
  expect(onFocus).toHaveBeenLastCalledWith('de:c-1')
  fireEvent.click(screen.getAllByRole('option', { name: /Deutsch/ })[1])
  expect(onReply).toHaveBeenLastCalledWith('de')

  rerender(<LanguageMenu focus="de:c-0,c-1,c-2,c-3,c-4" onFocusChange={onFocus} reply={reply} placement="down" />)
  expect(screen.getByRole('option', { name: /Lektion 5/ })).toBeDisabled()
  expect(screen.getByText('Deutsch +5')).toBeInTheDocument()
  fireEvent.click(screen.getAllByRole('option', { name: /Deutsch/ })[0])
  expect(onFocus).toHaveBeenLastCalledWith(null)
})
