# PROGRESO — QhawAI

Última actualización: 2026-12-06 · Rama de trabajo: `feat/implementacion-base`

## Bloques

| # | Bloque | Estado |
|---|---|---|
| 0 | Especificaciones (`specs/`) | ✅ |
| 1 | Monorepo, docker-compose, `.env.example` | ✅ |
| 2 | Migraciones Alembic + seed | ⏳ |
| 3 | Auth + RBAC | ⏳ |
| 4 | Predicciones, ajuste El Niño, mapa (GeoJSON + IDW) con caché | ⏳ |
| 5 | ml-service con modelo de ejemplo y verificación SHA-256 | ⏳ |
| 6 | Suscripciones + FakePago | ⏳ |
| 7 | GitHub Actions + k6 | ⏳ |
| 8 | Frontend esqueleto + Playwright | ⏳ |

## Siguiente paso exacto

Bloque 2: escribir `backend/src/qhawai/adaptadores/salida/sql/tablas.py` con todas las tablas,
la migración inicial en `db/migraciones/versions/` y el comando `qhawai seed`.
