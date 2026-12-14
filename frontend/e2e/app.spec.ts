import { expect, test, type Page } from '@playwright/test'

// Autenticación simulada (localStorage). Cada prueba empieza con el navegador limpio.
const ADMIN = { correo: 'admin@qhawai.pe', clave: 'Admin2026' }
const USUARIO = { correo: 'usuario@qhawai.pe', clave: 'Usuario2026' } // plan Gratis
const AGRICULTOR = { correo: 'agricultor@qhawai.pe', clave: 'Agricultor2026' } // plan Agricultor Básico

// Las pruebas no dependen de internet: se bloquean las teselas de Esri y OpenStreetMap.
test.beforeEach(async ({ page }) => {
  await page.route(/arcgisonline\.com|tile\.openstreetmap\.org/, ruta => ruta.abort())
})

async function ingresar(page: Page, { correo, clave }: { correo: string; clave: string }) {
  await page.goto('/#login')
  await page.getByLabel('Correo electrónico').fill(correo)
  await page.getByLabel('Contraseña', { exact: true }).fill(clave)
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page).toHaveURL(/#inicio$/)
}

const menu = (page: Page) => page.getByRole('navigation', { name: 'Navegación principal' })

test('sin sesión, cualquier ruta redirige al login', async ({ page }) => {
  await page.goto('/#historicos')
  await expect(page).toHaveURL(/#login$/)
  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  await expect(page.getByAltText('Qhawai').first()).toBeVisible()
  await expect(page).toHaveTitle(/Qhawai/)
})

test('el login valida los campos en español', async ({ page }) => {
  await page.goto('/#login')
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByText('Ingresa tu correo.')).toBeVisible()
  await expect(page.getByText('Ingresa tu contraseña.')).toBeVisible()
  await page.getByLabel('Correo electrónico').fill('no-es-correo')
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByText('El correo no tiene un formato válido.')).toBeVisible()
  await page.getByLabel('Correo electrónico').fill(USUARIO.correo)
  await page.getByLabel('Contraseña', { exact: true }).fill('Incorrecta1')
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByText('Correo o contraseña incorrectos.')).toBeVisible()
  await page.getByRole('button', { name: '¿Olvidaste tu contraseña?' }).click()
  await expect(page.getByText(/restablezca tu contraseña/)).toBeVisible()
})

test('registro: valida y crea una cuenta de usuario', async ({ page }) => {
  await page.goto('/#registro')
  await page.getByLabel('Nombre completo').fill('Rosa Quispe')
  await page.getByLabel('Correo electrónico').fill('rosa@ejemplo.pe')
  await page.getByLabel('Contraseña', { exact: true }).fill('corta')
  await page.getByLabel('Confirmar contraseña').fill('otra')
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page.getByText('La contraseña debe tener al menos 8 caracteres.')).toBeVisible()
  await expect(page.getByText('Las contraseñas no coinciden.')).toBeVisible()
  await page.getByLabel('Contraseña', { exact: true }).fill('Lluvia2026')
  await page.getByLabel('Confirmar contraseña').fill('Lluvia2026')
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page).toHaveURL(/#inicio$/)
  await expect(menu(page).getByRole('link', { name: 'Gestión de usuarios' })).toHaveCount(0)
})

