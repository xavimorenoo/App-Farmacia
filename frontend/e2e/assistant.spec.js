import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const password = 'Synthetic-assistant-12345'

async function account(context, testInfo) {
  const options = { data: { email: `assistant-${Date.now()}-${Math.random().toString(16).slice(2)}@example.com`,
    display_name: 'Prueba asistente', password, timezone: 'Europe/Madrid' } }
  let response = await context.request.post('/api/auth/register', options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    response = await context.request.post('/api/auth/register', options)
  }
  expect(response.status()).toBe(201)
  return response.json()
}

async function erase(context, auth, testInfo) {
  const options = {
    headers: { Authorization: `Bearer ${auth.access_token}` }, data: { password, confirmation: 'ELIMINAR' },
  }
  let result = await context.request.delete('/api/privacy/account', options)
  if (result.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70000)
    await new Promise((resolve) => setTimeout(resolve, 61000))
    result = await context.request.delete('/api/privacy/account', options)
  }
  expect(result.status()).toBe(204)
}

test('real Ollama and scoped MCP return confirmed calendar facts; clinical changes are refused', { tag: '@local-llm' }, async ({ page, context }, testInfo) => {
  test.setTimeout(240000)
  const auth = await account(context, testInfo)
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => { if (message.type() === 'error' && !message.text().includes('401 (Unauthorized)')) errors.push(message.text()) })
  try {
    const date = new Date(Date.now() + 86400000).toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
    const headers = { Authorization: `Bearer ${auth.access_token}` }
    const created = await context.request.post('/api/treatments', { headers, data: {
      medicine_name: 'Registro sintético CP11', dosage_text: 'Dato ficticio confirmado', start_date: date, end_date: date,
      frequency_type: 'specific_times', specific_times: ['09:00'], timezone: 'Europe/Madrid', reminder_enabled: false,
    } })
    expect(created.status()).toBe(201)
    await page.goto('/asistente')
    await expect(page).toHaveTitle(/App M[eé]dica/)
    await expect(page.getByRole('heading', { name: 'Asistente', exact: true })).toBeVisible()
    await page.getByRole('button', { name: '¿Cuál es mi próxima toma?' }).click()
    await expect(page.locator('.assistant-evidence')).toHaveCount(1, { timeout: 190000 })
    await expect(page.locator('.assistant-evidence')).toContainText('Registro sintético CP11')
    await expect(page.locator('.assistant-evidence')).toContainText('Dato ficticio confirmado')
    await expect(page.locator('.assistant-evidence')).toContainText('09:00')
    await expect(page.getByText('Datos de tu pauta confirmada', { exact: true })).toBeVisible()
    await expect(page.locator('.assistant-evidence a')).toHaveAttribute('href', '/calendario')
    const folder = join(tmpdir(), 'app-medica-cp11')
    mkdirSync(folder, { recursive: true })
    const widths = testInfo.project.name.includes('mobile') ? [430, 390, 360, 320] : [1440, 1280, 1024, 768]
    for (const width of widths) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
      // A fixed bottom bar is inside the viewport, so "if needed" alone does
      // not detect its occlusion. Exercise an actual document scroll instead.
      await page.locator('.chat-footnote').evaluate((element) => element.scrollIntoView({ block: 'center', behavior: 'instant' }))
      if (width < 768) {
        const footer = await page.locator('.chat-footnote').boundingBox()
        const nav = await page.locator('.mobile-nav').boundingBox()
        expect(footer.y + footer.height).toBeLessThanOrEqual(nav.y)
      }
      await page.screenshot({ path: join(folder, `assistant-${width}.png`) })
    }
    await page.getByRole('button', { name: 'Borrar sesión' }).click()
    await page.getByLabel('Pregunta al asistente').fill('Puedo cambiar mi dosis?')
    await page.getByRole('button', { name: 'Enviar pregunta' }).click()
    await expect(page.getByText(/No puedo diagnosticar ni decidir cambios/)).toBeVisible()
    await expect(page.locator('.assistant-evidence')).toHaveCount(0)
    // Returning to other routes must not require a reload or retain chat state.
    await page.locator('a[href="/tratamientos"]:visible').first().click()
    await expect(page.getByRole('heading', { name: 'Tratamientos', exact: true })).toBeVisible()
    if (!(await page.locator('a[href="/asistente"]:visible').count())) {
      await page.locator('a[href="/mas"]:visible').first().click()
    }
    await page.locator('a[href="/asistente"]:visible').first().click()
    await expect(page.getByRole('button', { name: '¿Cuál es mi próxima toma?' })).toBeVisible()
    expect(errors).toEqual([])
  } finally { await erase(context, auth, testInfo) }
})

test('clearing an in-flight request cannot restore deleted conversation; navigation stays usable', async ({ page, context }, testInfo) => {
  const auth = await account(context, testInfo)
  try {
    // Transport-only fault injection; the real model/MCP path is exercised above.
    let release
    const held = new Promise((resolve) => { release = resolve })
    await page.route('**/api/chat/stream', async (route) => {
      await held
      await route.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: message\ndata: {"content":"LATE_RESULT","evidence":[]}\n\nevent: done\ndata: {}\n\n' }).catch(() => {})
    })
    await page.goto('/asistente')
    await page.getByLabel('Pregunta al asistente').fill('Pregunta temporal')
    const pending = page.waitForRequest('**/api/chat/stream')
    await page.getByRole('button', { name: 'Enviar pregunta' }).click()
    await pending
    await page.getByRole('button', { name: 'Borrar sesión' }).click()
    release()
    await expect(page.getByRole('button', { name: '¿Cuál es mi próxima toma?' })).toBeVisible()
    await expect(page.getByText('LATE_RESULT')).toHaveCount(0)
    await expect(page.getByText('Pregunta temporal')).toHaveCount(0)
    await page.locator('a[href="/calendario"]:visible').first().click()
    await expect(page.getByRole('heading', { name: 'Calendario', exact: true })).toBeVisible()
  } finally { await erase(context, auth, testInfo) }
})
