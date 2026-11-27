import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { useNotificationPermission } from './notificationPermission'

afterEach(() => vi.unstubAllGlobals())

test('shares the browser permission listener and cleans it up after the last subscriber', async () => {
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('Notification', { permission: 'default', requestPermission: vi.fn() })
  const status = new EventTarget()
  const remove = vi.spyOn(status, 'removeEventListener')
  const query = vi.fn().mockResolvedValue(status)
  vi.stubGlobal('navigator', { permissions: { query } })
  const first = renderHook(() => useNotificationPermission())
  const second = renderHook(() => useNotificationPermission())
  await act(async () => {})
  expect(query).toHaveBeenCalledTimes(1)
  expect(first.result.current).toBe('default')
  act(() => { Notification.permission = 'granted'; status.dispatchEvent(new Event('change')) })
  expect(first.result.current).toBe('granted')
  expect(second.result.current).toBe('granted')
  first.unmount()
  expect(remove).not.toHaveBeenCalled()
  second.unmount()
  expect(remove).toHaveBeenCalledWith('change', expect.any(Function))
  expect(Notification.requestPermission).not.toHaveBeenCalled()
})

test('falls back to visibility events when a browser does not support the query', async () => {
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('Notification', { permission: 'default' })
  vi.stubGlobal('navigator', { permissions: { query: vi.fn().mockRejectedValue(new TypeError('unsupported')) } })
  const view = renderHook(() => useNotificationPermission())
  await act(async () => {})
  act(() => { Notification.permission = 'denied'; document.dispatchEvent(new Event('visibilitychange')) })
  expect(view.result.current).toBe('denied')
})

test('does not attach a late Permissions API result after unmount', async () => {
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('Notification', { permission: 'default' })
  let resolve
  vi.stubGlobal('navigator', { permissions: { query: () => new Promise((done) => { resolve = done }) } })
  const view = renderHook(() => useNotificationPermission())
  await act(async () => {})
  view.unmount()
  const status = new EventTarget()
  const add = vi.spyOn(status, 'addEventListener')
  await act(async () => resolve(status))
  expect(add).not.toHaveBeenCalled()
})
