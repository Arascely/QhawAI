import { expect, test, type Page } from '@playwright/test'

// Autenticación simulada (localStorage). Cada prueba empieza con el navegador limpio.
const ADMIN = { correo: 'admin@qhawai.pe', clave: 'Admin2026' }
const USUARIO = { correo: 'usuario@qhawai.pe', clave: 'Usuario2026' }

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

test('administrador: ve todo y el mapa colorea las 12 estaciones', async ({ page }) => {
  await ingresar(page, ADMIN)
  for (const s of ['Inicio', 'Predicción', 'Estaciones', 'Datos históricos', 'Modelos', 'Gestión de usuarios', 'Acerca del proyecto']) {
    await expect(menu(page).getByRole('link', { name: s })).toBeVisible()
  }
  await expect(page.locator('.side-subtitle')).toHaveText('Monitoreo de sequía · Ayacucho')
  await expect(page.locator('.course-badge')).toHaveText('IS-484 · 2026-II')
  await expect(page.locator('.demo-badge')).toHaveText('Datos de demostración')
  await expect(page.locator('.map-pin')).toHaveCount(12)
  const riesgo = await page.locator('.map-pin-risk').count()
  expect(riesgo).toBeGreaterThan(0)
  expect(riesgo).toBeLessThan(12)
})

test('Predicción muestra la probabilidad con semáforo y compara modelos', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.goto('/#prediccion')
  await page.getByRole('combobox', { name: /^Estación meteorológica/ }).selectOption({ label: 'Puquio (Lucanas)' })
  await page.getByRole('combobox', { name: /^Modelo/ }).selectOption({ label: 'Regresión logística' })
  await page.getByRole('button', { name: 'Predecir' }).click()
  await expect(page.locator('.probability')).toHaveText(/\d+ %/)
  await expect(page.locator('.traffic-active')).toHaveCount(1)
  await expect(page.getByRole('heading', { name: 'Comparar modelos' })).toBeVisible()
})

test('Datos históricos: gráficos 1993-2025 con filtros y CSV', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.goto('/#historicos')
  await page.getByRole('combobox', { name: /^Desde/ }).selectOption('1993')
  await expect(page.getByRole('img', { name: /Lluvia mensual/ })).toBeVisible()
  await expect(page.getByRole('img', { name: /SPI-3 de/ })).toBeVisible()
  const descarga = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar CSV' }).click()
  expect((await descarga).suggestedFilename()).toMatch(/^qhawai-.*1993-2025\.csv$/)
})

test('Modelos: tabla con la línea base y aviso honesto', async ({ page }) => {
  await ingresar(page, ADMIN)
  await page.goto('/#modelos')
  await expect(page.locator('tbody tr').first()).toContainText('Persistencia')
  for (const m of ['Regresión logística', 'Árbol de decisión', 'Red neuronal MLP', 'Random Forest']) await expect(page.locator('tbody').first()).toContainText(m)
  await expect(page.locator('.nota-honesta')).toContainText('Árbol de decisión no supera a la persistencia')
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
})

test('menú de usuario: Mi perfil y Cerrar sesión', async ({ page }) => {
  await ingresar(page, USUARIO)
  await page.getByRole('button', { name: /Menú de/ }).click()
  await page.getByRole('menuitem', { name: 'Mi perfil' }).click()
  await expect(page.getByRole('heading', { name: 'Mi perfil' })).toBeVisible()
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
