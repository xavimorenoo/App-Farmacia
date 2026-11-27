import { apiJson, refreshSession, setAccessToken } from '../../../shared/api/client'
import { clearDeviceNotifications } from '../../../shared/pwa/clearNotifications'

const PENDING_LOGOUT_KEY = 'app-medica-pending-logout'

export async function registerAccount(payload) {
  const data = await apiJson('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) })
  window.localStorage.removeItem(PENDING_LOGOUT_KEY)
  setAccessToken(data.access_token)
  return data
}

export async function loginAccount(payload) {
  const data = await apiJson('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) })
  window.localStorage.removeItem(PENDING_LOGOUT_KEY)
  setAccessToken(data.access_token)
  return data
}

export async function restoreSession() {
  if (window.localStorage.getItem(PENDING_LOGOUT_KEY)) {
    const session = await refreshSession()
    if (session) {
      try {
        await apiJson('/api/auth/logout', { method: 'POST' })
        window.localStorage.removeItem(PENDING_LOGOUT_KEY)
      } catch {
        // La revocacion se reintentara al volver a abrir la aplicacion con conexion.
      }
    }
    setAccessToken(null)
    return null
  }
  return refreshSession()
}

export async function logoutAccount() {
  const cleanup = clearDeviceNotifications()
  try {
    await apiJson('/api/auth/logout', { method: 'POST' })
    window.localStorage.removeItem(PENDING_LOGOUT_KEY)
  } catch {
    window.localStorage.setItem(PENDING_LOGOUT_KEY, '1')
  } finally {
    setAccessToken(null)
    await Promise.race([cleanup, new Promise((resolve) => setTimeout(resolve, 4000))])
  }
}

export function recoverWithBackupCode(payload) {
  return apiJson('/api/auth/recover', { method: 'POST', body: JSON.stringify(payload) })
}

export function requestPasswordReset(payload) {
  return apiJson('/api/auth/password-reset/request', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function confirmPasswordReset(payload) {
  return apiJson('/api/auth/password-reset/confirm', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function regenerateRecoveryCodes(password) {
  return apiJson('/api/auth/recovery-codes', { method: 'POST', body: JSON.stringify({ password }) })
}
