# Pruebas E2E

- `frontend/e2e/`: Playwright en modo demo, sin backend (14 pruebas; corre en la CI).
- `frontend/e2e-real/`: Playwright contra el sistema real de `docker compose` (login con Turnstile,
  vista previa de CSV, rechazo por SHA-256, predicción, Random Forest). No modifica datos; se corre a
  mano: ver `frontend/e2e-real/README.md`.
- Los flujos E2E de API (cuenta, suscripción, pago, ENSO) se ejecutan contra `docker compose`
  con `pytest tests-e2e` (pendiente; ver PROGRESO.md).
