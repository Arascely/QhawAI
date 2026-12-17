import { readFileSync } from 'node:fs'
import { defineConfig, devices } from '@playwright/test'

// E2E contra el sistema REAL (backend de docker compose en localhost:8000). No modifica datos.
// Uso (desde frontend/):  npx playwright test -c playwright.real.config.ts
// Requisitos (ver e2e-real/README.md):
//   - `docker compose --profile prod up -d` corriendo.
//   - Backend con la secret key de PRUEBA de Turnstile (TURNSTILE_SECRETO=1x0000000000000000000000000000000AA)
//     o sin Turnstile. Con la clave real, el navegador automático no puede iniciar sesión.
//   - Credenciales: E2E_ADMIN_EMAIL / E2E_ADMIN_CLAVE (si faltan, se leen ADMIN_EMAIL / ADMIN_PASSWORD
//     del .env principal) y, opcional, E2E_PRO_EMAIL / E2E_PRO_CLAVE (cuenta Agricultor Pro).

function leerEnvPrincipal(): Record<string, string> {
  try {
    return Object.fromEntries(
      readFileSync(new URL('../.env', import.meta.url), 'utf8')
        .split(/\r?\n/)
        .filter(linea => /^[A-Z_]+=/.test(linea))
        .map(linea => [linea.slice(0, linea.indexOf('=')), linea.slice(linea.indexOf('=') + 1).trim()]),
    )
  } catch {
    return {}
  }
}

const envPrincipal = leerEnvPrincipal()
process.env.E2E_ADMIN_EMAIL ??= envPrincipal.ADMIN_EMAIL
process.env.E2E_ADMIN_CLAVE ??= envPrincipal.ADMIN_PASSWORD

const PUERTO = 4174
export const API = process.env.E2E_API ?? 'http://localhost:8000'

export default defineConfig({
  testDir: './e2e-real',
  timeout: 60_000,
  workers: 1, // en serie: no dispara el límite de intentos de login
  reporter: [['list'], ['html', { outputFolder: 'playwright-report-real', open: 'never' }]],
  use: { baseURL: `http://localhost:${PUERTO}`, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    // Vite en modo API: las rutas de la API van por proxy al backend real.
    command: `npx vite --port ${PUERTO} --strictPort`,
    env: {
      VITE_MODO: 'api',
      VITE_PROXY_API: API,
      // Site key de PRUEBA de Cloudflare: el widget siempre pasa (con la secret de prueba en el backend).
      VITE_TURNSTILE_SITE_KEY: '1x00000000000000000000AA',
    },
    url: `http://localhost:${PUERTO}`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
})
