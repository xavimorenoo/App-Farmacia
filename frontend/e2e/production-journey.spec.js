import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { prescriptionFixtures } from './pdf-fixtures.js'

const PASSWORD = 'Synthetic-production-check-12345'

async function credential(context, method, path, options, testInfo) {
  let response = await context.request[method](path, options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request[method](path, options)
  }
  return response
}

async function erase(context, auth, testInfo) {
  const options = {
    headers: { Authorization: `Bearer ${auth.access_token}` }, data: { password: PASSWORD, confirmation: 'ELIMINAR' },
  }
  let response = await credential(context, 'delete', '/api/privacy/account', options, testInfo)
  if (response.status() === 401) {
    const login = await credential(context, 'post', '/api/auth/login', { data: { email: auth.user.email, password: PASSWORD } }, testInfo)
    expect(login.status()).toBe(200)
    options.headers.Authorization = `Bearer ${(await login.json()).access_token}`
    response = await credential(context, 'delete', '/api/privacy/account', options, testInfo)
  }
  expect(response.status()).toBe(204)
}

async function submitCredentials(page, path, buttonName, testInfo) {
  const submit = async () => {
    const result = page.waitForResponse((response) => new URL(response.url()).pathname === path)
    await page.getByRole('button', { name: buttonName, exact: true }).click()
    return result
  }
  let response = await submit()
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await page.waitForTimeout(61000)
    response = await submit()
  }
  return response
}

async function register(page, testInfo) {
  await page.goto('/registro')
  await page.getByLabel('Nombre visible').fill('Prueba desechable')
  await page.getByLabel('Correo electrónico').fill(`verification-${randomUUID()}@example.com`)
  await page.getByLabel('Contraseña', { exact: true }).fill(PASSWORD)
  const response = await submitCredentials(page, '/api/auth/register', 'Crear cuenta', testInfo)
  expect(response.status()).toBe(201)
  const auth = await response.json()
  await page.getByRole('button', { name: 'He guardado los códigos' }).click()
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  return auth
}

/* Synthetic input is deliberately non-clinical; the selected medicine must come from CIMA. */
function photo() {
  return Buffer.from(prescriptionFixtures('cima').png, 'base64')
}

/* Full integration: no browser routes or network responses are intercepted. */
test('registro → OCR real → revisión → CIMA real → tratamiento → calendario → tomada', { tag: '@live-cima' }, async ({ page, context }, testInfo) => {
  test.setTimeout(240000)
  const auth = await register(page, testInfo)
  const headers = { Authorization: `Bearer ${auth.access_token}` }
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().includes('401 (Unauthorized)')) errors.push(message.text())
  })
  try {
    // No route interception: browser, API, Tesseract, CIMA and PostgreSQL are real.
    const official = await context.request.get('/api/medicamentos/buscar?nombre=ibuprofeno', { headers, timeout: 90000 })
    expect(official.status()).toBe(200)
    const medicine = (await official.json()).items.slice(0, 6).find((item) => item.nregistro && item.prospecto_url)
    expect(medicine, 'La prueba requiere una coincidencia oficial con prospecto, no datos inventados.').toBeTruthy()
    await page.goto('/recetas')
    const processed = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/recetas/ocr')
    await page.locator('input[type=file]').setInputFiles({ name: 'receta-sintetica.png', mimeType: 'image/png', buffer: photo() })
    expect((await processed).status()).toBe(200)
    await expect(page.getByLabel('Nombre del medicamento', { exact: true })).toHaveValue(/ibuprofeno/i)
    await expect(page.getByRole('button', { name: 'Confirmar y guardar' })).toBeDisabled()
    expect(await (await context.request.get('/api/treatments', { headers })).json()).toEqual([])
    await page.getByLabel('Dosis', { exact: true }).fill('DATO FICTICIO CONFIRMADO')
    await page.getByRole('checkbox', { name: /He revisado medicamento/ }).check()
    await page.getByRole('button', { name: 'Confirmar y guardar' }).click()
    await page.getByRole('button', { name: 'Crear tratamiento con medicamento 1' }).click()
    await page.getByRole('button', { name: 'Buscar coincidencias CIMA' }).click()
    const match = page.locator('.cima-match-list article').filter({ has: page.getByText(medicine.nombre, { exact: true }) })
    await match.getByRole('button', { name: 'Elegir', exact: true }).click()
    await expect(page.getByLabel('Número de registro CIMA')).toHaveValue(medicine.nregistro)
    await expect(page.getByLabel('Dosis indicada')).toHaveValue('DATO FICTICIO CONFIRMADO')
    const prospectus = page.getByRole('link', { name: 'Prospecto', exact: true })
    await expect(prospectus).toBeVisible()
    expect(new URL(await prospectus.getAttribute('href')).hostname).toBe('cima.aemps.es')
    const date = new Date(Date.now() + 86400000).toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
    await page.getByLabel('Fecha de inicio').fill(date)
    await page.getByLabel('Fecha de fin').fill(date)
    await page.getByLabel('Toma 1', { exact: true }).fill('09:00')
    await page.getByRole('checkbox', { name: /Confirmo el medicamento/ }).check()
    const created = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/treatments' && response.request().method() === 'POST')
    await page.getByRole('button', { name: 'Crear tratamiento', exact: true }).click()
    const response = await created
    expect(response.status()).toBe(201)
    const treatment = (await response.json()).treatment
    expect(treatment.nregistro).toBe(medicine.nregistro)
    expect(treatment.source).toBe('ocr')
    await page.goto(`/calendario?date=${date}`)
    const row = page.locator('.dose-row')
    await expect(row).toHaveCount(1)
    await row.getByRole('button', { name: 'Tomada', exact: true }).click()
    await expect(row.locator('.status-badge')).toHaveText('Tomada')
    await page.reload()
    await expect(page).toHaveURL(new RegExp(`/calendario\\?date=${date}$`))
    await expect(page).toHaveTitle(/App M[eé]dica/)
    await expect(page.getByRole('heading', { name: 'Calendario', exact: true })).toBeVisible()
    await expect(page.locator('vite-error-overlay, [data-nextjs-dialog]')).toHaveCount(0)
    await expect(page.locator('.dose-row .status-badge')).toHaveText('Tomada')
    const doses = await (await context.request.get(`/api/doses?date=${date}`, { headers })).json()
    expect(doses[0].status).toBe('taken')
    expect(doses[0].taken_at).toBeTruthy()
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
    await page.screenshot({ path: testInfo.outputPath('confirmed-official-treatment.png') })
    expect(errors).toEqual([])
  } finally { await erase(context, auth, testInfo) }
})

