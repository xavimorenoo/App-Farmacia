import { getAccessToken } from '../api/client'

export async function clearDeviceNotifications() {
  const previousToken = getAccessToken()
  const changedAccount = () => getAccessToken() && getAccessToken() !== previousToken
  if (!('serviceWorker' in navigator)) return
  try {
    const registration = await navigator.serviceWorker.getRegistration()
    if (!registration || changedAccount()) return
    const notifications = await registration.getNotifications?.() || []
    if (changedAccount()) return
    notifications.forEach((notification) => notification.close())
    const subscription = await registration.pushManager?.getSubscription()
    if (!changedAccount()) await subscription?.unsubscribe()
  } catch {
    // Server-side logout revokes the enrollment even if native cleanup fails.
  }
}
