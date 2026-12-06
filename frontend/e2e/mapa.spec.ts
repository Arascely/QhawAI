import { expect, test } from '@playwright/test';
import { estaciones, grilla, provincias } from './datos';

const API_REAL = !!process.env.E2E_API_REAL;

test.beforeEach(async ({ page }) => {
  // Sin red externa: los mosaicos de OpenStreetMap no son necesarios para la prueba.
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  if (API_REAL) return;
  await page.route('**/auth/refresh', (r) => r.fulfill({ status: 401, json: { title: 'sin sesión' } }));
  await page.route('**/mapa/grilla', (r) => r.fulfill({ json: grilla }));
  await page.route('**/mapa/provincias', (r) => r.fulfill({ json: provincias }));
  await page.route('**/estaciones', (r) => r.fulfill({ json: estaciones }));
});

test('abre el mapa de Ayacucho y pinta el riesgo con colores', async ({ page }) => {
  await page.goto('/');
  const mapa = page.getByTestId('mapa');
  await expect(mapa).toHaveAttribute('data-modo', 'calor');

  const celdas = page.locator('.leaflet-overlay-pane path.leaflet-interactive');
  await expect(celdas.first()).toBeVisible();
  const rellenos = await celdas.evaluateAll((ps) => ps.map((p) => p.getAttribute('fill')));
  if (!API_REAL) {
    // 4 celdas + 1 estación; riesgo 0.7 → rojo de alerta, 0.1 → amarillo claro.
    expect(rellenos).toContain('rgb(227, 26, 28)');
    expect(rellenos.some((c) => c?.startsWith('rgb(255, 2'))).toBeTruthy();
  }
  expect(new Set(rellenos).size).toBeGreaterThan(1); // hay más de un color

  // Leyendas de riesgo y de confianza visibles.
  await expect(page.getByText('Riesgo de sequía (mes t+1)')).toBeVisible();
  await expect(page.getByText('Confianza', { exact: true })).toBeVisible();
  await expect(page.getByTestId('gradiente-riesgo')).toBeVisible();
});

test('cambia entre mapa de calor y coroplético', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: /Coroplético/ }).click();
  await expect(page.getByTestId('mapa')).toHaveAttribute('data-modo', 'coropletico');
  const zonas = page.locator('.leaflet-overlay-pane path.leaflet-interactive[stroke="#555"]');
  await expect(zonas.first()).toBeVisible();
  if (!API_REAL) {
    await expect(zonas).toHaveCount(2);
    await expect(page.getByText(/Ajuste El Niño ×1.15/)).toBeVisible();
  }
  await page.getByRole('button', { name: 'Mapa de calor' }).click();
  await expect(page.getByTestId('mapa')).toHaveAttribute('data-modo', 'calor');
});
