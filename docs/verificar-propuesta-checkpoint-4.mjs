import { chromium } from '../frontend/node_modules/playwright/index.mjs'
import { mkdir, writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import path from 'node:path'

// This is a design prototype, not the production app or an end-to-end medical test.
const output = path.resolve('docs/assets/checkpoint-4/proposal')
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'es-ES' })
const errors = []
page.on('pageerror', error => errors.push(error.message))
const url = pathToFileURL(path.resolve('docs/propuesta-visual-checkpoint-4.html')).href
const measurements = []
const routes = ['hoy', 'medicamentos', 'recetas', 'tratamientos', 'tratamiento', 'calendario', 'proximas-tomas', 'asistente', 'preferencias', 'mas', 'login', 'registro', 'recuperar']
try {
  for (const width of [1440,1280,1024,768,430,390,360]) {
    await page.setViewportSize({ width, height: width > 900 ? 900 : 844 })
    for (const route of routes) {
      await page.goto(`${url}#${route}`, { waitUntil: 'load' })
      await page.locator('h1').waitFor()
      if (route === 'recetas') await page.getByRole('button', { name: 'Introducir manualmente', exact: true }).click()
      await page.evaluate(() => window.scrollTo(0,0))
      const metrics = await page.evaluate(() => {
        const controls = [...document.querySelectorAll('button, a, input, textarea, select')].filter(el=>{const rect=el.getBoundingClientRect();return rect.width>0&&rect.height>0&&getComputedStyle(el).visibility!=='hidden'&&!el.classList.contains('sr')}).map(el=>{const target=el.type==='checkbox'?el.closest('label'):el;const rect=target.getBoundingClientRect();return {name:el.getAttribute('aria-label')||el.textContent.trim().slice(0,60)||el.type,width:Math.round(rect.width),height:Math.round(rect.height),fontSize:getComputedStyle(el).fontSize}})
        return {scrollWidth:document.documentElement.scrollWidth,viewport:innerWidth,controlsBelow44:controls.filter(el=>el.width<44||el.height<44),missingImages:[...document.images].filter(el=>!el.complete||el.naturalWidth===0).map(el=>el.src)}
      })
      measurements.push({ route,width,...metrics })
      if (width===1440||width===390) {
        await page.screenshot({ path:path.join(output,`${route}-${width}.png`),fullPage:true,animations:'disabled' })
        await page.screenshot({ path:path.join(output,`${route}-${width}-viewport.png`),animations:'disabled' })
      }
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
      const lastAction = await page.evaluate(() => {
        const controls = [...document.querySelectorAll('main button, main a, main input, main textarea, main select')].filter(element => element.getBoundingClientRect().height > 0)
        const last = controls.at(-1)
        const nav = document.querySelector('.bottom-nav')?.getBoundingClientRect()
        const limit = nav?.height ? nav.top : innerHeight
        return { name: last?.textContent.trim() || last?.type || null, bottom: last?.getBoundingClientRect().bottom ?? 0, limit }
      })
      Object.assign(measurements.at(-1), { lastAction, lastActionObscured: lastAction.bottom > lastAction.limit })
      if (width===390 && ['tratamiento','recetas','asistente','preferencias'].includes(route)) {
        await page.screenshot({ path:path.join(output,`${route}-${width}-bottom.png`),animations:'disabled' })
      }
      console.log(`${width} ${route}: overflow=${metrics.scrollWidth>width} controles<44=${metrics.controlsBelow44.length} imagenes-ausentes=${metrics.missingImages.length}`)
    }
  }
  await page.goto(`${url}#tratamiento`)
  for (const [name,label] of [['daily','Veces al dia'],['interval','Cada X horas']]) {
    await page.locator(`[data-mode="${name}"]`).click()
    if (!(await page.locator(`[data-mode="${name}"]`).getAttribute('aria-pressed') === 'true')) throw new Error(`Modo no seleccionado: ${label}`)
  }
  await page.goto(`${url}#hoy`)
  await page.keyboard.press('Tab')
  const focus = await page.evaluate(()=>({ tag:document.activeElement.tagName, label:document.activeElement.textContent.trim(), outline:getComputedStyle(document.activeElement).outlineStyle }))
  await writeFile(path.join(output,'measurements.json'),JSON.stringify({widths:[1440,1280,1024,768,430,390,360],measurements,errors,keyboardFocus:focus},null,2))
  console.log(`Propuesta revisada: ${measurements.length} combinaciones, ${errors.length} errores runtime.`)
  const invalid = measurements.filter(item => item.scrollWidth > item.width || item.controlsBelow44.length || item.missingImages.length || item.lastActionObscured)
  if (invalid.length || errors.length) throw new Error(`Propuesta con ${invalid.length} estados invalidos y ${errors.length} errores runtime`)
} finally {
  await browser.close()
}
