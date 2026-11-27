import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiFetch, getAccessToken, refreshSession, responseMessage, setAccessToken, wasLastRefreshUnavailable } from './client'

afterEach(() => { vi.unstubAllGlobals(); setAccessToken(null) })

it('ignores a refresh response arriving after local logout', async () => {
  let resolve
  vi.stubGlobal('fetch', vi.fn(() => new Promise((done) => { resolve = done })))
  setAccessToken('previous-session')
  const pending = refreshSession()
  setAccessToken(null)
  resolve(new Response(JSON.stringify({ access_token: 'stale-session', user: { id: 'old' } })))
  await expect(pending).resolves.toBeNull()
  expect(getAccessToken()).toBeNull()
})

it('does not expose a medical response arriving after changing account', async () => {
  let resolve
  vi.stubGlobal('fetch', vi.fn(() => new Promise((done) => { resolve = done })))
  setAccessToken('alice')
  const response = apiFetch('/api/treatments')
  setAccessToken('bob')
  resolve(new Response(JSON.stringify([{ medicine_name: 'private-alice' }])))
  await expect(response).rejects.toMatchObject({ status: 401 })
})

it('does not treat temporary service failure as revocation', async () => {
  const expired = vi.fn()
  window.addEventListener('app-medica-session-expired', expired)
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
  expect(await refreshSession()).toBeNull()
  expect(wasLastRefreshUnavailable()).toBe(true)
  expect(expired).not.toHaveBeenCalled()
  window.removeEventListener('app-medica-session-expired', expired)
})

describe('responseMessage', () => {
  it('convierte los errores estructurados de FastAPI en un mensaje legible', async () => {
    const response = new Response(JSON.stringify({
      detail: [{
        loc: ['body', 'email'],
        msg: 'Value error, Usa un identificador válido.',
      }],
    }), {
      status: 422,
      headers: { 'Content-Type': 'application/json' },
    })

    await expect(responseMessage(response)).resolves.toBe(
      'Correo electrónico: Usa un identificador válido.',
    )
  })
})
