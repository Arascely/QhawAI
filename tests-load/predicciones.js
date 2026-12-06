// k6: GET /predicciones (y la versión con fecha) — RNF-01…RNF-03.
// Uso: k6 run -e BASE_URL=http://localhost:8000 -e ESCENARIO=carga tests-load/predicciones.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { BASE, ipFalsa, opciones } from './comun.js';

export const options = opciones('predicciones');

export function setup() {
  const r = http.get(`${BASE}/predicciones`);
  return { fecha: r.status === 200 ? r.json('fecha_objetivo') : null };
}

export default function (datos) {
  const cabeceras = { headers: { 'X-Forwarded-For': ipFalsa() } };
  const url = Math.random() < 0.5 || !datos.fecha ? `${BASE}/predicciones` : `${BASE}/predicciones?fecha=${datos.fecha}`;
  const r = http.get(url, cabeceras);
  check(r, {
    'estado 200': (x) => x.status === 200,
    'trae predicciones': (x) => x.status !== 200 || Array.isArray(x.json('predicciones')),
    'cacheable por CDN': (x) => (x.headers['Cache-Control'] || '').startsWith('public'),
  });
  sleep(Math.random() * 2);
}
