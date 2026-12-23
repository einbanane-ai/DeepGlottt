import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const fetchStatus = vi.hoisted(() => vi.fn())
vi.mock('@/lib/app-update', () => ({ fetchAppUpdateStatus: fetchStatus }))
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string, values?: { version?: string }) => (values?.version ? `${key} ${values.version}` : key) }),
}))

import UpdateNotice from '@/features/languages/components/UpdateNotice'

const status = (over: object = {}, mode = 'desktop') => ({
  is_admin: true,
  check_enabled: true,
  update_available: true,
  release: { version: '3.5.0', url: 'https://github.com/einbanane-ai/DeepGlottt/releases/tag/v3.5' },
  installation: { mode },
  ...over,
})

beforeEach(() => window.localStorage.clear())
afterEach(() => {
  cleanup()
  fetchStatus.mockReset()
})

test('the desktop app links straight to the download', async () => {
  fetchStatus.mockResolvedValue(status())
  render(<UpdateNotice />)
  expect(await screen.findByText('update.out 3.5')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Download' }).getAttribute('href')).toContain('/releases/tag/v3.5')
  expect(screen.queryByRole('link', { name: 'update.how' })).toBeNull()
})

test('a server gets the steps instead', async () => {
  fetchStatus.mockResolvedValue(status({}, 'docker'))
  render(<UpdateNotice />)
  expect((await screen.findByRole('link', { name: 'update.how' })).getAttribute('href')).toBe('/settings/about')
  expect(screen.getByRole('link', { name: 'Release notes' })).toBeTruthy()
})

test('dismissing hides that version, and the next one shows again', async () => {
  fetchStatus.mockResolvedValue(status())
  render(<UpdateNotice />)
  fireEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))
  expect(screen.queryByRole('status')).toBeNull()
  cleanup()

  render(<UpdateNotice />)
  await waitFor(() => expect(fetchStatus).toHaveBeenCalledTimes(2))
  expect(screen.queryByRole('status')).toBeNull()
  cleanup()

  fetchStatus.mockResolvedValue(status({ release: { version: '3.6.0', url: 'https://github.com/x' } }))
  render(<UpdateNotice />)
  expect(await screen.findByText('update.out 3.6')).toBeTruthy()
})

test.each([{ is_admin: false }, { update_available: false }, { check_enabled: false }, { release: null }])(
  'stays quiet for %o',
  async over => {
    fetchStatus.mockResolvedValue(status(over))
    render(<UpdateNotice />)
    await waitFor(() => expect(fetchStatus).toHaveBeenCalled())
    await Promise.resolve()
    expect(screen.queryByRole('status')).toBeNull()
  },
)
