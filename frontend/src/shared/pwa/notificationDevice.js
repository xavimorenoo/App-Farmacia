export const NOTIFICATION_DEVICE_PREFIX = 'app-medica-notification-device:'

export function notificationDevice(userId) {
  try {
    const value = JSON.parse(localStorage.getItem(`${NOTIFICATION_DEVICE_PREFIX}${userId}`))
    return value && typeof value.id === 'string' && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value.id)
      ? { id: value.id, enabled: value.enabled === true } : { id: null, enabled: false }
  } catch { return { id: null, enabled: false } }
}

export function setNotificationDevice(userId, enabled) {
  const current = notificationDevice(userId)
  const next = { id: current.id || crypto.randomUUID(), enabled }
  localStorage.setItem(`${NOTIFICATION_DEVICE_PREFIX}${userId}`, JSON.stringify(next))
  window.dispatchEvent(new Event('app-medica-notification-preferences'))
  return next
}
