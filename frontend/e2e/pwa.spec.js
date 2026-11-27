import { expect, test } from '@playwright/test'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import path from 'node:path'

async function account(context, testInfo) {
  const suffix = `${testInfo.project.name}-${Date.now()}-${Math.random().toString(16).slice(2)}`
  const options = { data: { display_name: 'Prueba PWA', email: `pwa-${suffix}@example.com`, password: 'Clave-PWA-12345', timezone: 'Europe/Madrid' } }
  let response = await context.request.post('/api/auth/register', options)
  if (response.status() === 429) {
    testInfo.setTimeout(testInfo.timeout + 70_000)
    await new Promise((resolve) => setTimeout(resolve, 61_000))
    response = await context.request.post('/api/auth/register', options)
  }
  expect(response.ok()).toBe(true)
  const auth = await response.json()
  const date = new Date()
  date.setDate(date.getDate() + 1)
  const tomorrow = date.toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
  const created = await context.request.post('/api/treatments', {
    headers: { Authorization: `Bearer ${auth.access_token}` },
    data: { medicine_name: 'Tratamiento sintetico PWA', dosage_text: 'Pauta ficticia de prueba', start_date: tomorrow, end_date: tomorrow, frequency_type: 'specific_times', specific_times: ['08:00', '20:00'], source: 'manual', timezone: 'Europe/Madrid' },
  })
  expect(created.ok()).toBe(true)
  const treatment = await created.json()
  return { auth, tomorrow, dose: treatment.doses[0] }
}

async function ready(page) {
  await page.goto('/hoy')
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  await page.evaluate(async () => { await navigator.serviceWorker.ready })
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
}

async function queueCount(page) {
  return page.evaluate(() => new Promise((resolve, reject) => {
    const request = indexedDB.open('app-medica-offline')
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      const db = request.result
      const query = db.transaction('mutations').objectStore('mutations').count()
      query.onsuccess = () => { db.close(); resolve(query.result) }
    }
  }))
}

test('PWA shell, encrypted offline changes, navigation and exact-once reconnection', async ({ page, context }, testInfo) => {
  const { auth, tomorrow, dose } = await account(context, testInfo)
  await ready(page)
  const manifest = await (await context.request.get('/manifest.webmanifest')).json()
  expect(manifest.start_url).toBe('/hoy')
  expect(manifest.display).toBe('standalone')
  expect(manifest.icons.some((icon) => icon.sizes === '512x512' && icon.purpose === 'maskable')).toBe(true)
  for (const icon of manifest.icons) {
    const dimensions = await page.evaluate(async (src) => { const image = new Image(); image.src = src; await image.decode(); return `${image.naturalWidth}x${image.naturalHeight}` }, icon.src)
    expect(dimensions).toBe(icon.sizes)
  }
  await page.goto(`/calendario?date=${tomorrow}`)
  await expect(page.locator('.dose-row')).toHaveCount(2)
  await page.goto('/proximas-tomas')
  await expect(page.locator('.dose-row')).toHaveCount(2)
  await page.goto('/hoy')
  await expect(page.getByRole('heading', { name: 'Tratamiento sintetico PWA', exact: true })).toBeVisible()

  await context.setOffline(true)
  let capturedAt
  try {
    await page.getByRole('button', { name: 'Marcar tomada', exact: true }).click()
    await expect.poll(() => queueCount(page)).toBe(1)
    capturedAt = await page.locator('.next-dose-time strong').innerText()
    expect(capturedAt).toBe('20:00')
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page.getByText('Datos guardados sin conexión')).toBeVisible()
    await expect(page.locator('.next-dose-time strong')).toHaveText('20:00')
    const encrypted = await page.evaluate(() => new Promise((resolve) => {
      const request = indexedDB.open('app-medica-offline')
      request.onsuccess = () => {
        const db = request.result
        const query = db.transaction('mutations').objectStore('mutations').getAll()
        query.onsuccess = () => { db.close(); resolve(JSON.stringify(query.result)) }
      }
    }))
    expect(encrypted).not.toContain('Tratamiento sintetico PWA')
    expect(encrypted).not.toContain('occurredAt')
    await page.goto(`/calendario?date=${tomorrow}`)
    await expect(page.locator('.dose-row').first()).toContainText('Tomada')
    await page.goto('/proximas-tomas')
    await expect(page.locator('.dose-row')).toHaveCount(1)
    const cacheUrls = await page.evaluate(async () => {
      const urls = []
      for (const name of await caches.keys()) for (const request of await (await caches.open(name)).keys()) urls.push(request.url)
      return urls
    })
    expect(cacheUrls.some((url) => new URL(url).pathname.startsWith('/api'))).toBe(false)
  } finally { await context.setOffline(false) }
  await expect.poll(() => queueCount(page), { timeout: 40_000 }).toBe(0)
  const headers = { Authorization: `Bearer ${auth.access_token}` }
  const remote = await (await context.request.get(`/api/doses?date=${tomorrow}`, { headers })).json()
  const saved = remote.find((item) => item.id === dose.id)
  expect(saved.status).toBe('taken')
  expect(saved.version).toBe(2)
  expect(Date.now() - new Date(saved.taken_at).getTime()).toBeLessThan(120_000)
  await page.screenshot({ path: testInfo.outputPath('pwa-synchronized.png'), fullPage: true })
})

