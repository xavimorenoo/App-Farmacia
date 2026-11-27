import { expect, test } from '@playwright/test'

async function account(context, testInfo) {
  const email = `calendar-${Date.now()}-${Math.random().toString(16).slice(2)}@example.com`
  const password = 'Clave-calendario-12345'
  const options = { data: { display_name: 'Prueba calendario', email, password, timezone: 'Europe/Madrid' } }
  let response = await context.request.post('/api/auth/register', options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request.post('/api/auth/register', options)
  }
  expect(response.ok()).toBe(true)
  const auth = await response.json()
  const date = new Date(Date.now() + 86400000).toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
  const headers = { Authorization: `Bearer ${auth.access_token}` }
  const created = await context.request.post('/api/treatments', { headers, data: {
    medicine_name: 'Tratamiento sintético calendario', dosage_text: 'Dato ficticio revisado',
    start_date: date, end_date: date, frequency_type: 'specific_times', specific_times: ['00:00', '08:00', '20:00'],
    source: 'manual', timezone: 'Europe/Madrid', reminder_enabled: false,
  } })
  expect(created.ok()).toBe(true)
  return { auth, headers, email, password, date, created: await created.json() }
}

test('skip, pause and resume keep confirmed history and update Today without reload', async ({ page, context }, testInfo) => {
  const data = await account(context, testInfo)
  await page.goto('/hoy')
  await expect(page.locator('.next-dose-time strong')).toHaveText('00:00')
  await page.getByRole('button', { name: 'Omitir', exact: true }).click()
  await expect(page.locator('.next-dose-time strong')).toHaveText('08:00')
  await page.goto(`/calendario?date=${data.date}`)
  await expect(page.locator('.dose-row').first()).toContainText('Omitida')
  const skipped = (await (await context.request.get(`/api/doses?date=${data.date}`, { headers: data.headers })).json())[0]
  expect(skipped.id).toBe(data.created.doses[0].id)

  await page.goto('/tratamientos')
  await page.getByRole('button', { name: /Más acciones de/ }).click()
  await page.getByRole('button', { name: 'Pausar', exact: true }).click()
  await expect(page.locator('.treatment-row .status-badge')).toHaveText('Pausado')
  await page.goto('/hoy')
  await expect(page.getByText('No hay más tomas programadas', { exact: true })).toBeVisible()
  await page.goto(`/calendario?date=${data.date}`)
  await expect(page.locator('.dose-row')).toHaveCount(1)
  await expect(page.locator('.dose-row')).toContainText('Omitida')

  await page.goto('/tratamientos')
  await page.getByRole('button', { name: /Más acciones de/ }).click()
  await page.getByRole('button', { name: 'Activar', exact: true }).click()
  await expect(page.locator('.treatment-row .status-badge')).toHaveText('Activo')
  await page.goto(`/calendario?date=${data.date}`)
  await expect(page.locator('.dose-row')).toHaveCount(3)
  await expect(page.locator('.dose-row').first()).toContainText('Omitida')
  const row = page.locator('.dose-row').first()
  await row.getByRole('button', { name: 'Pendiente', exact: true }).click()
  await expect(row.locator('.status-badge')).toHaveText('Pendiente')
  page.once('dialog', (dialog) => dialog.dismiss())
  await row.getByRole('button', { name: 'Omitir', exact: true }).click()
  await expect(row.locator('.status-badge')).toHaveText('Pendiente')
  await row.getByRole('button', { name: 'Tomada', exact: true }).click()
  await expect(row.locator('.status-badge')).toHaveText('Tomada')
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
  await page.screenshot({ path: testInfo.outputPath('calendar-history.png'), fullPage: true })
  await page.goto('/tratamientos')
  await page.getByRole('button', { name: /Más acciones de/ }).click()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Eliminar', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No hay tratamientos', exact: true })).toBeVisible()
  expect(await (await context.request.get(`/api/doses?date=${data.date}`, { headers: data.headers })).json()).toEqual([])
})

test('two devices keep unsaved edits, reject stale versions and display account time', async ({ page, context, browser, baseURL }, testInfo) => {
  test.setTimeout(60000)
  const data = await account(context, testInfo)
  const other = await browser.newContext({ baseURL, timezoneId: 'America/New_York', viewport: { width: 390, height: 844 }, locale: 'es-ES' })
  try {
    const credentials = { data: { email: data.email, password: data.password } }
    let login = await other.request.post('/api/auth/login', credentials)
    if (login.status() === 429) {
      testInfo.setTimeout(testInfo.timeout + 70000)
      await new Promise((resolve) => setTimeout(resolve, 61000))
      login = await other.request.post('/api/auth/login', credentials)
    }
    expect(login.status()).toBe(200)
    const remote = await other.newPage()
    const path = `/tratamientos?editar=${data.created.treatment.id}`
    await page.goto(path)
    await page.getByLabel('Instrucciones', { exact: true }).fill('Edición local sin guardar')
    await remote.goto('/proximas-tomas')
    await expect(remote.locator('.dose-row time').nth(1)).toContainText('08:00')
    await remote.goto(path)
    await remote.getByLabel('Instrucciones', { exact: true }).fill('Edición del segundo dispositivo')
    await remote.getByRole('button', { name: 'Guardar cambios' }).click()
    await expect(remote).toHaveURL(/\/tratamientos$/)
    await page.getByRole('button', { name: 'Guardar cambios' }).click()
    await expect(page.getByText('El tratamiento ha cambiado en otro dispositivo. Actualiza antes de continuar.', { exact: true })).toBeVisible()
    await expect(page.getByLabel('Instrucciones', { exact: true })).toHaveValue('Edición local sin guardar')
    await expect(page.getByRole('button', { name: 'Cargar versión actual' })).toBeVisible()
    await page.screenshot({ path: testInfo.outputPath('calendar-conflict.png'), fullPage: true })
    page.once('dialog', (dialog) => dialog.accept())
    await page.getByRole('button', { name: 'Cargar versión actual' }).click()
    await expect(page.getByLabel('Instrucciones', { exact: true })).toHaveValue('Edición del segundo dispositivo')
    await page.getByRole('button', { name: 'Guardar cambios' }).click()
    await expect(page).toHaveURL(/\/tratamientos$/)
    const doses = await (await context.request.get(`/api/doses?date=${data.date}`, { headers: data.headers })).json()
    expect(doses.map((dose) => dose.id)).toEqual(data.created.doses.map((dose) => dose.id))
  } finally { await other.close() }
})
