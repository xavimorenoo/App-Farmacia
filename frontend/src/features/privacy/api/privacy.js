import { apiFetch, apiJson } from '../../../shared/api/client'

export const getPrivacyPreferences = () => apiJson('/api/privacy/preferences')

export async function getDeletionRequest() {
  const response = await apiFetch('/api/privacy/deletion-request')
  if (response.status === 204) return null
  if (!response.ok) throw new Error('No se pudo consultar la solicitud de borrado.')
  return response.json()
}

export const createDeletionRequest = () => apiJson('/api/privacy/deletion-request', { method: 'POST' })

export const deleteAccount = (password, confirmation) => apiJson('/api/privacy/account', {
  method: 'DELETE', body: JSON.stringify({ password, confirmation }),
})
