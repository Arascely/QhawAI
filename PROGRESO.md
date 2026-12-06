# PROGRESO — QhawAI

Última actualización: 2026-12-06 · Rama de trabajo: `feat/implementacion-base`

## Bloques

| # | Bloque | Estado |
|---|---|---|
| 0 | Especificaciones (`specs/`) | ✅ |
| 1 | Monorepo, docker-compose, `.env.example` | ✅ |
| 2 | Migraciones Alembic + seed | ✅ |
| 3 | Auth + RBAC | ✅ |
| 4 | Predicciones, ajuste El Niño, mapa (GeoJSON + IDW) con caché | ⏳ |
| 5 | ml-service con modelo de ejemplo y verificación SHA-256 | ⏳ |
| 6 | Suscripciones + FakePago | ⏳ |
| 7 | GitHub Actions + k6 | ⏳ |
| 8 | Frontend esqueleto + Playwright | ⏳ |

## Siguiente paso exacto

Bloque 4: predicciones precalculadas + ajuste El Niño + mapa. Empezar por el dominio
(`dominio/riesgo.py`: AjusteENSO y NivelRiesgo; `dominio/mapa.py`: IDW y confianza), luego los
casos de uso `CargarDatos`, `GenerarPredicciones`, `PrecalcularMapa` y las rutas públicas.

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

## Pendiente / limitaciones conocidas

- **Pruebas de integración (PostgreSQL/PostGIS/Redis) no ejecutadas en esta máquina**: no hay
  Docker y no se permitió levantar un PostgreSQL local. Se omiten (`skip`) localmente y corren en CI.
- Supuestos S-3, S-7…S-11 pendientes de datos reales (ver `specs/04-decisiones.md`).
