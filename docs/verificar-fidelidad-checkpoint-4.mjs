import { chromium } from '../frontend/node_modules/playwright/index.mjs'
import { readFile, writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import path from 'node:path'

const output = path.resolve('docs/assets/checkpoint-4/implementation')
const audit = JSON.parse(await readFile(path.join(output, 'measurements.json'), 'utf8'))
const tokensCss = await readFile('frontend/src/shared/ui/tokens.css', 'utf8')
const tokens = Object.fromEntries([...tokensCss.matchAll(/--([\w-]+):\s*(#[\da-f]{6});/gi)].map(match => [match[1], match[2]]))
const prototypeUrl = pathToFileURL(path.resolve('docs/propuesta-visual-checkpoint-4.html')).href
const routes = ['hoy', 'medicamentos', 'recetas', 'tratamientos', 'tratamiento', 'calendario', 'proximas-tomas', 'asistente', 'preferencias', 'mas', 'login', 'registro', 'recuperar']
const copyComparison = []
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage({ locale: 'es-ES' })
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 })
    for (const route of routes) {
      await page.goto(`${prototypeUrl}#${route}`)
      if (route === 'recetas') await page.getByRole('button', { name: 'Introducir manualmente', exact: true }).click()
      const reference = await page.evaluate(() => {
        const copy = [...document.querySelectorAll('h1, h2, h3, p, button, nav a, label')].filter(element => {
          const rect = element.getBoundingClientRect()
          return rect.width > 1 && rect.height > 1 && rect.top < innerHeight && rect.bottom > 0 && getComputedStyle(element).visibility !== 'hidden'
        }).map(element => element.innerText.trim()).filter(Boolean)
        return { heading: document.querySelector('h1').innerText, copy }
      })
      const state = route === 'tratamiento' ? 'tratamiento-formulario' : route === 'recetas' ? 'recetas-manual' : route
      const implementation = audit.measurements.find(item => item.width === width && item.state === state)
      if (!implementation || implementation.title !== reference.heading) throw new Error(`Titulo divergente: ${state} a ${width}px`)
      const approved = [...new Set(reference.copy)]
      const actual = [...new Set(implementation.aboveFoldCopy)]
      copyComparison.push({ route, width, heading: reference.heading, onlyInReference: approved.filter(text => !actual.includes(text)), onlyInImplementation: actual.filter(text => !approved.includes(text)) })
    }
  }
} finally {
  await browser.close()
}

function luminance(hex) {
  const values = hex.replace('#', '').match(/.{2}/g).map(value => parseInt(value, 16) / 255).map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
  return values[0] * 0.2126 + values[1] * 0.7152 + values[2] * 0.0722
}
const pairs = [
  ['Texto / fondo', tokens.navy, tokens.canvas, 4.5], ['Secundario / fondo', tokens['gray-500'], tokens.canvas, 4.5],
  ['Secundario / blanco', tokens['gray-500'], tokens.white, 4.5], ['Enlace / blanco', tokens.teal, tokens.white, 4.5],
  ['Enlace / fondo', tokens.teal, tokens.canvas, 4.5], ['Boton primario', tokens.white, tokens.teal, 4.5],
  ['Tomada', tokens.green, tokens['green-pale'], 4.5], ['Pendiente', tokens.amber, tokens['amber-pale'], 4.5],
  ['Atrasada', tokens.red, tokens['red-pale'], 4.5], ['Borde de campo / blanco', tokens['gray-300'], tokens.white, 3],
]
const contrast = pairs.map(([name, foreground, background, minimum]) => {
  const a = luminance(foreground), b = luminance(background)
  const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
  return { name, foreground, background, ratio: Number(ratio.toFixed(2)), minimum, passed: ratio >= minimum }
})
await writeFile(path.join(output, 'fidelity-copy-and-contrast.json'), JSON.stringify({ auditedAt: new Date().toISOString(), copyComparison, contrast }, null, 2))
if (contrast.some(pair => !pair.passed)) throw new Error('Contraste insuficiente en un par de tokens')
console.log(`${copyComparison.length} comparaciones de texto y ${contrast.length} pares de contraste verificados. Revisar diferencias de contenido en el informe.`)
