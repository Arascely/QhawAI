// Escenarios compartidos de k6 para QhawAI (RNF-01…RNF-03).
//   humo:   1 VU durante 30 s (verificación rápida)
//   carga:  100 VUs sostenidos 5 min  → p95 < 500 ms y error < 1 %
//   estres: rampa hasta 400 VUs y bajada, para encontrar el punto de quiebre y ver la recuperación
export const ESCENARIOS = {
  humo: { executor: 'constant-vus', vus: 1, duration: '30s' },
  carga: {
    executor: 'ramping-vus',
    startVUs: 0,
    stages: [
      { duration: '1m', target: 100 },
      { duration: '5m', target: 100 },
      { duration: '30s', target: 0 },
    ],
  },
  estres: {
    executor: 'ramping-vus',
    startVUs: 0,
    stages: [
      { duration: '1m', target: 100 },
      { duration: '2m', target: 200 },
      { duration: '2m', target: 400 },
      { duration: '1m', target: 50 }, // recuperación: los errores deben volver a < 1 %
      { duration: '1m', target: 50 },
      { duration: '30s', target: 0 },
    ],
  },
};

export function opciones(nombre) {
  const escenario = __ENV.ESCENARIO || 'humo';
  return {
    scenarios: { [nombre]: ESCENARIOS[escenario] },
    thresholds: {
      http_req_failed: ['rate<0.01'],
      http_req_duration: ['p(95)<500'],
    },
    // El rate limiting por IP (60/min) haría fallar la prueba desde una sola IP: k6 debe ir
    // contra el backend con PROXIES_CONFIABLES incluyendo su IP y X-Forwarded-For variable,
    // o contra Varnish/CDN, que absorben las lecturas públicas cacheables.
  };
}

export const BASE = __ENV.BASE_URL || 'http://localhost:8000';

export function ipFalsa() {
  return `10.${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}`;
}
