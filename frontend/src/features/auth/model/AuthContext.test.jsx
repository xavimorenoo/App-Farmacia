import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import { queryKeys } from '../../../shared/api/queryKeys'
import { AuthProvider, useAuth } from './AuthContext'
import { loginAccount, logoutAccount, restoreSession } from '../api/auth'
import { cacheOfflineUser, clearOfflineData, readOfflineUser } from '../../../shared/offline/store'

vi.mock('../api/auth', () => ({
  loginAccount: vi.fn(),
  logoutAccount: vi.fn(),
  registerAccount: vi.fn(),
  restoreSession: vi.fn(),
}))
vi.mock('../../../shared/api/client', () => ({ wasLastRefreshUnavailable: vi.fn(() => false), setAccessToken: vi.fn() }))
vi.mock('../../../shared/offline/store', () => ({
  cacheOfflineUser: vi.fn(),
  clearOfflineData: vi.fn(),
  readOfflineUser: vi.fn(),
  LAST_USER_KEY: 'app-medica-last-user',
}))

beforeEach(() => {
  vi.clearAllMocks()
  restoreSession.mockResolvedValue({ user: user('alice') })
  readOfflineUser.mockResolvedValue(user('alice'))
  cacheOfflineUser.mockResolvedValue(undefined)
  clearOfflineData.mockResolvedValue(undefined)
  logoutAccount.mockResolvedValue(undefined)
})

test('clears local and TanStack Query state even when remote logout fails', async () => {
  const queryClient = renderProvider()
  await screen.findByText('alice')
  queryClient.setQueryData(queryKeys.today('alice', '2026-10-03'), { doses: ['private'] })
  logoutAccount.mockRejectedValueOnce(new Error('offline'))

  fireEvent.click(screen.getByRole('button', { name: 'logout' }))

  await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'))
  expect(clearOfflineData).toHaveBeenCalled()
  expect(queryClient.getQueryData(queryKeys.today('alice', '2026-10-03'))).toBeUndefined()
})

test('removes the previous account cache before activating another user', async () => {
  const queryClient = renderProvider()
  await screen.findByText('alice')
  queryClient.setQueryData(queryKeys.treatments('alice'), [{ medicine_name: 'Dato privado' }])
  loginAccount.mockResolvedValueOnce({ user: user('bob') })

  fireEvent.click(screen.getByRole('button', { name: 'switch' }))

  await screen.findByText('bob')
  expect(clearOfflineData).toHaveBeenCalled()
  expect(queryClient.getQueryData(queryKeys.treatments('alice'))).toBeUndefined()
  expect(cacheOfflineUser).toHaveBeenLastCalledWith(user('bob'))
})

test('clears local state before a slow remote logout completes', async () => {
  renderProvider()
  await screen.findByText('alice')
  let finish
  logoutAccount.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  fireEvent.click(screen.getByRole('button', { name: 'logout' }))
  await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'))
  expect(clearOfflineData).toHaveBeenCalled()
  finish()
})

test('a logout in another tab also clears this tab query cache', async () => {
  const queryClient = renderProvider()
  await screen.findByText('alice')
  queryClient.setQueryData(queryKeys.treatments('alice'), ['private'])
  await act(async () => {
    window.dispatchEvent(new StorageEvent('storage', { key: 'app-medica-last-user', oldValue: 'alice', newValue: null }))
  })
  await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'))
  expect(queryClient.getQueryData(queryKeys.treatments('alice'))).toBeUndefined()
})

test('server revocation clears medical cache and offline data instead of retaining an authenticated screen', async () => {
  const queryClient = renderProvider()
  await screen.findByText('alice')
  queryClient.setQueryData(queryKeys.treatments('alice'), ['private'])
  await act(async () => {
    window.dispatchEvent(new Event('app-medica-session-expired'))
  })
  await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'))
  expect(clearOfflineData).toHaveBeenCalled()
  expect(queryClient.getQueryData(queryKeys.treatments('alice'))).toBeUndefined()
})

test('another tab restoring the same account does not cancel startup authentication', async () => {
  let finish
  restoreSession.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  renderProvider()
  window.dispatchEvent(new StorageEvent('storage', { key: 'app-medica-last-user', newValue: 'alice' }))
  finish({ user: user('alice') })
  await screen.findByText('alice')
})

test('a different account observed during startup cannot activate the stale account', async () => {
  let finish
  restoreSession.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  renderProvider()
  window.dispatchEvent(new StorageEvent('storage', { key: 'app-medica-last-user', newValue: 'bob' }))
  finish({ user: user('alice') })
  await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'))
  expect(cacheOfflineUser).not.toHaveBeenCalled()
})

function renderProvider() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={queryClient}><AuthProvider><Probe /></AuthProvider></QueryClientProvider>)
  return queryClient
}

function Probe() {
  const auth = useAuth()
  return <><span data-testid="user">{auth.user?.id || 'none'}</span><button type="button" onClick={() => auth.logout().catch(() => null)}>logout</button><button type="button" onClick={() => auth.login({ email: 'bob@example.com', password: 'not-used' })}>switch</button></>
}

function user(id) {
  return { id, email: `${id}@example.com`, display_name: id, timezone: 'Europe/Madrid', role: 'user' }
}
