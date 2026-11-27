import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const PASSWORD = 'Synthetic-account-12345'

async function credentialRequest(context, method, path, options, testInfo) {
  let response = await context.request[method](path, options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request[method](path, options)
  }
  return response
}

async function register(context, testInfo) {
  const data = { email: `security-${Date.now()}-${Math.random().toString(16).slice(2)}@example.com`,
    display_name: 'Cuenta de prueba', password: PASSWORD, timezone: 'Europe/Madrid' }
  let response = await context.request.post('/api/auth/register', { data })
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request.post('/api/auth/register', { data })
  }
  expect(response.status()).toBe(201)
  return { ...data, ...await response.json() }
}

async function deleteOwnAccount(context, auth, testInfo) {
  return credentialRequest(context, 'delete', '/api/privacy/account', {
    headers: { Authorization: `Bearer ${auth.access_token}` },
    data: { password: PASSWORD, confirmation: 'ELIMINAR' },
  }, testInfo)
}

async function deleteThroughInterface(page, testInfo, expectedStatus) {
  let latestStatus
  const observe = (response) => {
    if (new URL(response.url()).pathname === '/api/privacy/account' && response.request().method() === 'DELETE') {
      latestStatus = response.status()
    }
  }
  page.on('response', observe)
  try {
    const submit = async () => {
      latestStatus = undefined
      await page.getByRole('button', { name: 'Eliminar definitivamente' }).click()
      await expect.poll(() => latestStatus).toBeDefined()
      if (latestStatus === 204) await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
      else await expect(page.locator('.privacy-settings').getByRole('alert')).toBeVisible()
      return latestStatus
    }
    let result = await submit()
    if (result === 429) {
      testInfo.setTimeout(testInfo.timeout + 70000)
      await new Promise((resolve) => setTimeout(resolve, 61000))
      result = await submit()
    }
    expect(result).toBe(expectedStatus)
  } finally { page.off('response', observe) }
}

test('account deletion is reviewed, password-protected and clears medical offline data', async ({ page, context }, testInfo) => {
  test.setTimeout(90000)
  const auth = await register(context, testInfo)
  const errors = []
  let deleted = false
  page.on('pageerror', (error) => errors.push(error.message))
  try {
    await page.goto('/hoy')
    await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
    await page.goto('/preferencias')
    await expect(page.getByRole('heading', { name: 'Preferencias', exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Eliminar mi cuenta', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Eliminar definitivamente' })).toBeDisabled()
    await page.getByLabel('Contraseña actual para eliminar la cuenta').fill('incorrecta')
    await page.getByLabel('Escribe ELIMINAR para confirmar').fill('ELIMINAR')
    await deleteThroughInterface(page, testInfo, 401)
    await expect(page.getByRole('alert')).toContainText('Contrasena incorrecta')
    await expect(page).toHaveURL(/\/preferencias$/)
    await page.getByLabel('Contraseña actual para eliminar la cuenta').fill(PASSWORD)
    const folder = join(tmpdir(), 'app-medica-cp10')
    mkdirSync(folder, { recursive: true })
    await page.getByLabel('Escribe ELIMINAR para confirmar').scrollIntoViewIfNeeded()
    await page.screenshot({ path: join(folder, `account-deletion-${testInfo.project.name}.png`) })
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
    await deleteThroughInterface(page, testInfo, 204)
    await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
    deleted = true
    expect(await page.evaluate(() => localStorage.getItem('app-medica-last-user'))).toBeNull()
    const offlineStores = await page.evaluate(async () => {
      const db = await new Promise((resolve, reject) => {
        const opening = indexedDB.open('app-medica-offline')
        opening.onsuccess = () => resolve(opening.result)
        opening.onerror = () => reject(opening.error)
      })
      const values = await Promise.all(['keys', 'cache', 'mutations'].map((name) => new Promise((resolve, reject) => {
        const count = db.transaction(name).objectStore(name).count()
        count.onsuccess = () => resolve(count.result)
        count.onerror = () => reject(count.error)
      })))
      db.close()
      return values
    })
    expect(offlineStores).toEqual([0, 0, 0])
    expect((await context.request.get('/api/auth/me', { headers: { Authorization: `Bearer ${auth.access_token}` } })).status()).toBe(401)
    expect((await credentialRequest(context, 'post', '/api/auth/login', { data: { email: auth.email, password: PASSWORD } }, testInfo)).status()).toBe(401)
    expect(errors).toEqual([])
  } finally {
    if (!deleted) await deleteOwnAccount(context, auth, testInfo)
  }
})

test('logout revokes the current device and synchronizes another open tab', async ({ page, context }, testInfo) => {
  test.setTimeout(90000)
  const auth = await register(context, testInfo)
  const other = await context.newPage()
  try {
    await page.goto('/hoy')
    await other.goto('/tratamientos')
    await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
    await expect(other.getByRole('heading', { name: 'Tratamientos', exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Menú de cuenta' }).click()
    await page.getByRole('button', { name: 'Cerrar sesión' }).click()
    await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
    await expect(other.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
    expect((await context.request.get('/api/auth/me', { headers: { Authorization: `Bearer ${auth.access_token}` } })).status()).toBe(401)
    await other.reload()
    await expect(other.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  } finally {
    // New login is intentional; the old device token must no longer authorize erasure.
    const response = await credentialRequest(context, 'post', '/api/auth/login', { data: { email: auth.email, password: PASSWORD } }, testInfo)
    if (response.ok()) expect((await deleteOwnAccount(context, await response.json(), testInfo)).status()).toBe(204)
    await other.close()
  }
})
