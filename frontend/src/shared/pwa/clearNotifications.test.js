import { afterEach, expect, test, vi } from 'vitest'

import { clearDeviceNotifications } from './clearNotifications'
import { setAccessToken } from '../api/client'

afterEach(() => { vi.unstubAllGlobals(); setAccessToken(null) })

test('logout closes displayed generic notices and unsubscribes the browser', async () => {
  const close = vi.fn(), unsubscribe = vi.fn().mockResolvedValue(true)
  vi.stubGlobal('navigator', { serviceWorker: { getRegistration: vi.fn().mockResolvedValue({
    getNotifications: async () => [{ close }], pushManager: { getSubscription: async () => ({ unsubscribe }) },
  }) } })
  await clearDeviceNotifications()
  expect(close).toHaveBeenCalledOnce()
  expect(unsubscribe).toHaveBeenCalledOnce()
})

test('late logout cleanup cannot unsubscribe the next account', async () => {
  let finish
  const unsubscribe = vi.fn()
  vi.stubGlobal('navigator', { serviceWorker: { getRegistration: () => new Promise((resolve) => { finish = resolve }) } })
  setAccessToken('alice')
  const clearing = clearDeviceNotifications()
  setAccessToken('bob')
  finish({ pushManager: { getSubscription: async () => ({ unsubscribe }) } })
  await clearing
  expect(unsubscribe).not.toHaveBeenCalled()
})
