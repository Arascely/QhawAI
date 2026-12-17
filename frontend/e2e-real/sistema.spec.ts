// E2E contra el sistema real (docker compose). Nada se guarda: la carga de CSV solo llega a la
// vista previa, y el archivo repetido es uno que ya está cargado.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

const API = process.env.E2E_API ?? 'http://localhost:8000'
const ADMIN = { correo: process.env.E2E_ADMIN_EMAIL ?? '', clave: process.env.E2E_ADMIN_CLAVE ?? '' }
const PRO = { correo: process.env.E2E_PRO_EMAIL ?? '', clave: process.env.E2E_PRO_CLAVE ?? '' }
// CSV real del SENAMHI (WAYLLAPAMPA, febrero 2026), ya cargado en la base.
const CSV_CARGADO = fileURLToPath(new URL('../../backend/tests/fixtures/senamhi_wayllapampa_2026-02.csv', import.meta.url))

test.beforeEach(async ({ page }) => {
  // Sin depender de las teselas del mapa.
  await page.route(/arcgisonline\.com|tile\.openstreetmap\.org/, ruta => ruta.abort())
})

async function ingresar(page: Page, { correo, clave }: { correo: string; clave: string }) {
  await page.goto('/#login')
  await page.getByLabel('Correo electrónico').fill(correo)
  await page.getByLabel('Contraseña', { exact: true }).fill(clave)
  const boton = page.getByRole('button', { name: 'Ingresar' })
  await expect(boton, 'el widget de Turnstile no entregó token').toBeEnabled({ timeout: 20_000 })
  await boton.click()
  const error = page.locator('.auth-form .aviso-error')
  await Promise.race([page.waitForURL(/#inicio$/, { timeout: 15_000 }), error.first().waitFor({ timeout: 15_000 })])
  if (!/#inicio$/.test(page.url())) {
    const texto = await error.first().innerText()
    throw new Error(
      /persona/i.test(texto)
        ? 'El backend rechazó el token de Turnstile: pon TURNSTILE_SECRETO=1x0000000000000000000000000000000AA en .env y reinicia el backend.'
        : `No se pudo iniciar sesión: ${texto}`,
    )
  }
}

test.describe('API pública', () => {
  test('las predicciones del modelo estándar son públicas y cacheables', async ({ request }) => {
    const r = await request.get(`${API}/predicciones`)
    expect(r.status()).toBe(200)
    expect(r.headers()['cache-control']).toMatch(/^public/)
    const cuerpo = await r.json()
    expect(cuerpo.predicciones.length).toBeGreaterThan(0)
    expect(cuerpo.algoritmo).toBe('Árbol de decisión')
  })

  test('el Random Forest exige plan de pago', async ({ request }) => {
    const r = await request.get(`${API}/predicciones?ranura=mejor`)
    expect(r.status()).toBe(403)
    expect((await r.json()).type).toContain('plan-insuficiente')
  })
})

test.describe('Owner', () => {
  test.skip(!ADMIN.correo || !ADMIN.clave, 'faltan E2E_ADMIN_EMAIL / E2E_ADMIN_CLAVE')

  test('login con Turnstile y resumen de Inicio', async ({ page }) => {
    await ingresar(page, ADMIN)
    await expect(page.getByText('Modelo en uso')).toBeVisible()
    await expect(page.getByText('Estaciones en riesgo')).toBeVisible()
  })

  test('carga de CSV: vista previa sin guardar y rechazo del archivo repetido', async ({ page }) => {
    await ingresar(page, ADMIN)
    await page.goto('/#carga')
    await expect(page.getByRole('heading', { name: 'Carga de datos' })).toBeVisible()

    // 1) Archivo ya cargado → la vista previa lo marca como duplicado y no deja confirmar.
    await page.locator('input[type="file"]').setInputFiles(CSV_CARGADO)
    await expect(page.getByText('Este archivo ya fue cargado (mismo SHA-256).')).toBeVisible()
    await expect(page.getByRole('cell', { name: /WAYLLAPAMPA/i })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Confirmar carga' })).toBeDisabled()

    // 2) Mismo contenido con un byte distinto → SHA-256 nuevo: resumen sin aviso de duplicado.
    const contenido = readFileSync(CSV_CARGADO)
    await page.getByRole('button', { name: 'Cancelar' }).click()
    await page.locator('input[type="file"]').setInputFiles({
      name: 'wayllapampa-e2e.csv', mimeType: 'text/csv', buffer: Buffer.concat([contenido, Buffer.from('\n')]),
    })
    await expect(page.getByRole('row', { name: /Días con lluvia válida/ })).toBeVisible()
    await expect(page.getByText('Este archivo ya fue cargado (mismo SHA-256).')).toHaveCount(0)
    // No se confirma: la base queda igual.
    await page.getByRole('button', { name: 'Cancelar' }).click()
    await expect(page.getByRole('button', { name: 'Confirmar carga' })).toHaveCount(0)
  })

  test('predicción de una estación', async ({ page }) => {
    await ingresar(page, ADMIN)
    await page.goto('/#prediccion')
    await page.getByRole('button', { name: /predecir/i }).click()
    const resultado = page.locator('.result-panel')
    await expect(resultado).toContainText('PROBABILIDAD DE SEQUÍA', { ignoreCase: true })
    await expect(resultado).toContainText(/\d+ %/)
    await expect(resultado).toContainText('Árbol de decisión')
  })
})

test.describe('Agricultor Pro', () => {
  test.skip(!PRO.correo || !PRO.clave, 'faltan E2E_PRO_EMAIL / E2E_PRO_CLAVE')

  test('cambia al Random Forest', async ({ page }) => {
    await ingresar(page, PRO)
    const rf = page.getByRole('button', { name: 'Random Forest' }).first()
    await expect(rf).toBeEnabled()
    await rf.click()
    await expect(page.locator('.metric').nth(3)).toContainText('Random Forest')
    await expect(page.locator('.metric').nth(3)).toContainText('umbral 70 %')
  })
})
