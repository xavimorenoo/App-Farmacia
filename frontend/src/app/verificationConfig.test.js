import { afterEach, expect, test, vi } from 'vitest'

vi.mock('@playwright/test', () => ({ defineConfig: (config) => config }))

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules() })

async function configuration(profile) {
  vi.stubEnv('APP_MEDICA_TEST_PROFILE', profile)
  vi.stubEnv('PLAYWRIGHT_BROWSER', 'chromium')
  vi.resetModules()
  return (await import('../../playwright.config.js')).default
}

test('core filters every live integration in config without shell metacharacters', async () => {
  const config = await configuration('core')
  expect(config.grepInvert.test('OCR @live-cima')).toBe(true)
  expect(config.grepInvert.test('Assistant @local-llm')).toBe(true)
  expect(config.grepInvert.test('PostgreSQL calendar')).toBe(false)
  expect(config.use.channel).toBeUndefined()
  expect(config.projects[1].name).toBe('mobile-chromium')
})

test('full never excludes live integrations', async () => {
  expect((await configuration('full')).grepInvert).toBeUndefined()
})

test('a malformed verification profile fails instead of silently excluding tests', async () => {
  await expect(configuration('production')).rejects.toThrow('Unsupported verification profile')
})
