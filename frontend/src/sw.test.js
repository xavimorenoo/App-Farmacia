import { beforeEach, expect, test, vi } from 'vitest'
import { NavigationRoute, registerRoute } from 'workbox-routing'

vi.mock('workbox-core', () => ({ clientsClaim: vi.fn() }))
vi.mock('workbox-precaching', () => ({ cleanupOutdatedCaches: vi.fn(), createHandlerBoundToURL: vi.fn(), precacheAndRoute: vi.fn() }))
vi.mock('workbox-routing', () => ({ NavigationRoute: vi.fn(function (handler, options) { this.options = options }), registerRoute: vi.fn() }))
let listeners
let worker
beforeEach(async () => {
  vi.resetModules()
  vi.clearAllMocks()
  listeners = {}
  worker = { __WB_MANIFEST: [], addEventListener: (name, callback) => { listeners[name] = callback }, location: { origin: 'https://app.example.test' }, registration: { showNotification: vi.fn().mockResolvedValue(undefined) }, clients: { matchAll: vi.fn().mockResolvedValue([]), openWindow: vi.fn() } }
  vi.stubGlobal('self', worker)
  await import('./sw')
})

test('ignores push payload medical data and external click URLs', async () => {
  let pending
  listeners.push({ data: { json: () => ({ title: 'sensitive', body: 'medical', url: 'https://evil.example' }) }, waitUntil: (promise) => { pending = promise } })
  await pending
  expect(worker.registration.showNotification).toHaveBeenCalledWith('App Médica', expect.objectContaining({ data: { url: '/hoy' } }))
  expect(JSON.stringify(worker.registration.showNotification.mock.calls)).not.toContain('sensitive')
  listeners.notificationclick({ notification: { close: vi.fn(), data: { url: 'https://evil.example' } }, waitUntil: (promise) => { pending = promise } })
  await pending
  expect(worker.clients.openWindow).toHaveBeenCalledWith('https://app.example.test/hoy')
})

test('does not serve the application shell for API navigations', () => {
  const route = registerRoute.mock.calls[0][0]
  expect(route).toBeInstanceOf(NavigationRoute)
  expect(route.options.denylist[0].test('/api')).toBe(true)
  expect(route.options.denylist[0].test('/api/doses')).toBe(true)
  expect(route.options.denylist[0].test('/calendario')).toBe(false)
})
