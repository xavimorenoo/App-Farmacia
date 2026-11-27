import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, test } from 'vitest'

const sourceRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

describe('frontend architecture', () => {
  test('keeps application, features and shared code as the top-level layers', () => {
    for (const directory of ['app', 'features', 'shared']) {
      expect(fs.existsSync(path.join(sourceRoot, directory))).toBe(true)
    }
    for (const legacyDirectory of ['api', 'auth', 'components', 'hooks', 'layout', 'offline', 'pages', 'pwa']) {
      expect(sourceFiles(path.join(sourceRoot, legacyDirectory))).toHaveLength(0)
    }
  })

  test('does not let shared modules depend on app or feature modules', () => {
    for (const file of sourceFiles(path.join(sourceRoot, 'shared'))) {
      const contents = fs.readFileSync(file, 'utf8')
      expect(contents, file).not.toMatch(/from\s+['"][^'"]*(?:features|app)\//)
    }
  })
})

function sourceFiles(directory) {
  if (!fs.existsSync(directory)) return []
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const target = path.join(directory, entry.name)
    if (entry.isDirectory()) return sourceFiles(target)
    return /\.(?:js|jsx)$/.test(entry.name) ? [target] : []
  })
}
