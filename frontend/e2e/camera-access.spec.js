import { expect, test } from '@playwright/test'

test.use({ launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] } })

async function openRecipes(page, context) {
  await context.route('**/api/auth/refresh', (route) => route.fulfill({ json: {
    access_token: 'synthetic-camera-test',
    user: { id: 'synthetic-camera-test', display_name: 'Prueba cámara', email: 'camara@example.com', timezone: 'Europe/Madrid' },
  } }))
  await page.goto('/recetas')
  await expect(page.getByRole('heading', { name: 'Recetas', exact: true })).toBeVisible()
}

test('native getUserMedia accepts localhost and plays a browser-generated camera', async ({ page, context }) => {
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  await context.grantPermissions(['camera'])
  await openRecipes(page, context)
  expect(await page.evaluate(() => window.isSecureContext)).toBe(true)
  await page.getByRole('button', { name: 'Usar cámara', exact: true }).click()
  // Edge's synthetic camera can take longer than the default 5 s on a cold launch.
  await expect(page.getByRole('button', { name: 'Capturar receta' })).toBeEnabled({ timeout: 15000 })
  await page.evaluate(() => { window.testStream = document.querySelector('video').srcObject })
  expect(await page.locator('video').evaluate((video) => video.videoWidth > 0)).toBe(true)
  await page.getByRole('button', { name: 'Cancelar cámara' }).click()
  expect(await page.evaluate(() => window.testStream.getTracks().every((track) => track.readyState === 'ended'))).toBe(true)
  await expect(page.locator('video')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('permission denial preserves manual review and explains the correct permission', async ({ page, context }) => {
  await context.route('**/api/recetas/manual', (route) => route.fulfill({ json: { draft_id: 'manual-camera', source_type: 'manual', ocr_text: '', items: [], warnings: [], confidence: 0 } }))
  await context.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('synthetic blocked camera', 'NotAllowedError') }
  })
  await openRecipes(page, context)
  await page.getByRole('button', { name: 'Introducir manualmente', exact: true }).click()
  await page.getByLabel('Nombre del medicamento', { exact: true }).fill('Prueba de borrador')
  await page.getByLabel('Dosis', { exact: true }).fill('Dato ficticio')
  await page.getByRole('checkbox', { name: /He revisado medicamento/ }).check()
  await page.getByRole('button', { name: 'Usar cámara', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Permiso de cámara bloqueado')
  await expect(page.getByRole('alert')).not.toContainText('NotAllowedError')
  await expect(page.getByRole('alert')).not.toContainText('Código:')
  await expect(page.getByLabel('Nombre del medicamento', { exact: true })).toHaveValue('Prueba de borrador')
  await expect(page.getByRole('checkbox', { name: /He revisado medicamento/ })).toBeChecked()
  await expect(page.getByRole('button', { name: 'Confirmar y guardar' })).toBeEnabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
})
