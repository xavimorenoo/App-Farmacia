import { expect, test, vi } from 'vitest'
import { showLocalNotification } from './notifications'

test('uses the active worker for a generic notification, without constructing a mobile Notification', async () => {
  const constructor = vi.fn()
  constructor.permission = 'granted'
  vi.stubGlobal('Notification', constructor)
  vi.stubGlobal('isSecureContext', true)
  const registration = { active: {}, showNotification: vi.fn().mockResolvedValue(undefined) }
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { getRegistration: vi.fn().mockResolvedValue(registration) } })
  await showLocalNotification()
  expect(registration.showNotification).toHaveBeenCalledWith('App Médica', expect.objectContaining({ tag: 'app-medica-dose-reminder', data: { url: '/hoy' } }))
  expect(constructor).not.toHaveBeenCalled()
})
