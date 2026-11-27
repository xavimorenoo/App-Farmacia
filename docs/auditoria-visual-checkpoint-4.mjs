import { chromium } from '../frontend/node_modules/playwright/index.mjs'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'

// Browser-only fixtures; no account, database, OCR or Ollama requests reach the server.
const output = path.resolve(process.env.AUDIT_OUTPUT_DIR || 'docs/assets/checkpoint-4/current')
const baseUrl = process.env.AUDIT_BASE_URL || 'http://127.0.0.1:8080'
const strict = process.env.AUDIT_STRICT === '1'
await mkdir(output, { recursive: true })
const widths = [1440, 1280, 1024, 768, 430, 390, 360]
const today = '2026-10-03'
const user = { id: 'visual-audit', display_name: 'Cuenta de prueba', email: 'visual@example.com', timezone: 'Europe/Madrid', role: 'user' }
const treatment = {
  id: 'treatment-audit', medicine_name: 'Medicamento confirmado de prueba', dosage_text: 'Dosis de prueba revisada',
  instructions: 'Instrucciones de prueba', start_date: today, end_date: today, frequency_type: 'specific_times',
  specific_times: ['08:00', '16:00', '23:00'], status: 'active', source: 'manual', reminder_enabled: true,
  reminder_minutes_before: 10, timezone: 'Europe/Madrid', version: 1,
}
const doses = ['taken', 'skipped', 'missed', 'pending'].map((status, index) => ({
  id: `dose-${index}`, treatment_id: treatment.id, medicine_name: treatment.medicine_name,
  dosage_text: treatment.dosage_text, instructions: treatment.instructions, scheduled_at: `${today}T${['06', '08', '12', '23'][index]}:00:00+02:00`,
  status, reminder_enabled: true, notification_scheduled: true, notification_sent: false, version: 1,
}))
const medicine = {
  nregistro: 'PRUEBA', nombre: 'MEDICAMENTO DE PRUEBA PARA AUDITORIA VISUAL', laboratorio: 'Datos simulados',
  estado: null, comercializado: null, principios_activos: null, requiere_receta: null, afecta_conduccion: null,
  triangulo_negro: null, prospecto_url: null, ficha_tecnica_url: null, presentaciones: [],
}
const item = { nombre_medicamento: treatment.medicine_name, dosis: treatment.dosage_text, frecuencia: 'Frecuencia de prueba', duracion: 'Duracion de prueba', instrucciones: treatment.instructions, confidence: 0.65 }
let scenario = 'default'
const browser = await chromium.launch({ channel: 'msedge', headless: true, args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] })
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'es-ES', timezoneId: 'Europe/Madrid', deviceScaleFactor: 1, serviceWorkers: 'allow' })
await context.addInitScript(() => {
  navigator.mediaDevices.getUserMedia = async () => {
    const canvas = document.createElement('canvas')
    canvas.width = 640
    canvas.height = 480
    const drawing = canvas.getContext('2d')
    drawing.fillStyle = '#edf3f6'
    drawing.fillRect(0, 0, canvas.width, canvas.height)
    drawing.fillStyle = '#22313d'
    drawing.font = '24px sans-serif'
    drawing.fillText('CAMARA SIMULADA - SIN DATOS REALES', 30, 220)
    return canvas.captureStream(5)
  }
})
const page = await context.newPage()
await page.clock.install({ time: new Date('2026-10-03T12:00:00+02:00') })
const runtimeErrors = []
page.on('pageerror', error => { runtimeErrors.push(error.message); console.log(`PAGEERROR: ${error.message}`) })
await context.route('**/api/**', async route => {
  const url = new URL(route.request().url())
  const endpoint = url.pathname
  const json = (data, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
  if (endpoint.startsWith('/api/auth/')) {
    if (endpoint === '/api/auth/password-reset/request') return json({ message: 'Si la cuenta existe, recibiras el codigo de prueba.' })
    if (scenario === 'auth') return json({ detail: 'No hay sesion de prueba' }, 401)
    return json({ access_token: 'visual-audit-only', user })
  }
  if (endpoint === '/api/today') {
    if (scenario === 'today-empty') return json({ next_dose: null, doses: [], treatment_summary: { active: 0 }, active_treatments: [], synced_at: new Date().toISOString() })
    return json({ next_dose: doses[3], doses, treatment_summary: { active: 1 }, active_treatments: [treatment], synced_at: new Date().toISOString() })
  }
  if (endpoint === '/api/treatments') return json(scenario === 'treatment-empty' ? [] : [treatment])
  if (endpoint === '/api/doses' || endpoint === '/api/doses/upcoming') return json(endpoint.endsWith('upcoming') ? [doses[3]] : doses)
  if (endpoint === '/api/notifications/preferences') return json({ enabled: false, reminder_minutes_before: 10, polling_interval_seconds: 60 })
  if (endpoint === '/api/notifications/due') return json({ items: [] })
  if (endpoint === '/api/push/vapid-public-key') return json({ available: false })
  if (endpoint === '/api/privacy/preferences') return json({ retain_prescription_originals: false, retain_chat_history: false })
  if (endpoint === '/api/privacy/deletion-request') return route.fulfill({ status: 204 })
  if (endpoint === '/api/medicamentos/buscar') {
    if (scenario === 'medicine-loading') await new Promise(resolve => setTimeout(resolve, 1200))
    if (scenario === 'medicine-error') return json({ detail: 'Servicio de prueba no disponible. Vuelve a intentarlo.' }, 503)
    return json({ items: scenario === 'medicine-empty' ? [] : [medicine, { ...medicine, nregistro: 'PRUEBA2', nombre: 'OTRO MEDICAMENTO DE PRUEBA' }] })
  }
  if (endpoint.startsWith('/api/medicamentos/')) return json(medicine)
  if (endpoint === '/api/recetas/manual' || endpoint === '/api/recetas/ocr') return json({ draft_id: 'audit-draft', source_type: endpoint.endsWith('manual') ? 'manual' : 'image', ocr_text: 'TEXTO SIMULADO PARA AUDITORIA VISUAL\nRevisar todos los campos antes de confirmar.', confidence: 0.65, warnings: ['Texto de prueba con baja confianza. Revisa los campos.'], items: [item] })
  if (endpoint.endsWith('/confirmar')) return json({ scan_id: 'audit-scan', items: [item] })
  if (endpoint === '/api/chat/stream') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: message\ndata: {"content":"Respuesta de prueba visual. Consulta el calendario para revisar tus tomas confirmadas."}\n\nevent: sources\ndata: {"items":[{"label":"Calendario","type":"calendar","url":"/calendario"}]}\n\nevent: done\ndata: {}\n\n' })
  return json({ detail: 'Endpoint no simulado en auditoria visual' }, 404)
})

const states = [
  ['login', '/login', 'auth'], ['registro', '/registro', 'auth'], ['recuperar', '/recuperar', 'auth'],
  ['recuperar-codigo', '/recuperar', 'auth', async () => { await page.getByLabel(/Correo electr.nico/).fill('visual@example.com'); await page.getByRole('button', { name: /Enviar c.digo/ }).click(); await page.getByLabel(/C.digo recibido/).waitFor() }],
  ['recuperar-emergencia', '/recuperar', 'auth', async () => { await page.getByRole('button', { name: /Usar c.digo de emergencia/ }).click(); await page.getByLabel(/C.digo de emergencia/).waitFor() }],
  ['cuenta-menu', '/hoy', 'default', async () => { await page.locator('.account-trigger').click(); await page.locator('.account-popover, .account-menu .action-popover').waitFor() }],
  ['hoy', '/hoy'], ['hoy-vacio', '/hoy', 'today-empty'], ['medicamentos', '/medicamentos'],
  ['medicamentos-detalle', '/medicamentos', 'default', async () => { await search(); await page.getByRole('button', { name: 'Ver detalle' }).first().click(); await page.getByRole('button', { name: 'Cerrar', exact: true }).waitFor() }],
  ['medicamentos-vacio', '/medicamentos', 'medicine-empty', search],
  ['medicamentos-error', '/medicamentos', 'medicine-error', search],
  ['recetas', '/recetas'],
  ['recetas-manual', '/recetas', 'default', async () => { await page.getByRole('button', { name: 'Introducir manualmente' }).click(); await page.getByRole('heading', { name: 'Revisar antes de guardar' }).waitFor() }],
  ['recetas-ocr', '/recetas', 'default', async () => { await page.locator('input[type=file]').setInputFiles({ name: 'auditoria.png', mimeType: 'image/png', buffer: Buffer.from('solo-fixture-de-prueba') }); await page.getByRole('heading', { name: 'Texto detectado' }).waitFor() }],
  ['recetas-camara', '/recetas', 'default', async () => { await page.getByRole('button', { name: /Escanear con c.mara|Usar c.mara/ }).click(); await page.locator('video').waitFor(); await page.waitForTimeout(200) }],
  ['tratamientos', '/tratamientos'], ['tratamientos-vacio', '/tratamientos', 'treatment-empty'],
  ['tratamiento-formulario', '/tratamientos?nuevo=1'],
  ['tratamiento-tomas-dia', '/tratamientos?nuevo=1', 'default', async () => { await page.getByRole('button', { name: /Veces al d.a/ }).click() }],
  ['tratamiento-edicion', '/tratamientos', 'default', async () => { await page.getByRole('button', { name: 'Editar', exact: true }).click(); await page.getByRole('heading', { name: 'Editar tratamiento', exact: true }).waitFor() }],
  ['calendario', '/calendario'], ['proximas-tomas', '/proximas-tomas'],
  ['asistente', '/asistente'],
  ['asistente-respuesta', '/asistente', 'default', async () => { await page.getByRole('button', { name: /Cu.l es mi pr.xima toma/ }).click(); await page.getByText('Respuesta de prueba visual.', { exact: false }).waitFor() }],
  ['preferencias', '/preferencias'], ['mas', '/mas'],
]
async function search() {
  await page.getByLabel('Nombre del medicamento', { exact: true }).fill('Prueba')
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await page.waitForFunction(() => !document.querySelector('.search-form button[aria-busy="true"]') && ![...document.querySelectorAll('button')].some(button => button.textContent.trim() === 'Buscando...'))
}
const measurements = []
const keyboardChecks = []
try {
  for (const width of widths) {
    await page.setViewportSize({ width, height: width > 900 ? 900 : 844 })
    for (const [name, route, mode = 'default', action] of states.filter(state => !process.argv[2] || process.argv[2].split(',').includes(state[0]))) {
      scenario = mode
      await page.goto(`${baseUrl}${route}`, { waitUntil: 'networkidle' })
      const rendered = await page.locator('h1').count() > 0
      if (action && rendered) await action()
      await page.waitForTimeout(100)
      const result = await page.evaluate(() => {
        const visible = element => { const r = element.getBoundingClientRect(); const css = getComputedStyle(element); return r.width > 0 && r.height > 0 && css.visibility !== 'hidden' && css.display !== 'none' && !element.closest('[hidden]') && !(element.classList.contains('sr-only') && css.clip !== 'auto') }
        const controls = [...document.querySelectorAll('button, a, input, select, textarea')].filter(visible).map(element => {
          const hitArea = element.matches('input[type=checkbox], input[type=file]') ? element.closest('label') || element : element
          const rect = hitArea.getBoundingClientRect(), css = getComputedStyle(element)
          return { text: element.getAttribute('aria-label') || element.textContent.trim().slice(0, 60) || element.id || element.type, tag: element.tagName, type: element.type, width: Math.round(rect.width), height: Math.round(rect.height), fontSize: css.fontSize, color: css.color, background: css.backgroundColor }
        })
        const overflow = [...document.querySelectorAll('body *')].filter(visible).filter(el => el.getBoundingClientRect().right > innerWidth + 1).map(el => ({tag:el.tagName,className:el.className})).slice(0,10)
        const aboveFoldCopy = [...document.querySelectorAll('h1, h2, h3, p, button, nav a, label')].filter(visible).filter(element => element.getBoundingClientRect().top < innerHeight && element.getBoundingClientRect().bottom > 0).map(element => element.innerText.trim()).filter(Boolean)
        return { viewport: innerWidth, scrollWidth: document.documentElement.scrollWidth, overflow, title: document.querySelector('h1')?.innerText, aboveFoldCopy, mainFont: getComputedStyle(document.body).fontFamily, controlsBelow44: controls.filter(control => control.width < 44 || control.height < 44), inputsBelow16: controls.filter(control => ['INPUT','TEXTAREA','SELECT'].includes(control.tag) && !['checkbox', 'file'].includes(control.type) && parseFloat(control.fontSize) < 16), controls }
      })
      measurements.push({ state: name, width, rendered, ...result })
      if (width === 1440 || width === 390 || (width === 360 && ['tratamiento-formulario','calendario','asistente'].includes(name))) {
        await page.evaluate(() => window.scrollTo(0,0))
        await page.screenshot({ path: path.join(output, `${name}-${width}.png`), fullPage: true, animations: 'disabled' })
        await page.screenshot({ path: path.join(output, `${name}-${width}-viewport.png`), animations: 'disabled' })
      }
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
      result.bottomControlCovered = await page.evaluate(() => {
        const nav = document.querySelector('.mobile-nav')?.getBoundingClientRect()
        if (!nav || nav.height === 0) return false
        const controls = [...document.querySelectorAll('main button, main a, main input, main select, main textarea')].map(element => element.getBoundingClientRect()).filter(rect => rect.width > 1 && rect.height > 1)
        return controls.some(rect => rect.bottom > nav.top + 1)
      })
      measurements[measurements.length - 1].bottomControlCovered = result.bottomControlCovered
      if (width === 390 && ['tratamiento-formulario', 'recetas-manual', 'asistente', 'preferencias'].includes(name)) await page.screenshot({ path: path.join(output, `${name}-${width}-bottom.png`), animations: 'disabled' })
      console.log(`${width} ${name}: overflow=${result.scrollWidth > width} controles<44=${result.controlsBelow44.length}`)
    }
    await writeFile(path.join(output, process.argv[2] ? 'measurements-extra.json' : 'measurements.json'), JSON.stringify({ sourceCommit: 'dde0416', fixture: 'synthetic-browser-only', fixtureDate: today, auditedAt: new Date().toISOString(), widths, measurements, runtimeErrors }, null, 2))
  }
  if (strict) {
    scenario = 'default'
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 })
      await page.goto(`${baseUrl}/hoy`, { waitUntil: 'networkidle' })
      await page.keyboard.press('Tab')
      const skipLinkFocused = await page.getByRole('link', { name: 'Saltar al contenido' }).evaluate(element => document.activeElement === element && getComputedStyle(element).outlineStyle !== 'none')
      await page.keyboard.press('Enter')
      const mainFocused = await page.locator('main').evaluate(element => document.activeElement === element)
      await page.getByRole('button', { name: 'Menú de cuenta' }).click()
      await page.keyboard.press('Escape')
      const menuFocusRestored = await page.getByRole('button', { name: 'Menú de cuenta' }).evaluate(element => document.activeElement === element && element.getAttribute('aria-expanded') === 'false')
      await page.goto(`${baseUrl}/asistente`, { waitUntil: 'networkidle' })
      await page.getByRole('button', { name: /Cu.l es mi pr.xima toma/ }).click()
      await page.getByText('Respuesta de prueba visual.', { exact: false }).waitFor()
      await page.locator(width === 1440 ? '.desktop-nav' : '.mobile-nav').getByRole('link', { name: 'Hoy', exact: true }).click()
      await page.getByRole('heading', { name: 'Hoy', exact: true }).waitFor()
      const navigationRestoresContent = await page.locator('main').evaluate(element => document.activeElement === element && window.scrollY === 0)
      const checks = { width, skipLinkFocused, mainFocused, menuFocusRestored, navigationRestoresContent }
      keyboardChecks.push(checks)
      if (Object.entries(checks).some(([name, passed]) => name !== 'width' && !passed)) throw new Error(`Fallo de teclado o navegacion a ${width}px`)
    }
  }
  await writeFile(path.join(output, process.argv[2] ? 'measurements-extra.json' : 'measurements.json'), JSON.stringify({ sourceCommit: 'dde0416', fixture: 'synthetic-browser-only', fixtureDate: today, auditedAt: new Date().toISOString(), widths, measurements, runtimeErrors, keyboardChecks }, null, 2))
  console.log(`Auditoria completada: ${measurements.length} estados/ancho, ${runtimeErrors.length} errores runtime.`)
  if (strict && (runtimeErrors.length || measurements.some(result => !result.rendered || result.scrollWidth > result.width || result.controlsBelow44.length || result.inputsBelow16.length || result.bottomControlCovered))) throw new Error('La matriz visual contiene fallos; revisar measurements.json')
} finally {
  await context.close()
  await browser.close()
}
