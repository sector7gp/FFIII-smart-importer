import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ command }) => ({
  plugins: [react()],
  // FastAPI sirve el build: rutas de assets relativas.
  base: './',
  // public-dev solo tiene el service worker de MSW: no va al build.
  publicDir: command === 'serve' ? 'public-dev' : false,
  server: {
    // Lo usa `npm run dev:api`; con `npm run dev` responde MSW.
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    // El primer test de cada archivo es lento en una máquina ocupada, como la del CI.
    testTimeout: 15_000,
  },
}))
