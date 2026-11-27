const configuredBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

let accessToken = null
let refreshPromise = null
let lastRefreshUnavailable = false
let authRevision = 0

export class ApiError extends Error {
  constructor(message, status) { super(message); this.name = 'ApiError'; this.status = status }
}

export function setAccessToken(token) {
  authRevision += 1
  accessToken = token || null
}

export function getAccessToken() {
  return accessToken
}

export function wasLastRefreshUnavailable() {
  return lastRefreshUnavailable
}

export async function apiFetch(path, options = {}, allowRefresh = true) {
  const revision = authRevision
  const headers = new Headers(options.headers || {})
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${configuredBaseUrl}${path}`, {
    ...options,
    headers,
    credentials: 'include',
    cache: 'no-store',
  })
  if (revision !== authRevision && path !== '/api/auth/logout') throw new ApiError('La sesión ha cambiado. Vuelve a abrir esta pantalla.', 401)
  if (response.status === 401 && allowRefresh && !path.startsWith('/api/auth/')) {
    const renewed = await refreshSession()
    if (renewed) return apiFetch(path, options, false)
  }
  return response
}

export async function apiJson(path, options = {}) {
  const revision = authRevision
  const response = await apiFetch(path, options)
  if (!response.ok) throw new ApiError(await responseMessage(response), response.status)
  if (response.status === 204) return null
  const payload = await response.json()
  if (revision !== authRevision && path !== '/api/auth/logout') throw new ApiError('La sesión ha cambiado.', 401)
  return payload
}

export async function refreshSession() {
  if (!refreshPromise) {
    const revision = authRevision
    const renew = () => {
      if (revision !== authRevision) return null
      return fetch(`${configuredBaseUrl}/api/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      cache: 'no-store',
    })
      .then(async (response) => {
        if (revision !== authRevision) return null
        lastRefreshUnavailable = response.status >= 500 || response.status === 429
        if (!response.ok) {
          accessToken = null
          if (response.status === 401) window.dispatchEvent(new Event('app-medica-session-expired'))
          return null
        }
        const payload = await response.json()
        if (revision !== authRevision) return null
        accessToken = payload.access_token
        return payload
      })
      .catch(() => {
        if (revision === authRevision) { lastRefreshUnavailable = true; accessToken = null }
        return null
      })
    }
    refreshPromise = Promise.resolve(navigator.locks?.request
      ? navigator.locks.request('app-medica-auth-cookie', renew)
      : renew())
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

export async function responseMessage(response, fallback = 'No se pudo completar la operacion.') {
  try {
    const payload = await response.json()
    return formatApiMessage(payload.detail ?? payload.message, fallback)
  } catch {
    return fallback
  }
}

function formatApiMessage(detail, fallback) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map(formatValidationItem).filter(Boolean)
    return messages.length ? messages.join(' ') : fallback
  }
  if (detail && typeof detail === 'object') {
    return formatApiMessage(detail.message ?? detail.msg, fallback)
  }
  return fallback
}

function formatValidationItem(item) {
  if (!item || typeof item !== 'object') return ''
  const field = Array.isArray(item.loc) ? item.loc.at(-1) : ''
  const labels = {
    display_name: 'Nombre visible',
    email: 'Correo electrónico',
    password: 'Contraseña',
    timezone: 'Zona horaria',
    recovery_code: 'Código de recuperación',
    code: 'Código recibido',
    new_password: 'Nueva contraseña',
  }
  const message = String(item.msg || '').replace(/^Value error,\s*/i, '')
  if (!message) return ''
  return labels[field] ? `${labels[field]}: ${message}` : message
}
