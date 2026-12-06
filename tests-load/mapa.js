// k6: capas del mapa (precalculadas) y estaciones — RNF-01.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { BASE, ipFalsa, opciones } from './comun.js';

export const options = opciones('mapa');

const RUTAS = ['/mapa/provincias', '/mapa/grilla', '/mapa/grilla?formato=matriz', '/estaciones'];

export default function () {
  const ruta = RUTAS[Math.floor(Math.random() * RUTAS.length)];
  const r = http.get(`${BASE}${ruta}`, { headers: { 'X-Forwarded-For': ipFalsa() } });
  check(r, { 'estado 200': (x) => x.status === 200, 'tiene ETag': (x) => !!x.headers['Etag'] });
  sleep(Math.random() * 2);
}
