import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import type { TutorStatus } from '@/features/languages/api'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('next/link', () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}))

const api = vi.hoisted(() => ({
  getAiStatus: vi.fn(),
  setAiTutor: vi.fn(),
  testAiTutor: vi.fn(),
}))
vi.mock('@/features/languages/api', () => api)

import { AiTutorPanel } from '@/features/languages/components/AiTutor'

const cloud: TutorStatus = {
  mode: 'auto',
  hard_tasks: null,
  hard_tasks_on_model: true,
  claude_available: false,
  model: { configured: true, name: 'gpt-x', provider: 'openai', local: false, error: null },
}

beforeEach(() => {
  vi.clearAllMocks()
  api.setAiTutor.mockImplementation(async (body: Partial<TutorStatus>) => ({ ...cloud, ...body }))
})

it('offers your model or none without a Mac, and saves the choice at once', async () => {
  api.getAiStatus.mockResolvedValue({ active: 'unconfigured', mac: null, pi: null, tutor: cloud })
  render(<AiTutorPanel />)
  expect(await screen.findByText('gpt-x')).toBeInTheDocument()
  expect(screen.queryByRole('radio', { name: /^tutor\.autotutor/ })).not.toBeInTheDocument()
  expect(screen.getByRole('radio', { name: /^tutor\.modeltutor/ })).toBeChecked() // auto shows as "your model"
  fireEvent.click(screen.getByRole('radio', { name: /^tutor\.offtutor/ }))
  expect(screen.getByRole('radio', { name: /^tutor\.offtutor/ })).toBeChecked()
  expect(api.setAiTutor).toHaveBeenCalledWith({ mode: 'off' })
  await waitFor(() => expect(screen.queryByText('gpt-x')).not.toBeInTheDocument())
})

it('offers Claude first when a Mac is set up, and tests the model', async () => {
  api.getAiStatus.mockResolvedValue({ active: 'pi', mac: null, pi: null, tutor: { ...cloud, claude_available: true } })
  api.testAiTutor.mockResolvedValue({ ok: true, seconds: 1.2, error: null })
  render(<AiTutorPanel />)
  expect(await screen.findByRole('radio', { name: /^tutor\.autotutor/ })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'tutor.test' }))
  expect(await screen.findByRole('status')).toHaveTextContent('tutor.testOk')
})

it('points to the model settings when none is set up', async () => {
  api.getAiStatus.mockResolvedValue({
    active: 'unconfigured', mac: null, pi: null,
    tutor: { ...cloud, hard_tasks_on_model: false, model: { configured: false, name: null, provider: null, local: false, error: 'x' } },
  })
  render(<AiTutorPanel />)
  expect(await screen.findByText('tutor.noModel')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'tutor.choose' })).toHaveAttribute('href', '/settings/llm')
  expect(screen.queryByRole('button', { name: 'tutor.test' })).not.toBeInTheDocument()
})
