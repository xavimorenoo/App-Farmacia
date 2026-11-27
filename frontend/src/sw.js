import { clientsClaim } from 'workbox-core'
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching'
import { NavigationRoute, registerRoute } from 'workbox-routing'
import { REMINDER_BODY, REMINDER_TAG, REMINDER_TITLE, REMINDER_URL } from './shared/pwa/notificationContent'

clientsClaim()
cleanupOutdatedCaches()
precacheAndRoute(self.__WB_MANIFEST)

self.addEventListener('message', (event) => {
  if (event.data?.type === 'SKIP_WAITING') self.skipWaiting()
})

registerRoute(
  new NavigationRoute(createHandlerBoundToURL('/index.html'), {
    denylist: [/^\/api(?:\/|$)/],
  }),
)

self.addEventListener('push', (event) => {
  // Never render payload text or URLs: push providers must not reveal medical data.
  event.waitUntil(
    self.registration.showNotification(REMINDER_TITLE, {
      body: REMINDER_BODY,
      icon: '/pwa-192x192.png',
      badge: '/pwa-192x192.png',
      tag: REMINDER_TAG,
      renotify: true,
      data: { url: REMINDER_URL },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const targetUrl = new URL(REMINDER_URL, self.location.origin).href
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async (windows) => {
      const existing = windows.find((client) => new URL(client.url).origin === self.location.origin)
      if (existing) {
        const navigated = await existing.navigate(targetUrl)
        return (navigated || existing).focus()
      }
      return self.clients.openWindow(targetUrl)
    }),
  )
})
