import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createECDH, randomBytes, randomUUID } from 'node:crypto'

async function account(context, testInfo) {
  const data = { email: `push-${Date.now()}-${Math.random().toString(16).slice(2)}@example.com`,
    display_name: 'Prueba de avisos', password: 'Synthetic-notifications-12345', timezone: 'Europe/Madrid' }
  let response = await context.request.post('/api/auth/register', { data })
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request.post('/api/auth/register', { data })
  }
  expect(response.ok()).toBe(true)
  const auth = await response.json()
  return { headers: { Authorization: `Bearer ${auth.access_token}` }, user: auth.user }
}

async function testPermissionBrowser(context, permission) {
  await context.addInitScript((initial) => {
    window.__noticePermission = initial
    window.__permissionRequests = 0
    window.__notices = []
    window.Notification = class {
      static get permission() { return window.__noticePermission }
      static async requestPermission() {
        window.__permissionRequests += 1
        window.__noticePermission = 'granted'
        return 'granted'
      }
      constructor(title, options) { window.__notices.push({ title, options }) }
    }
    const getRegistration = navigator.serviceWorker.getRegistration.bind(navigator.serviceWorker)
    navigator.serviceWorker.getRegistration = async (...args) => {
      const registration = await getRegistration(...args)
      if (registration) registration.showNotification = async (title, options) => { window.__notices.push({ title, options }) }
      return registration
    }
  }, permission)
}

test('Probar aviso requests a pending permission without silently enabling account reminders', async ({ page, context }, testInfo) => {
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  const { headers } = await account(context, testInfo)
  await testPermissionBrowser(context, 'default')
  await page.goto('/preferencias')
  await expect(page.getByText('Permiso del navegador: Pendientes')).toBeVisible()
  await page.getByText('Opciones avanzadas', { exact: true }).click()
  const button = page.getByRole('button', { name: 'Probar aviso' })
  await expect(button).toBeEnabled()
  expect(await page.evaluate(() => window.__permissionRequests)).toBe(0)
  await button.click()
  await expect(page.getByText('Permiso del navegador: Permitidas')).toBeVisible()
  await expect(page.getByRole('status')).toContainText('Aviso de prueba enviado al navegador')
  expect(await page.evaluate(() => window.__notices.length)).toBe(1)
  expect(await page.evaluate(() => window.__permissionRequests)).toBe(1)
  expect((await (await context.request.get('/api/notifications/preferences', { headers })).json()).enabled).toBe(false)
  await expect(page.getByRole('button', { name: 'Activar recordatorios' })).toBeVisible()
  const folder = join(tmpdir(), 'app-medica-cp9')
  mkdirSync(folder, { recursive: true })
  await button.scrollIntoViewIfNeeded()
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
  await page.screenshot({ path: join(folder, `test-notice-permission-${testInfo.project.name}.png`) })
  expect(errors).toEqual([])
})

