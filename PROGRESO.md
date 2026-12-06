# PROGRESO — QhawAI

Última actualización: 2026-12-06 · Rama de trabajo: `feat/implementacion-base`

## Bloques

| # | Bloque | Estado |
|---|---|---|
| 0 | Especificaciones (`specs/`) | ✅ |
| 1 | Monorepo, docker-compose, `.env.example` | ✅ |
| 2 | Migraciones Alembic + seed | ✅ |
| 3 | Auth + RBAC | ✅ |
| 4 | Predicciones, ajuste El Niño, mapa (GeoJSON + IDW) con caché | ✅ |
| 5 | ml-service con modelo de ejemplo y verificación SHA-256 | ✅ |
| 6 | Suscripciones + FakePago | ✅ |
| 7 | GitHub Actions + k6 | ✅ |
| 8 | Frontend esqueleto + Playwright | ⏳ |

## Siguiente paso exacto

Bloque 8: `frontend/` con Vite + React + TypeScript + Leaflet: login/registro, mapa de Ayacucho
(heatmap ↔ coroplético, leyendas de riesgo y confianza), página de planes, panel owner básico,
y una prueba E2E con Playwright (abrir el mapa y ver colores).

## Hecho (detalle)

- **Bloque 1:** monorepo, `docker-compose.yml` (postgis, redis, migrador, backend, worker,
  ml-estandar, ml-mejor; varnish y cloudflared por perfil), Dockerfiles multi-stage sin root,
  lockfiles con hashes, `.env.example`.
- **Paquete compartido** `shared/qhawai_features` (52 pruebas, 99 %): agregación por días válidos,
  `CalculadorSPI` (gamma MLE), features canónicas, pipeline para el notebook.
- **Bloque 2:** 28 tablas en `tablas.py`, migración `0001`, seed idempotente (`qhawai seed`):
  planes, geografía provisional (Voronoi), grilla, 12 estaciones provisionales, owner desde
  `ADMIN_EMAIL`/`ADMIN_PASSWORD` (`qhawai crear-owner`). Cargador oficial `db/geo/cargar_limites.sh`.

- **Bloque 3:** `ServicioAuth` (registro, verificación simulada, login con límite, refresh rotado
  con detección de reuso, API keys), `requiere(scopes)`/`publica`, `/auth/*`, `/cuenta*`,
  rate limiting GCRA (memoria y Redis/Lua), problem+json, cabeceras de seguridad.
  91 pruebas backend en verde (9 de integración se omiten sin Docker).

- **Bloque 4:** dominio (AjusteENSO, niveles, IDW, confianza), pipeline CSV → SPI → predicciones
  (2 ranuras) → mapa precalculado, ENSO sin reentrenar, consultas con caché Redis + ETag,
  rutas públicas/privadas/admin, códigos reales de las 12 estaciones. 155 pruebas en verde.

- **Bloque 5:** ml-service con verificación SHA-256 previa a `joblib.load`, validación de JSON y de
  la versión de scikit-learn, carga atómica, 2 modelos de ejemplo (árbol, logística) y en el
  backend registro/activación por ranura, estado de sincronización y métricas. Contrato
  backend ↔ ml-service probado con los modelos reales de ejemplo.

- **Bloque 6:** suscripciones (máquina de estados, una pendiente/activa por usuario, cambio de
  zonas, renovación, cambio de plan sin prorrateo), FakePago con webhook HMAC-SHA256 idempotente
  (FOR UPDATE), MercadoPagoSandbox con interfaz lista, job de vencimientos con advisory lock,
  alertas simuladas por zona, métricas de negocio, rate limit por plan y cuota diaria por API key.
  206 pruebas en verde; cobertura del backend 78 % (sin contar las de integración).

- **Bloque 7:** `ci.yml` (ruff, verificación de fijado, pruebas con cobertura ≥ 70 % en los tres
  paquetes, integración con testcontainers, pip-audit, gitleaks, build + trivy), `codeql.yml`,
  `dependabot.yml`, `carga.yml` (compose + k6) y scripts k6 de carga/estrés.
  **La CI no se ha ejecutado todavía**: el repo no tiene remoto en GitHub.

## Pendiente / limitaciones conocidas

- **Pruebas de integración (PostgreSQL/PostGIS/Redis) no ejecutadas en esta máquina**: no hay
  Docker y no se permitió levantar un PostgreSQL local. Se omiten (`skip`) localmente y corren en CI.
- Supuestos S-3, S-7…S-12 pendientes (ver `specs/04-decisiones.md`).
- ⚠️ **Discrepancia con `Modelo/QhawAI_model.py`**: el script del equipo usa `-888 → 0` y suma
  simple de días válidos; los valores por defecto acordados son `-888 → nulo` y `escalar`.
  Para igualar el entrenamiento: `VALOR_888=cero` y `MODO_AGREGACION=sumar` en `.env`.