test('usuario: solo ve Inicio, Predicción, Estaciones y Datos históricos', async ({ page }) => {
  await ingresar(page, USUARIO)
  const enlaces = await menu(page).getByRole('link').allTextContents()
  expect(enlaces).toEqual(['Inicio', 'Predicción', 'Estaciones', 'Datos históricos'])
  await page.goto('/#usuarios')
  await expect(page).toHaveURL(/#inicio$/) // sin permiso → Inicio
  await page.goto('/#modelos')
  await expect(page).toHaveURL(/#inicio$/)
})

test('administrador: ve todo y el mapa colorea las 12 estaciones por probabilidad', async ({ page }) => {
  await ingresar(page, ADMIN)
  for (const s of ['Inicio', 'Predicción', 'Estaciones', 'Datos históricos', 'Modelos', 'Gestión de usuarios', 'Acerca del proyecto']) {
    await expect(menu(page).getByRole('link', { name: s })).toBeVisible()
  }
  await expect(page.locator('.side-subtitle')).toHaveText('Monitoreo de sequía · Ayacucho')
  await expect(page.locator('.course-badge')).toHaveText('IS-484 · 2026-II')
  await expect(page.locator('.demo-badge')).toHaveCount(0) // resultados reales del modelo
  await expect(page.locator('.marcador-estacion')).toHaveCount(12)
  // Enero 2026: 9 estaciones con pronóstico y 3 sin dato de diciembre 2025 (Puquio, Paucaray, Huancasancos).
  await expect(page.locator('.marcador-sinDato')).toHaveCount(3)
  await expect(page.getByRole('region', { name: 'Mapa de las estaciones de Ayacucho' })).toBeVisible()
  await expect(page.locator('.limite-departamento')).toHaveCount(1) // borde blanco del GeoJSON de Ayacucho
})

test('mapa: plan Gratis ve OpenStreetMap y el satélite bloqueado', async ({ page }) => {
  await ingresar(page, USUARIO)
  const capas = page.getByRole('group', { name: 'Capa base del mapa' })
  await expect(capas.getByRole('button', { name: 'Satélite' })).toBeDisabled()
  await expect(capas.getByRole('button', { name: 'Mapa' })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('Satélite: requiere plan de pago')).toBeVisible()
  await expect(page.locator('.leaflet-control-attribution')).toContainText('OpenStreetMap')
})

test('mapa: plan de pago ve el satélite de Esri por defecto y puede cambiar a OSM', async ({ page }) => {
  await ingresar(page, AGRICULTOR)
  const capas = page.getByRole('group', { name: 'Capa base del mapa' })
  await expect(capas.getByRole('button', { name: 'Satélite' })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.leaflet-control-attribution')).toContainText('Esri')
  await expect(page.locator('.leaflet-control-attribution')).toContainText('Maxar')
  await capas.getByRole('button', { name: 'Mapa' }).click()
  await expect(page.locator('.leaflet-control-attribution')).toContainText('OpenStreetMap')
  await expect(page.locator('.leaflet-control-attribution')).not.toContainText('Esri')
})

test('Predicción: semáforo del modelo final y aviso cuando no hay pronóstico', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.goto('/#prediccion')
  await expect(page.getByText(/Modelo: Árbol de decisión/)).toBeVisible()
  await page.getByRole('combobox', { name: /^Estación meteorológica/ }).selectOption({ label: 'Huanta (Huanta)' })
  await page.getByRole('button', { name: 'Predecir' }).click()
  await expect(page.locator('.probability')).toHaveText('98 %') // enero 2026
  await expect(page.locator('.traffic-active')).toHaveText('Alto')
  await page.getByRole('combobox', { name: /^Estación meteorológica/ }).selectOption({ label: 'Puquio (Lucanas)' })
  await page.getByRole('button', { name: 'Predecir' }).click()
  await expect(page.getByRole('heading', { name: 'Sin pronóstico' })).toBeVisible()
})

test('Datos históricos: gráficos 1993-2025 con filtros y CSV', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.goto('/#historicos')
  await page.getByRole('combobox', { name: /^Desde/ }).selectOption('1993')
  await expect(page.getByRole('img', { name: /SPI-3 de/ })).toBeVisible()
  await expect(page.getByRole('img', { name: /Probabilidad de sequía pronosticada/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: /Lluvia/ })).toHaveCount(0) // el JSON del modelo no trae precipitación
  const descarga = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar CSV' }).click()
  expect((await descarga).suggestedFilename()).toMatch(/^qhawai-.*1993-2025\.csv$/)
})

test('Modelos: 3 modelos + 2 referencias, aviso honesto y conjunto elegible', async ({ page }) => {
  await ingresar(page, ADMIN)
  await page.goto('/#modelos')
  const tabla = page.locator('tbody').first()
  await expect(tabla.locator('tr')).toHaveCount(5)
  for (const m of ['Persistencia', 'Clase mayoritaria', 'Regresión logística', 'Árbol de decisión', 'Random Forest']) await expect(tabla).toContainText(m)
  await expect(tabla).not.toContainText('MLP')
  await expect(tabla.locator('tr', { hasText: 'Árbol de decisión' })).toContainText('Final')
  await expect(page.locator('.nota-honesta')).toContainText('Regresión logística no supera a la persistencia en F1')
  await page.getByRole('combobox', { name: /^Conjunto/ }).selectOption('entrenamiento')
  await expect(tabla.locator('tr', { hasText: 'Árbol de decisión' })).toContainText('0,66')
  await expect(page.getByRole('heading', { name: /Matriz de confusión/ })).toBeVisible()
})

test('Gestión de usuarios: crear y restablecer contraseña', async ({ page }) => {
  await ingresar(page, ADMIN)
  await page.goto('/#usuarios')
  const form = page.locator('form', { hasText: 'Nuevo usuario' })
  await form.getByLabel('Nombre completo').fill('Juan Huamán')
  await form.getByLabel('Correo electrónico').fill('juan@ejemplo.pe')
  await form.getByLabel('Contraseña inicial').fill('Campo2026')
  await form.getByRole('button', { name: 'Crear usuario' }).click()
  await expect(page.getByText('Usuario juan@ejemplo.pe creado.')).toBeVisible()
  const fila = page.locator('tr', { hasText: 'juan@ejemplo.pe' })
  await fila.getByRole('button', { name: 'Restablecer clave' }).click()
  await expect(page.getByText(/Contraseña temporal de juan@ejemplo.pe: Qhawai\d{4}/)).toBeVisible()
  await fila.getByRole('combobox', { name: /^Plan de/ }).selectOption('agri_pro')
  await expect(fila.getByRole('combobox', { name: /^Plan de/ })).toHaveValue('agri_pro')
})

test('menú de usuario: Mi perfil y Cerrar sesión', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.getByRole('button', { name: /Menú de/ }).click()
  await page.getByRole('menuitem', { name: 'Mi perfil' }).click()
  await expect(page.getByRole('heading', { name: 'Mi perfil' })).toBeVisible()
  await expect(page.getByText('Plan Gratis')).toBeVisible()
  await page.getByRole('button', { name: /Menú de/ }).click()
  await page.getByRole('menuitem', { name: 'Cerrar sesión' }).click()
  await expect(page).toHaveURL(/#login$/)
  await page.goto('/#inicio')
  await expect(page).toHaveURL(/#login$/)
})

test('la barra lateral se colapsa y deja solo los íconos', async ({ page }) => {
  await ingresar(page, ADMIN)
  await page.getByRole('button', { name: 'Colapsar menú' }).click()
  await expect(page.locator('.app-shell')).toHaveClass(/rail-collapsed/)
  await expect(page.locator('.sidebar .nav-link span').first()).toBeHidden()
})

test('en celular la barra lateral es un menú hamburguesa', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await ingresar(page, USUARIO)
  await expect(page.locator('.sidebar')).toBeHidden()
  await page.getByRole('button', { name: 'Abrir menú' }).click()
  await page.locator('#mobile-nav').getByRole('link', { name: 'Estaciones' }).click()
  await expect(page.getByRole('heading', { name: 'Estaciones SENAMHI' })).toBeVisible()
  await expect(page.locator('#mobile-nav')).toBeHidden()
})