test('409 requires review; logout also removes offline data in another tab', async ({ page, context }, testInfo) => {
  const { auth, tomorrow, dose } = await account(context, testInfo)
  await ready(page)
  await context.setOffline(true)
  await page.getByRole('button', { name: 'Marcar tomada', exact: true }).click()
  await expect.poll(() => queueCount(page)).toBe(1)
  const changed = await context.request.patch(`/api/doses/${dose.id}/skipped`, {
    headers: { Authorization: `Bearer ${auth.access_token}` }, data: { expected_version: 1 },
  })
  expect(changed.ok()).toBe(true)
  await context.setOffline(false)
  await expect(page.getByText('Hay cambios locales que requieren revision.')).toBeVisible({ timeout: 40_000 })
  await page.getByText('Revisar 1 cambios').click()
  await expect(page.getByText('La toma ha cambiado en el servidor. Revisa el calendario.')).toBeVisible()
  await expect(page.getByText('Datos guardados sin conexión')).not.toBeVisible()
  await expect(page.locator('.next-dose-time strong')).toHaveText('20:00')
  expect(await queueCount(page)).toBe(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(false)
  await page.screenshot({ path: testInfo.outputPath('pwa-conflict.png'), fullPage: true })
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Descartar cambio local' }).click()
  await expect.poll(() => queueCount(page)).toBe(0)
  const headers = { Authorization: `Bearer ${auth.access_token}` }
  const remote = await (await context.request.get(`/api/doses?date=${tomorrow}`, { headers })).json()
  expect(remote.find((item) => item.id === dose.id).status).toBe('skipped')
  const otherTab = await context.newPage()
  await otherTab.goto('/hoy')
  await expect(otherTab.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Menú de cuenta' }).click()
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(otherTab).toHaveURL(/\/login$/)
  const counts = await page.evaluate(() => new Promise((resolve) => {
    const request = indexedDB.open('app-medica-offline')
    request.onsuccess = () => {
      const db = request.result
      const stores = ['keys', 'cache', 'mutations', 'meta']
      Promise.all(stores.map((name) => new Promise((done) => { const count = db.transaction(name).objectStore(name).count(); count.onsuccess = () => done(count.result) }))).then((values) => { db.close(); resolve(values) })
    }
  }))
  expect(counts).toEqual([0, 0, 0, 0])
})

test('migrates a v1 queue without automatically applying old ambiguous actions', async ({ page, context }, testInfo) => {
  const { auth, dose } = await account(context, testInfo)
  await page.goto('/manifest.webmanifest')
  await page.evaluate(async ({ user, doseId }) => {
    const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
    async function encrypted(value) {
      const iv = crypto.getRandomValues(new Uint8Array(12))
      const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(value)))
      return { iv: [...iv], data: [...new Uint8Array(data)] }
    }
    const profile = await encrypted(user)
    const mutation = await encrypted({ idempotencyKey: 'legacy', doseId, action: 'taken', expectedVersion: 1 })
    await new Promise((resolve, reject) => {
      const request = indexedDB.open('app-medica-offline', 1)
      request.onupgradeneeded = () => { request.result.createObjectStore('keys'); request.result.createObjectStore('cache'); request.result.createObjectStore('mutations', { keyPath: 'id' }) }
      request.onerror = () => reject(request.error)
      request.onsuccess = () => {
        const db = request.result
        const tx = db.transaction(['keys', 'cache', 'mutations'], 'readwrite')
        tx.objectStore('keys').put(key, user.id)
        tx.objectStore('cache').put(profile, `${user.id}:profile`)
        tx.objectStore('mutations').put({ id: 'legacy', userId: user.id, payload: mutation })
        tx.oncomplete = () => { db.close(); resolve() }
      }
    })
    localStorage.setItem('app-medica-last-user', user.id)
  }, { user: auth.user, doseId: dose.id })
  await ready(page)
  await expect(page.getByText('Hay cambios locales que requieren revision.')).toBeVisible()
  await page.getByText('Revisar 1 cambios').click()
  await expect(page.getByText('Cambio anterior a esta version: revisa la agenda antes de registrarlo.')).toBeVisible()
  expect(await queueCount(page)).toBe(1)
  await expect(page.locator('.next-dose-time strong')).toHaveText('08:00')
})

