import { defineConfig } from '@playwright/test'

const browser = process.env.PLAYWRIGHT_BROWSER || 'msedge'
if (!['msedge', 'chromium'].includes(browser)) throw new Error('Unsupported verification browser')
const profile = process.env.APP_MEDICA_TEST_PROFILE || 'full'
if (!['full', 'core'].includes(profile)) throw new Error('Unsupported verification profile')

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/verify-environment.js',
  fullyParallel: false,
  retries: 0,
  grepInvert: profile === 'core' ? /@local-llm|@live-cima/ : undefined,
  reporter: [['list'], ['html', { open: 'never' }]],
  outputDir: process.env.PLAYWRIGHT_OUTPUT_DIR || 'test-results',
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3280',
    channel: browser === 'msedge' ? 'msedge' : undefined,
    locale: 'es-ES',
    timezoneId: 'Europe/Madrid',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: `desktop-${browser}`,
      use: { viewport: { width: 1440, height: 900 } },
    },
    {
      name: `mobile-${browser}`,
      use: {
        viewport: { width: 390, height: 844 },
        hasTouch: true,
        isMobile: true,
      },
    },
  ],
})
