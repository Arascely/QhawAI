import { defineConfig, devices } from '@playwright/test'

// Las pruebas E2E corren contra el build de producción (vite preview en el puerto 4173), así no
// chocan con un `npm run dev` abierto y prueban exactamente lo que se publica.
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: 'http://localhost:4173', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    // Modo demo: las E2E no dependen del backend (auth simulada y resultados del notebook).
    command: 'npm run build && npm run preview -- --strictPort',
    env: { VITE_MODO: 'demo' },
    url: 'http://localhost:4173',
    reuseExistingServer: false,
    timeout: 120_000,
  },
})