test('a production worker update waits for approval and keeps local data', async ({ page, context, baseURL }, testInfo) => {
  test.setTimeout(60_000)
  await account(context, testInfo)
  const root = path.resolve('dist')
  let revision = 1
  const server = createServer(async (request, response) => {
    try {
      const pathname = new URL(request.url, 'http://127.0.0.1').pathname
      if (pathname.startsWith('/api/')) {
        const upstream = await fetch(new URL(request.url, baseURL), { method: request.method, headers: { cookie: request.headers.cookie || '', 'content-type': 'application/json', ...(request.headers.authorization ? { authorization: request.headers.authorization } : {}) }, ...(request.method !== 'GET' ? { body: await streamBody(request) } : {}) })
        response.writeHead(upstream.status, { 'content-type': upstream.headers.get('content-type') || 'application/json', 'cache-control': 'no-store', ...(upstream.headers.getSetCookie().length ? { 'set-cookie': upstream.headers.getSetCookie() } : {}) })
        response.end(Buffer.from(await upstream.arrayBuffer()))
        return
      }
      const extension = path.extname(pathname)
      const filename = path.resolve(root, `.${extension ? pathname : '/index.html'}`)
      if (!filename.startsWith(`${root}${path.sep}`)) { response.writeHead(403); response.end(); return }
      const content = await readFile(filename)
      const mime = { '.js': 'application/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json', '.html': 'text/html' }[path.extname(filename)] || 'application/octet-stream'
      response.writeHead(200, { 'content-type': mime, 'cache-control': 'no-store' })
      response.end(pathname === '/sw.js' ? Buffer.concat([content, Buffer.from(`\n// test-worker-revision-${revision}`)]) : content)
    } catch { response.writeHead(500); response.end() }
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  try {
    const origin = `http://localhost:${server.address().port}`
    await page.goto(`${origin}/hoy`)
    await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
    await page.evaluate(async () => { await navigator.serviceWorker.ready })
    await page.reload()
    const original = await page.evaluate(async () => ({ url: location.href, user: localStorage.getItem('app-medica-last-user'), cacheNames: await caches.keys() }))
    await page.evaluate(async () => { await (await navigator.serviceWorker.getRegistration()).update() })
    await expect(page.getByRole('button', { name: 'Actualizar ahora' })).toHaveCount(0)
    revision = 2
    await page.evaluate(async () => { await (await navigator.serviceWorker.getRegistration()).update() })
    await expect(page.getByRole('button', { name: 'Actualizar ahora' })).toBeVisible()
    expect(await page.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration()).waiting))).toBe(true)
    await Promise.all([
      page.waitForEvent('load'),
      page.getByRole('button', { name: 'Actualizar ahora' }).click(),
    ])
    await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
    await expect.poll(() => page.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration()).waiting))).toBe(false)
    expect(await page.evaluate(() => localStorage.getItem('app-medica-last-user'))).toBe(original.user)
    expect(page.url()).toBe(original.url)
  } finally { server.closeAllConnections(); await new Promise((resolve) => server.close(resolve)) }
})

async function streamBody(stream) {
  const chunks = []
  for await (const chunk of stream) chunks.push(chunk)
  return Buffer.concat(chunks)
}

test('an old tab cannot block online use during the IndexedDB upgrade', async ({ page, context }, testInfo) => {
  await account(context, testInfo)
  const oldTab = await context.newPage()
  await oldTab.goto('/manifest.webmanifest')
  await oldTab.evaluate(() => new Promise((resolve) => {
    const request = indexedDB.open('app-medica-offline', 1)
    request.onupgradeneeded = () => { request.result.createObjectStore('keys'); request.result.createObjectStore('cache'); request.result.createObjectStore('mutations', { keyPath: 'id' }) }
    request.onsuccess = () => { window.legacyOfflineDatabase = request.result; resolve() }
  }))
  await page.goto('/hoy')
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  await expect(page.getByText('Cierra las otras pestanas de App Medica y recarga para actualizar el almacenamiento offline.')).toBeVisible()
  await oldTab.close()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  await expect(page.getByText('Cierra las otras pestanas de App Medica y recarga para actualizar el almacenamiento offline.')).not.toBeVisible()
  await expect.poll(() => page.evaluate(() => Boolean(localStorage.getItem('app-medica-last-user')))).toBe(true)
})
