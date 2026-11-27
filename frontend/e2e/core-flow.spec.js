import { expect, test } from '@playwright/test'


test('receta revisada, tratamiento y agenda responsive', { tag: '@live-cima' }, async ({ page, context }, testInfo) => {
  test.setTimeout(60_000)
  const runtimeErrors = []
  page.on('console', (message) => {
    const text = message.text()
    const expectedNetworkState = text.includes('status of 401 (Unauthorized)') || text.includes('ERR_INTERNET_DISCONNECTED')
    if (message.type() === 'error' && !expectedNetworkState) runtimeErrors.push(`console: ${text}`)
  })
  page.on('pageerror', (error) => runtimeErrors.push(`page: ${error.message}`))
  const suffix = `${testInfo.project.name}-${Date.now()}`.replace(/[^a-z0-9-]/gi, '').toLowerCase()
  await page.goto('/registro')
  await page.getByLabel('Nombre visible').fill('Prueba Visual')
  await page.getByLabel('Correo electrónico').fill(`visual-${suffix}@example.com`)
  await page.getByLabel('Contraseña', { exact: true }).fill('Clave-visual-12345')
  await page.getByRole('button', { name: 'Crear cuenta', exact: true }).click()

  await expect(page.getByRole('heading', { name: 'Guarda tus códigos de recuperación' })).toBeVisible()
  await page.getByRole('button', { name: 'He guardado los códigos' }).click()
  await expect(page).toHaveURL(/\/hoy$/)

  const navigation = testInfo.project.name.includes('mobile') ? page.locator('.mobile-nav') : page.locator('.desktop-nav')
  await navigation.getByRole('link', { name: /Tratamiento/, exact: false }).click()
  await expect(page.getByRole('heading', { name: 'Tratamientos', exact: true })).toBeVisible()
  if (testInfo.project.name.includes('mobile')) {
    for (const width of [320, 360, 390]) {
      await page.setViewportSize({ width, height: 844 })
      const invalidLabels = await page.locator('.mobile-nav small').evaluateAll((labels) => labels.map((label) => {
        const range = document.createRange()
        range.selectNodeContents(label)
        const text = range.getBoundingClientRect()
        const target = label.closest('a').getBoundingClientRect()
        return { label: label.textContent, fits: text.left >= target.left && text.right <= target.right && target.width >= 44 && target.height >= 44, textLeft: text.left, textRight: text.right, targetLeft: target.left, targetRight: target.right, targetWidth: target.width, targetHeight: target.height }
      }).filter((label) => !label.fits))
      expect(invalidLabels, `Mobile navigation labels fit their touch targets at ${width}px`).toEqual([])
      await page.screenshot({ path: testInfo.outputPath(`tratamientos-${width}.png`), fullPage: false })
    }
  }
  await page.getByRole('link', { name: 'Nuevo tratamiento', exact: true }).click()
  await expect(page).toHaveURL(/\/tratamientos\?nuevo=1$/)
  await expect(page.getByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click()
  await expect(page).toHaveURL(/\/tratamientos$/)
  await page.getByRole('link', { name: 'Escanear receta', exact: true }).click()
  await expect(page).toHaveURL(/\/recetas$/)
  if (testInfo.project.name.includes('mobile')) {
    await expect(navigation.getByRole('link', { name: 'Tratamiento', exact: true })).toHaveAttribute('aria-current', 'page')
    await expect(navigation.locator('[aria-current="page"]')).toHaveCount(1)
  }
  await page.getByRole('link', { name: 'Nuevo tratamiento manual', exact: true }).click()
  await expect(page.getByLabel('Nombre del medicamento', { exact: true })).toHaveValue('')
  await navigation.getByRole('link', { name: /Tratamiento/, exact: false }).click()
  await expect(page.getByRole('heading', { name: 'Tratamientos', exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Escanear receta', exact: true }).click()
  await page.getByRole('button', { name: 'Introducir manualmente' }).click()
  await page.getByLabel('Nombre del medicamento').fill('Medicamento de prueba')
  await page.getByLabel('Dosis', { exact: true }).fill('Pauta confirmada de prueba')
  await page.getByLabel('Instrucciones', { exact: true }).fill('Datos introducidos para la prueba visual')
  await page.getByRole('checkbox', { name: /He revisado medicamento/ }).check()
  await page.getByRole('button', { name: 'Confirmar y guardar' }).click()

  await expect(page.getByText('Receta guardada tras revisión manual')).toBeVisible()
  await page.getByRole('button', { name: 'Crear tratamiento con medicamento 1' }).click()
  await expect(page).toHaveURL(/\/tratamientos\?nuevo=1$/)
  const today = new Date().toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' })
  await page.getByLabel('Fecha de inicio').fill(today)
  await page.getByLabel('Fecha de fin').fill(today)
  await page.getByLabel('Toma 1').fill('08:00')
  await page.getByRole('button', { name: /Buscar coincidencias CIMA/ }).click()
  await page.getByRole('checkbox', { name: /He revisado las coincidencias/ }).check()
  await page.getByRole('checkbox', { name: /Confirmo el medicamento/ }).check()
  await page.getByRole('button', { name: 'Crear tratamiento' }).click()

  await expect(page.getByText('Medicamento de prueba', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Editar', exact: true }).click()
  await expect(page).toHaveURL(/\/tratamientos\?editar=.+$/)
  await expect(page.getByLabel('Nombre del medicamento', { exact: true })).toHaveValue('Medicamento de prueba')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Editar tratamiento', exact: true })).toBeVisible()
  await expect(page.getByLabel('Nombre del medicamento', { exact: true })).toHaveValue('Medicamento de prueba')
  await navigation.getByRole('link', { name: /Tratamiento/, exact: false }).click()
  await expect(page).toHaveURL(/\/tratamientos$/)
  await expect(page.getByRole('heading', { name: 'Tratamientos', exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Nuevo tratamiento', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Nuevo tratamiento', exact: true })).toBeVisible()
  await page.getByLabel('Nombre del medicamento', { exact: true }).fill('Tratamiento manual de prueba')
  await page.getByLabel('Dosis indicada', { exact: false }).fill('Datos sintéticos revisados')
  await page.getByRole('button', { name: 'Veces al día', exact: true }).click()
  await page.getByRole('button', { name: 'Aumentar tomas al día' }).click()
  await expect(page.locator('.time-input-list input')).toHaveCount(4)
  await page.getByRole('button', { name: 'Crear tratamiento', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Tratamiento manual de prueba', exact: true })).toBeVisible()
  await page.goto('/hoy')
  await expect(page.getByRole('heading', { name: 'Hoy' })).toBeVisible()
  await expect(page.getByText('Tratamientos activos')).toBeVisible()

  const hasHorizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )
  expect(hasHorizontalOverflow).toBe(false)
  await page.screenshot({ path: testInfo.outputPath('hoy.png'), fullPage: true })

  await page.goto('/calendario')
  await expect(page.getByRole('heading', { name: 'Calendario' })).toBeVisible()
  expect(await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )).toBe(false)
  const lastDose = page.locator('.dose-row').last()
  await lastDose.evaluate((element) => element.scrollIntoView({ block: 'end' }))
  const doseBox = await lastDose.boundingBox()
  const mobileNavBox = await page.locator('.mobile-nav').boundingBox()
  if (mobileNavBox) expect(doseBox.y + doseBox.height).toBeLessThanOrEqual(mobileNavBox.y + 1)
  await page.screenshot({ path: testInfo.outputPath('calendario.png'), fullPage: true })

  const routes = [
    ['/medicamentos', 'Medicamentos'],
    ['/recetas', 'Recetas'],
    ['/tratamientos', 'Tratamientos'],
    ['/proximas-tomas', 'Próximas tomas'],
    ['/asistente', 'Asistente'],
    ['/preferencias', 'Preferencias'],
    ['/mas', 'Más opciones'],
  ]
  for (const [path, heading] of routes) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
    expect(await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    )).toBe(false)
  }

  await page.goto('/asistente')
  await expect(page.getByRole('heading', { name: 'Asistente', exact: true })).toBeVisible()
  await navigation.getByRole('link', { name: 'Hoy', exact: true }).click()
  await expect(page).toHaveURL(/\/hoy$/)
  await expect(page.getByRole('heading', { name: 'Hoy', exact: true })).toBeVisible()
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0)

  await page.goto('/hoy')
  const registration = await page.evaluate(async () => {
    await navigator.serviceWorker.ready
    return Boolean(await navigator.serviceWorker.getRegistration())
  })
  expect(registration).toBe(true)

  await context.setOffline(true)
  try {
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: 'Hoy' })).toBeVisible()
    await expect(page.getByText('Datos guardados sin conexión')).toBeVisible()
  } finally {
    await context.setOffline(false)
  }
  expect(runtimeErrors).toEqual([])
})
