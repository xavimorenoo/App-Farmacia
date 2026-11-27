import { expect, test } from '@playwright/test'
import { prescriptionFixtures } from './pdf-fixtures.js'

let files
function fixtures() {
  if (!files) files = prescriptionFixtures('ocr')
  return files
}

async function account(page, context, testInfo) {
  const options = { data: { email: `ocr-${testInfo.project.name}-${Date.now()}@example.com`, display_name: 'Prueba OCR', password: 'Clave-OCR-12345', timezone: 'Europe/Madrid' } }
  let response = await context.request.post('/api/auth/register', options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70_000)
    await new Promise((resolve) => setTimeout(resolve, 61_000))
    response = await context.request.post('/api/auth/register', options)
  }
  expect(response.ok()).toBe(true)
  const auth = await response.json()
  await page.goto('/recetas')
  await expect(page.getByRole('heading', { name: 'Recetas', exact: true })).toBeVisible()
  return { Authorization: `Bearer ${auth.access_token}` }
}

async function upload(page, type, value, name) {
  const result = page.waitForResponse((response) => response.url().endsWith('/api/recetas/ocr'))
  await page.locator('input[type=file]').setInputFiles({ name, mimeType: type, buffer: Buffer.from(value, 'base64') })
  const response = await result
  expect(response.ok()).toBe(true)
  return response.json()
}

test('real photo OCR, explicit review, CIMA step and confirmed treatment', { tag: '@live-cima' }, async ({ page, context }, testInfo) => {
  test.setTimeout(90_000)
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  const headers = await account(page, context, testInfo)
  await page.getByLabel('Giro del documento').selectOption('90')
  const draft = await upload(page, 'image/png', fixtures().rotated, 'receta-ficticia-girada.png')
  expect(draft.source_type).toBe('image')
  await expect(page.getByLabel('Nombre del medicamento')).toHaveValue('Prueba 1')
  await expect(page.getByLabel('Frecuencia', { exact: true })).toHaveValue('una vez al día')
  await expect(page.getByRole('button', { name: 'Confirmar y guardar' })).toBeDisabled()
  expect(await (await context.request.get('/api/treatments', { headers })).json()).toEqual([])
  await page.getByRole('checkbox', { name: /He revisado medicamento/ }).check()
  await page.getByRole('button', { name: 'Confirmar y guardar' }).click()
  await expect(page.getByText('Receta guardada tras revisión manual')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('receta-confirmada.png'), fullPage: true })
  await page.getByRole('button', { name: 'Crear tratamiento con medicamento 1' }).click()
  await expect(page.getByLabel('Fecha de inicio')).toHaveValue('')
  await expect(page.getByLabel('Toma 1')).toHaveValue('')
  await expect(page.getByLabel('Activar recordatorios')).not.toBeChecked()
  await expect(page.getByRole('button', { name: 'Crear tratamiento', exact: true })).toBeDisabled()
  const tomorrow = new Date()
  tomorrow.setDate(tomorrow.getDate() + 1)
  const date = tomorrow.toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
  await page.getByLabel('Fecha de inicio').fill(date)
  await page.getByLabel('Fecha de fin').fill(date)
  await page.getByLabel('Toma 1').fill('08:00')
  await page.getByRole('button', { name: 'Buscar coincidencias CIMA' }).click()
  await page.getByRole('checkbox', { name: /He revisado las coincidencias/ }).check()
  await page.getByRole('checkbox', { name: /Confirmo el medicamento/ }).check()
  await page.getByRole('button', { name: 'Crear tratamiento', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Prueba 1', exact: true })).toBeVisible()
  const treatments = await (await context.request.get('/api/treatments', { headers })).json()
  expect(treatments).toHaveLength(1)
  expect(treatments[0].source).toBe('ocr')
  const doses = await (await context.request.get(`/api/doses?date=${date}`, { headers })).json()
  expect(doses).toHaveLength(1)
  expect(doses[0].notification_scheduled).toBe(false)
  await page.goto(`/calendario?date=${date}`)
  await expect(page.locator('.dose-row')).toHaveCount(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(false)
  expect(errors).toEqual([])
})

test('four-page PDF, blank image and invalid upload never create an automatic regimen', async ({ page, context }, testInfo) => {
  test.setTimeout(90_000)
  const headers = await account(page, context, testInfo)
  const draft = await upload(page, 'application/pdf', fixtures().pdf, 'receta-ficticia-4-paginas.pdf')
  expect(draft.items).toHaveLength(4)
  await expect(page.getByLabel('Nombre del medicamento')).toHaveCount(4)
  await expect(page.getByText('PDF procesado completo: 4 paginas.')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('receta-multipagina.png'), fullPage: true })
  const blank = await upload(page, 'image/png', fixtures().blank, 'imagen-vacia.png')
  expect(blank.confidence).toBe(0)
  await expect(page.getByLabel('Nombre del medicamento')).toHaveValue('')
  await page.getByRole('checkbox', { name: /He revisado medicamento/ }).check()
  await page.getByRole('button', { name: 'Confirmar y guardar' }).click()
  await expect(page.getByRole('alert')).toContainText('Completa el nombre y la dosis')
  await page.locator('input[type=file]').setInputFiles({ name: 'roto.png', mimeType: 'image/png', buffer: Buffer.from('invalid') })
  await expect(page.getByRole('alert')).toContainText('No se pudo leer la imagen')
  expect(await (await context.request.get('/api/treatments', { headers })).json()).toEqual([])
})

test('camera capture sends a real synthetic frame to Tesseract and releases the stream', async ({ page, context }, testInfo) => {
  test.setTimeout(60_000)
  const png = fixtures().png
  await context.addInitScript(({ png }) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const image = new Image()
      image.src = `data:image/png;base64,${png}`
      await image.decode()
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth
      canvas.height = image.naturalHeight
      canvas.getContext('2d').drawImage(image, 0, 0)
      const stream = canvas.captureStream(5)
      window.cameraTracksStopped = 0
      for (const track of stream.getTracks()) {
        const stop = track.stop.bind(track)
        track.stop = () => { window.cameraTracksStopped += 1; stop() }
      }
      return stream
    }
  }, { png })
  await account(page, context, testInfo)
  await page.getByRole('button', { name: 'Usar cámara' }).click()
  await expect(page.getByRole('button', { name: 'Capturar receta' })).toBeEnabled()
  await page.screenshot({ path: testInfo.outputPath('receta-camara.png'), fullPage: false })
  const processed = page.waitForResponse((response) => response.url().endsWith('/api/recetas/ocr'))
  await page.getByRole('button', { name: 'Capturar receta' }).click()
  const response = await processed
  expect(response.ok()).toBe(true)
  expect((await response.json()).source_type).toBe('camera')
  await expect(page.getByLabel('Nombre del medicamento')).toHaveValue('Prueba 1')
  expect(await page.evaluate(() => window.cameraTracksStopped)).toBeGreaterThan(0)
  await expect(page.locator('video')).toHaveCount(0)
})
