import { REMINDER_BODY, REMINDER_TAG, REMINDER_TITLE, REMINDER_URL } from './notificationContent'

export async function activeRegistration() {
  if (!window.isSecureContext || !('serviceWorker' in navigator)) return null
  return navigator.serviceWorker.getRegistration()
}

export async function showLocalNotification(test = false) {
  if (!('Notification' in window) || Notification.permission !== 'granted') throw new Error('Las notificaciones no estan permitidas en este dispositivo.')
  const options = { body: test ? 'Prueba local. No contiene informacion medica.' : REMINDER_BODY, icon: '/pwa-192x192.png', tag: REMINDER_TAG, data: { url: REMINDER_URL } }
  const registration = await activeRegistration()
  if (registration?.active) return registration.showNotification(REMINDER_TITLE, options)
  return new Notification(REMINDER_TITLE, options)
}
