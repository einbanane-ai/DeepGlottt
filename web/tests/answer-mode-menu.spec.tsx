import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import AnswerModeMenu, { AgentLinkMenu } from '@/components/chat/home/AnswerModeMenu'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('@/lib/personas-api', () => ({ listPersonas: async () => [] }))
vi.mock('next/link', () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}))

const agents = [
  { name: 'Claude Code', kind: 'claude_code' },
  { name: 'Codex', kind: 'codex' },
]

it('hands the turn to an agent, and takes it back', () => {
  const onChange = vi.fn()
  const view = render(
    <AnswerModeMenu placement="down" answerers={{ value: null, onChange, agents }} />,
  )
  fireEvent.click(screen.getByRole('button', { name: /Preferences/ }))
  fireEvent.click(screen.getByRole('option', { name: /Codex/ }))
  expect(onChange).toHaveBeenLastCalledWith('subagent:Codex')

  view.rerender(
    <AnswerModeMenu placement="down" answerers={{ value: 'subagent:Codex', onChange, agents }} />,
  )
  // The trigger names whoever answers now.
  expect(screen.getByRole('button', { name: /Preferences.*Codex/ })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Preferences/ }))
  fireEvent.click(screen.getByRole('option', { name: /composer\.tray\.deepglottt/ }))
  expect(onChange).toHaveBeenLastCalledWith(null)
})

it('asks an agent on DeepGlottt\'s behalf from its own menu, and offers no partners', () => {
  const onSelect = vi.fn()
  render(<AgentLinkMenu placement="up" agents={{ options: agents, selected: null, onSelect }} />)
  fireEvent.click(screen.getByRole('button', { name: /Agents/ }))
  expect(screen.queryByText(/partner/i)).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('option', { name: /Claude Code/ }))
  expect(onSelect).toHaveBeenCalledWith('Claude Code')
})
