import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      strategies: 'injectManifest',
      srcDir: 'src',
      filename: 'sw.js',
      registerType: 'prompt',
      injectRegister: null,
      injectManifest: {
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
      },
      manifest: {
        id: '/',
        name: 'App Médica',
        short_name: 'App Médica',
        description: 'Gestión privada de tratamientos, tomas e información oficial CIMA/AEMPS.',
        lang: 'es',
        start_url: '/hoy',
        scope: '/',
        display: 'standalone',
        background_color: '#f5f8fa',
        theme_color: '#087f8c',
        icons: [
          { src: '/pwa-64x64.png', sizes: '64x64', type: 'image/png' },
          { src: '/pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: '/pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          { src: '/maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
        shortcuts: [
          { name: 'Hoy', short_name: 'Hoy', url: '/hoy', icons: [{ src: '/pwa-192x192.png', sizes: '192x192' }] },
          { name: 'Escanear receta', short_name: 'Escanear', url: '/recetas?mode=camera' },
          { name: 'Buscar medicamento', short_name: 'Buscar', url: '/medicamentos' },
        ],
      },
      devOptions: { enabled: true, type: 'module' },
    }),
  ],
  server: {
    proxy: {
      '/api': 'http://localhost:8001',
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.js',
    include: ['src/**/*.{test,spec}.{js,jsx}'],
  },
})
