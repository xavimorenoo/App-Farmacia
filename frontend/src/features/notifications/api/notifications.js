import { apiJson } from '../../../shared/api/client'

export const getNotificationPreferences = () => apiJson('/api/notifications/preferences')
export const updateNotificationPreferences = (payload) => apiJson('/api/notifications/preferences', { method: 'PATCH', body: JSON.stringify(payload) })
const deviceHeaders = (id) => ({ 'X-Notification-Device': id })
export const listDueNotifications = (deviceId) => apiJson('/api/notifications/due', { headers: deviceHeaders(deviceId) })
export const claimNotification = (doseId, deviceId) => apiJson(`/api/notifications/${doseId}/claim`, { method: 'POST', headers: deviceHeaders(deviceId) })
export const markNotificationSent = (doseId, deviceId, claimToken) => apiJson(`/api/notifications/${doseId}/sent`, { method: 'PATCH', headers: deviceHeaders(deviceId), body: JSON.stringify({ claim_token: claimToken }) })

export const getVapidPublicKey = () => apiJson('/api/push/vapid-public-key')
export const savePushSubscription = (subscription) => apiJson('/api/push/subscriptions', {
  method: 'POST',
  body: JSON.stringify(subscription.toJSON()),
})
export const deletePushSubscription = (endpoint) => apiJson('/api/push/subscriptions', {
  method: 'DELETE',
  body: JSON.stringify({ endpoint }),
})
export const pushSubscriptionStatus = (endpoint) => apiJson('/api/push/subscriptions/status', { method: 'POST', body: JSON.stringify({ endpoint }) })
