import { expect, test } from '@playwright/test'

test('official catalog, detail, refresh, clear and controlled error', async ({ page, context }) => {
  const errors = []
  const searches = []
  let unavailable = false
  page.on('pageerror', (error) => errors.push(error.message))
  await context.route('**/api/auth/refresh', (route) => route.fulfill({ json: { access_token: 'synthetic-cima-ui', user: { id: 'synthetic-cima-ui', display_name: 'Prueba CIMA', email: 'cima@example.com', timezone: 'Europe/Madrid' } } }))
  const medicine = { nregistro: '123', nombre: 'Medicamento sintetico', estado: 'Autorizado', prospecto_url: 'https://cima.aemps.es/cima/pdfs/p/123/P_123.pdf', ficha_tecnica_url: null }
  await context.route('**/api/medicamentos/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/buscar')) {
      searches.push(url)
      if (unavailable) return route.fulfill({ status: 502, json: { detail: 'CIMA/AEMPS no esta disponible.' } })
      return route.fulfill({ json: { items: [medicine] } })
    }
    return route.fulfill({ json: medicine })
  })
  await page.goto('/medicamentos')
  await expect(page.getByRole('heading', { name: 'Medicamentos', exact: true })).toBeVisible()
  await page.getByLabel('Nombre del medicamento', { exact: true }).fill('Prueba')
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Resultados (1)' })).toBeVisible()
  await page.getByRole('button', { name: 'Ver detalle' }).click()
  await expect(page.getByText('Información oficial CIMA/AEMPS · Registro 123')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Prospecto', exact: true })).toHaveCount(2)
  await expect(page.getByRole('link', { name: 'Ficha técnica', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Actualizar resultados' }).click()
  await expect(page.getByRole('heading', { name: 'Resultados (1)' })).toBeVisible()
  expect(searches.at(-1).searchParams.get('actualizar')).toBe('true')
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
  await page.getByRole('button', { name: 'Limpiar búsqueda' }).click()
  await expect(page.getByRole('heading', { name: 'Empieza con una búsqueda' })).toBeVisible()
  unavailable = true
  await page.getByLabel('Nombre del medicamento', { exact: true }).fill('Prueba')
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No se pudo completar la búsqueda' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Sin resultados' })).toHaveCount(0)
  expect(errors).toEqual([])
})
