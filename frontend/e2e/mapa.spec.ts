import { expect, test } from '@playwright/test';

// La interfaz usa datos de demostración (sin API) hasta conectar cada sección con el backend.

test('Inicio: encabezado, 12 estaciones en el mapa coloreadas por estado', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.header-project')).toHaveText('Predicción de Sequía – Ayacucho');
  await expect(page.locator('.course-badge')).toContainText('IS-484');
  const nav = page.getByRole('navigation', { name: 'Navegación principal' });
  for (const seccion of ['Inicio', 'Predicción', 'Estaciones', 'Modelos', 'Datos históricos', 'Acerca del proyecto']) {
    await expect(nav.getByRole('link', { name: seccion })).toBeVisible();
  }

  const pines = page.locator('.map-pin');
  await expect(pines).toHaveCount(12);
  const enRiesgo = page.locator('.map-pin.map-pin-risk');
  await expect(enRiesgo).toHaveCount(4);
  // Los pines en riesgo y los normales se pintan con colores distintos.
  const color = (l: typeof pines) => l.first().locator('i').evaluate((e) => getComputedStyle(e).backgroundColor);
  expect(await color(enRiesgo)).not.toBe(await color(page.locator('.map-pin:not(.map-pin-risk)')));

  await page.getByRole('button', { name: 'Puquio: sequía probable' }).click();
  await expect(page.locator('.map-popup')).toContainText('Puquio');
});

test('la barra lateral se colapsa y deja solo los íconos', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Colapsar menú' }).click();
  await expect(page.locator('.app-shell')).toHaveClass(/rail-collapsed/);
  await expect(page.locator('.sidebar .nav-link span').first()).toBeHidden();
  await page.getByRole('button', { name: 'Expandir menú' }).click();
  await expect(page.locator('.app-shell')).not.toHaveClass(/rail-collapsed/);
});

test('Predicción: muestra la probabilidad con semáforo', async ({ page }) => {
  await page.goto('/#prediccion');
  await page.getByRole('combobox', { name: /^Estación meteorológica/ }).selectOption({ label: 'Puquio' });
  await page.getByRole('combobox', { name: /^Modelo/ }).selectOption({ label: 'Regresión logística' });
  await page.getByRole('button', { name: 'Predecir' }).click();
  await expect(page.locator('.probability')).toHaveText(/\d+%/);
  await expect(page.locator('.traffic-active')).toHaveCount(1);
});

test('Datos históricos: descarga el CSV', async ({ page }) => {
  await page.goto('/#historicos');
  const descarga = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Descargar CSV' }).click();
  expect((await descarga).suggestedFilename()).toMatch(/\.csv$/);
});

test('en celular el menú se abre con el botón ☰', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.locator('#mobile-nav')).toBeHidden();
  await page.getByRole('button', { name: 'Abrir menú' }).click();
  await page.locator('#mobile-nav').getByRole('link', { name: 'Modelos' }).click();
  await expect(page.getByRole('heading', { name: 'Modelos de predicción' })).toBeVisible();
});