test('blocked notification permission provides recovery steps and detects a browser settings change', async ({ page, context }, testInfo) => {
  await account(context, testInfo)
  await testPermissionBrowser(context, 'denied')
  await page.goto('/preferencias')
  await expect(page.getByText('Permiso del navegador: Bloqueadas')).toBeVisible()
  await page.getByText('Opciones avanzadas', { exact: true }).click()
  await page.getByRole('button', { name: 'Probar aviso' }).click()
  await expect(page.getByRole('alert')).toContainText('permisos del sitio')
  expect(await page.evaluate(() => window.__permissionRequests)).toBe(0)
  expect(await page.evaluate(() => window.__notices.length)).toBe(0)
  await page.evaluate(() => { window.__noticePermission = 'granted'; window.dispatchEvent(new Event('focus')) })
  await expect(page.getByText('Permiso del navegador: Permitidas')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.getByRole('button', { name: 'Probar aviso' }).click()
  await expect(page.getByRole('status')).toContainText('Aviso de prueba enviado al navegador')
})

test('local reminders require opt-in, claim once and do not disable the account on device opt-out', async ({ page, context }, testInfo) => {
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  const { headers, user } = await account(context, testInfo)
  await context.addInitScript(() => {
    window.__notices = []
    window.__permissionRequests = 0
    window.Notification = class {
      static permission = 'granted'
      static async requestPermission() { window.__permissionRequests += 1; return 'granted' }
      constructor(title, options) { window.__notices.push({ title, options }) }
    }
    // Emulate a browser with foreground notifications but without Web Push.
    delete window.PushManager
    const getRegistration = navigator.serviceWorker.getRegistration.bind(navigator.serviceWorker)
    navigator.serviceWorker.getRegistration = async (...args) => {
      const registration = await getRegistration(...args)
      if (registration) registration.showNotification = async (title, options) => { window.__notices.push({ title, options }) }
      return registration
    }
  })
  const now = new Date()
  const date = now.toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
  const time = now.toLocaleTimeString('en-GB', { timeZone: 'Europe/Madrid', hour: '2-digit', minute: '2-digit' })
  const created = await context.request.post('/api/treatments', { headers, data: {
    medicine_name: 'Recordatorio sintético CP9', dosage_text: 'Dato ficticio revisado', source: 'manual',
    start_date: date, end_date: date, frequency_type: 'specific_times', specific_times: [time],
    timezone: 'Europe/Madrid', reminder_enabled: true, reminder_minutes_before: 0,
  } })
  expect(created.ok()).toBe(true)
  const treatment = await created.json()
  try {
    await page.goto('/preferencias')
    await expect(page).toHaveTitle(/App M[eé]dica/)
    await expect(page.getByRole('heading', { name: 'Preferencias', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Activar recordatorios' })).toBeVisible()
    expect(await page.evaluate(() => window.__permissionRequests)).toBe(0)
    expect(await page.evaluate(() => window.__notices)).toEqual([])
    await page.getByRole('button', { name: 'Activar recordatorios' }).click()
    await expect(page.getByRole('button', { name: 'Desactivar en este dispositivo' })).toBeVisible()
    await expect.poll(() => page.evaluate(() => window.__notices.length)).toBe(1)
    const notice = await page.evaluate(() => window.__notices[0])
    expect(JSON.stringify(notice)).not.toMatch(/CP9|ficticio|dose_id|user_id|treatment_id/)
    expect(notice.options.data).toEqual({ url: '/hoy' })
    const deviceId = await page.evaluate((id) => JSON.parse(localStorage.getItem(`app-medica-notification-device:${id}`)).id, user.id)
    await expect.poll(async () => (await (await context.request.get('/api/notifications/due', {
      headers: { ...headers, 'X-Notification-Device': deviceId },
    })).json()).length).toBe(0)
    const other = await context.request.get('/api/notifications/due', { headers: { ...headers, 'X-Notification-Device': crypto.randomUUID() } })
    expect((await other.json()).length).toBe(1)
    const dose = (await (await context.request.get(`/api/doses?date=${date}`, { headers })).json())[0]
    expect(dose.version).toBe(1)
    expect(dose.notification_sent).toBe(false)
    const folder = join(tmpdir(), 'app-medica-cp9')
    mkdirSync(folder, { recursive: true })
    for (const width of testInfo.project.name.startsWith('desktop') ? [1440, 1280, 1024, 768, 430, 390, 360, 320] : [390]) {
      await page.setViewportSize({ width, height: width > 768 ? 900 : 844 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
      await page.evaluate(() => window.scrollTo(0, 0))
      await page.screenshot({ path: join(folder, `preferences-top-${testInfo.project.name}-${width}.png`) })
      await page.locator('.notification-settings').scrollIntoViewIfNeeded()
      await page.screenshot({ path: join(folder, `preferences-${testInfo.project.name}-${width}.png`) })
    }
    await page.getByRole('button', { name: 'Desactivar en este dispositivo' }).click()
    await expect(page.getByRole('button', { name: 'Activar recordatorios' })).toBeVisible()
    expect((await (await context.request.get('/api/notifications/preferences', { headers })).json()).enabled).toBe(true)
    await page.reload()
    await expect(page.getByRole('button', { name: 'Activar recordatorios' })).toBeVisible()
    expect(await page.evaluate(() => window.__notices.length)).toBe(0)
    expect(errors).toEqual([])
    await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  } finally {
    await context.request.delete(`/api/treatments/${treatment.treatment.id}`, { headers })
  }
})

test('Web Push enrollment and removal use the authenticated backend without enabling foreground duplicates', async ({ page, context }, testInfo) => {
  const { headers } = await account(context, testInfo)
  const endpoint = `https://fcm.googleapis.com/send/synthetic-${randomUUID()}`
  const keys = { p256dh: createECDH('prime256v1').generateKeys().toString('base64url'), auth: randomBytes(16).toString('base64url') }
  await context.addInitScript(({ endpoint, keys }) => {
    let current = null
    window.Notification = class {
      static permission = 'granted'
      static async requestPermission() { return 'granted' }
    }
    window.PushManager = class {}
    const getRegistration = navigator.serviceWorker.getRegistration.bind(navigator.serviceWorker)
    navigator.serviceWorker.getRegistration = async (...args) => {
      const registration = await getRegistration(...args)
      if (registration) Object.defineProperty(registration, 'pushManager', { configurable: true, value: {
        getSubscription: async () => current,
        subscribe: async () => {
          current = { endpoint, toJSON: () => ({ endpoint, keys }), unsubscribe: async () => { current = null; return true } }
          return current
        },
      } })
      return registration
    }
  }, { endpoint, keys })
  const key = await (await context.request.get('/api/push/vapid-public-key', { headers })).json()
  expect(key.available, 'El ejecutor debe generar VAPID desechable para verificar el alta Web Push.').toBe(true)
  try {
    await page.goto('/preferencias')
    await page.evaluate(() => navigator.serviceWorker.ready.then(() => true))
    await page.getByRole('button', { name: 'Activar recordatorios' }).click()
    await expect(page.getByText('Web Push vinculado a esta cuenta.', { exact: true })).toBeVisible()
    const status = await context.request.post('/api/push/subscriptions/status', { headers, data: { endpoint } })
    expect((await status.json()).registered).toBe(true)
    await page.getByRole('button', { name: 'Desactivar en este dispositivo' }).click()
    await expect(page.getByRole('button', { name: 'Activar recordatorios' })).toBeVisible()
    expect((await (await context.request.post('/api/push/subscriptions/status', { headers, data: { endpoint } })).json()).registered).toBe(false)
    expect((await (await context.request.get('/api/notifications/preferences', { headers })).json()).enabled).toBe(true)
  } finally {
    await context.request.delete('/api/push/subscriptions', { headers, data: { endpoint } })
  }
})
