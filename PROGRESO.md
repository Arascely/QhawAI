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
| 5 | ml-service con modelo de ejemplo y verificación SHA-256 | ⏳ |
| 6 | Suscripciones + FakePago | ⏳ |
| 7 | GitHub Actions + k6 | ⏳ |
| 8 | Frontend esqueleto + Playwright | ⏳ |

## Siguiente paso exacto

Bloque 5: ml-service (`ml-service/src/qhawai_ml/`): verificador SHA-256, cargador joblib con
validación de JSON y versión de scikit-learn, API `/predict`, `/model/info`, `/model/reload`,
script `scripts/entrenar_ejemplo.py` (árbol y logística con datos sintéticos de `qhawai_features`)
y en el backend el servicio de modelos (`POST /admin/modelos`, `/activar?ranura=`).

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

## Pendiente / limitaciones conocidas

- **Pruebas de integración (PostgreSQL/PostGIS/Redis) no ejecutadas en esta máquina**: no hay
  Docker y no se permitió levantar un PostgreSQL local. Se omiten (`skip`) localmente y corren en CI.
- Supuestos S-3, S-7…S-12 pendientes (ver `specs/04-decisiones.md`).
- ⚠️ **Discrepancia con `Modelo/QhawAI_model.py`**: el script del equipo usa `-888 → 0` y suma
  simple de días válidos; los valores por defecto acordados son `-888 → nulo` y `escalar`.
  Para igualar el entrenamiento: `VALOR_888=cero` y `MODO_AGREGACION=sumar` en `.env`.