test('dos navegadores aíslan usuarios, recursos ajenos y estado tras logout', async ({ page, context, browser, baseURL }, testInfo) => {
  test.setTimeout(90000)
  const alice = await register(page, testInfo)
  const other = await browser.newContext({ baseURL, viewport: testInfo.project.use.viewport })
  let bob
  try {
    const bobPage = await other.newPage()
    bob = await register(bobPage, testInfo)
    const a = { Authorization: `Bearer ${alice.access_token}` }
    const b = { Authorization: `Bearer ${bob.access_token}` }
    const date = new Date(Date.now() + 86400000).toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
    const response = await context.request.post('/api/treatments', { headers: a, data: {
      medicine_name: 'Dato exclusivo de cuenta A', dosage_text: 'Dato ficticio confirmado',
      start_date: date, end_date: date, frequency_type: 'specific_times', specific_times: ['09:00'], timezone: 'Europe/Madrid',
    } })
    expect(response.status()).toBe(201)
    const created = await response.json()
    await page.goto('/tratamientos')
    await expect(page.getByRole('heading', { name: 'Dato exclusivo de cuenta A', exact: true })).toBeVisible()
    await bobPage.goto('/tratamientos')
    await expect(bobPage.getByRole('heading', { name: 'No hay tratamientos', exact: true })).toBeVisible()
    expect((await other.request.get(`/api/treatments/${created.treatment.id}`, { headers: b })).status()).toBe(404)
    expect((await other.request.patch(`/api/doses/${created.doses[0].id}/taken`, { headers: b, data: {} })).status()).toBe(404)
    await page.getByRole('button', { name: 'Menú de cuenta' }).click()
    await page.getByRole('button', { name: 'Cerrar sesión' }).click()
    await expect(page.getByRole('heading', { name: 'Iniciar sesión', exact: true })).toBeVisible()
    await bobPage.reload()
    await expect(bobPage.getByRole('heading', { name: 'No hay tratamientos', exact: true })).toBeVisible()
    await page.getByLabel('Correo electrónico').fill(alice.user.email)
    await page.getByLabel('Contraseña', { exact: true }).fill(PASSWORD)
    const logged = await submitCredentials(page, '/api/auth/login', 'Iniciar sesión', testInfo)
    expect(logged.status()).toBe(200)
    alice.access_token = (await logged.json()).access_token
    await page.goto('/tratamientos')
    await expect(page.getByRole('heading', { name: 'Dato exclusivo de cuenta A', exact: true })).toBeVisible()
    const stored = await (await context.request.get(`/api/doses?date=${date}`, { headers: { Authorization: `Bearer ${alice.access_token}` } })).json()
    expect(stored[0].status).toBe('pending')
  } finally {
    try {
      if (bob) await erase(other, bob, testInfo)
      await erase(context, alice, testInfo)
    } finally { await other.close() }
  }
})
