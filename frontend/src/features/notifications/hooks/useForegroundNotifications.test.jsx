import { act, fireEvent, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { useForegroundNotifications } from './useForegroundNotifications'
import { activeRegistration, showLocalNotification } from '../../../shared/pwa/notifications'
import { setNotificationDevice } from '../../../shared/pwa/notificationDevice'
import { claimNotification, getNotificationPreferences, getVapidPublicKey, listDueNotifications, markNotificationSent, pushSubscriptionStatus } from '../api/notifications'

vi.mock('../api/notifications', () => ({ claimNotification: vi.fn(), getNotificationPreferences: vi.fn(), getVapidPublicKey: vi.fn(),
  listDueNotifications: vi.fn(), markNotificationSent: vi.fn(), pushSubscriptionStatus: vi.fn() }))
vi.mock('../../../shared/pwa/notifications', () => ({ activeRegistration: vi.fn(), showLocalNotification: vi.fn() }))

beforeEach(() => {
  vi.clearAllMocks(); localStorage.clear()
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('Notification', { permission: 'granted' })
  getNotificationPreferences.mockResolvedValue({ enabled: true, polling_interval_seconds: 60 })
  activeRegistration.mockResolvedValue(null)
  getVapidPublicKey.mockResolvedValue({ available: true })
  pushSubscriptionStatus.mockResolvedValue({ registered: true })
  listDueNotifications.mockResolvedValue([{ id: 'dose-a' }])
  claimNotification.mockResolvedValue({ claim_token: 'lease' })
  showLocalNotification.mockResolvedValue(undefined)
  markNotificationSent.mockResolvedValue({})
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

test('requires an explicit per-account device opt-in', async () => {
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await act(async () => {})
  expect(listDueNotifications).not.toHaveBeenCalled()
})

test('claims before displaying and acknowledges with the same device and token', async () => {
  const device = setNotificationDevice('alice', true)
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await waitFor(() => expect(markNotificationSent).toHaveBeenCalledWith('dose-a', device.id, 'lease'))
  expect(claimNotification).toHaveBeenCalledWith('dose-a', device.id)
  expect(showLocalNotification).toHaveBeenCalledTimes(1)
  expect(claimNotification.mock.invocationCallOrder[0]).toBeLessThan(showLocalNotification.mock.invocationCallOrder[0])
})

test('uses Web Push as the single channel when the browser subscription belongs to this account', async () => {
  setNotificationDevice('alice', true)
  activeRegistration.mockResolvedValue({ pushManager: { getSubscription: async () => ({ endpoint: 'synthetic' }) } })
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await waitFor(() => expect(pushSubscriptionStatus).toHaveBeenCalledWith('synthetic'))
  expect(listDueNotifications).not.toHaveBeenCalled()
  expect(showLocalNotification).not.toHaveBeenCalled()
})

test('a claim made by another tab does not display or acknowledge a duplicate', async () => {
  setNotificationDevice('alice', true)
  claimNotification.mockRejectedValueOnce({ status: 409 })
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await waitFor(() => expect(claimNotification).toHaveBeenCalled())
  expect(showLocalNotification).not.toHaveBeenCalled()
  expect(markNotificationSent).not.toHaveBeenCalled()
})

test('does not display stale results after logout or account change', async () => {
  setNotificationDevice('alice', true)
  let release
  claimNotification.mockReturnValueOnce(new Promise((resolve) => { release = resolve }))
  const view = renderHook(({ userId }) => useForegroundNotifications({ userId, online: true }), { initialProps: { userId: 'alice' } })
  await waitFor(() => expect(claimNotification).toHaveBeenCalled())
  view.rerender({ userId: 'bob' })
  await act(async () => release({ claim_token: 'old-session' }))
  expect(showLocalNotification).not.toHaveBeenCalled()
  expect(markNotificationSent).not.toHaveBeenCalled()
})

test('a temporary startup failure is retried without reloading', async () => {
  vi.useFakeTimers()
  setNotificationDevice('alice', true)
  getNotificationPreferences.mockRejectedValueOnce(new Error('temporary'))
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await act(async () => {})
  await act(async () => { await vi.advanceTimersByTimeAsync(60000) })
  expect(markNotificationSent).toHaveBeenCalledTimes(1)
})

test('an opted-in browser starts polling after an external permission grant without reloading', async () => {
  setNotificationDevice('alice', true)
  Notification.permission = 'denied'
  renderHook(() => useForegroundNotifications({ userId: 'alice', online: true }))
  await act(async () => {})
  expect(listDueNotifications).not.toHaveBeenCalled()
  Notification.permission = 'granted'
  fireEvent(window, new Event('focus'))
  await waitFor(() => expect(markNotificationSent).toHaveBeenCalledTimes(1))
})
