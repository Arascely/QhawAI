# QhawAI

Plataforma web que muestra y **predice sequía meteorológica** (SPI-3 ≤ −1 en el mes siguiente)
para 12 estaciones SENAMHI de Ayacucho, con mapa de riesgo (IDW), ajuste por El Niño, planes de
suscripción y pagos simulados. Proyecto del curso de Ingeniería de Software — UNSCH.

> Estado, pendientes y siguiente paso: **[PROGRESO.md](PROGRESO.md)**.
> Especificaciones (fuente de verdad): **[specs/](specs/README.md)**.

## Arquitectura

```mermaid
flowchart LR
    FE[frontend React + Leaflet] --> API[backend FastAPI]
    API --> PG[(PostgreSQL 16 + PostGIS)]
    API --> RD[(Redis: caché + rate limit)]
    API -->|ranura estandar| MLE[ml-estandar]
    API -->|ranura mejor| MLM[ml-mejor]
    WK[worker: vencimientos y conciliación] --> PG
    SH[[shared/qhawai_features]] -.-> API
    SH -.-> NB[notebook de entrenamiento]
```

Cada servicio sigue **arquitectura hexagonal**: `dominio/` → `aplicacion/` (casos de uso + puertos)
→ `adaptadores/` (FastAPI, SQLAlchemy, Redis, httpx, joblib). Las decisiones están en
[specs/04-decisiones.md](specs/04-decisiones.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| `specs/` | Requisitos, casos de uso, modelo de datos, ADR, OpenAPI, módulos M1–M7, trazabilidad |
| `backend/` | API principal (`qhawai`) + CLI `qhawai` (seed, demo, cargar-csv, worker…) |
| `ml-service/` | Inferencia (`qhawai_ml`): verifica SHA-256 antes de `joblib.load`; modelos de ejemplo en `models/` |
| `shared/qhawai_features/` | Agregación diaria→mensual, SPI-3/6 y features, **compartido con el notebook** |
| `db/` | Alembic (`migraciones/`), seed (`seed/`), carga de límites INEI (`geo/`) |
| `frontend/` | React + Vite + TypeScript + Leaflet + Playwright; muestra los resultados del modelo final (ver `frontend/README.md`) |
| `tests-load/` | k6 (carga y estrés) · `tests-e2e/` notas de E2E |
| `.github/` | CI (lint, pruebas, build, trivy, gitleaks), CodeQL, Dependabot, carga bajo demanda |

## Correr todo en local

Requisitos: Docker Desktop (o Docker Engine + Compose v2) y Node ≥ 20 para el frontend.

```bash
cp .env.example .env               # reemplaza los valores "cambiar-..." (los hashes de modelos ya vienen)
docker compose up -d --build       # postgres, redis, migrador (migraciones + seed + owner), backend, worker, ml-estandar, ml-mejor
docker compose run --rm backend qhawai demo   # activa los modelos de ejemplo y carga datos SINTÉTICOS
curl http://localhost:8000/health
```

- API y documentación interactiva: <http://localhost:8000/docs>
- Owner: `ADMIN_EMAIL` / `ADMIN_PASSWORD` del `.env` (se crea en el seed; también `qhawai crear-owner`).
- Frontend: `cd frontend && npm install && npm run dev` → <http://localhost:5173>
- Varnish opcional: `docker compose --profile varnish up -d` → <http://localhost:8080>

### Datos reales

```bash
docker compose run --rm -v "$PWD/datos:/datos" backend qhawai cargar-csv /datos/senamhi.csv
```
El lector acepta el formato del archivo SENAMHI del equipo (`CODIGO, NOMBRE, AÑO, MES, DIA, TMAX, TMIN, HR_M, PP`)
exportado a CSV UTF-8. `-888` se toma como 0 (`VALOR_888=cero`, S-12); revisa `MODO_AGREGACION` en `.env` (S-9).

### Modelo real

1. Guarda el `Pipeline` con joblib y su JSON (ver `ml-service/scripts/entrenar_ejemplo.py` como plantilla)
   en `ml-service/models/`.
2. `sha256sum ml-service/models/mi-modelo.{pkl,json}`
3. `POST /admin/modelos` con la versión y los dos hashes, y `POST /admin/modelos/mi-modelo/activar?ranura=mejor`.

## Pruebas

```bash
python -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e "shared/qhawai_features[dev]" -e "backend[dev]" -e "ml-service[dev]"
pytest shared/qhawai_features && pytest ml-service && pytest backend   # integración: requiere Docker
ruff check . && python scripts/verificar_fijado.py
cd frontend && npx playwright install chromium && npm run e2e
k6 run -e ESCENARIO=carga tests-load/predicciones.js                    # ver tests-load/README.md
```

## Seguridad

Resumen en [SECURITY.md](SECURITY.md) y [specs/06-seguridad.md](specs/06-seguridad.md): SHA-256 de
modelos verificado antes de deserializar, SHA-256 de CSV contra duplicados, Argon2id, JWT con
scopes + refresh rotado, webhooks HMAC-SHA256, actions por SHA, imágenes por digest, lockfiles con
hashes. Commits firmados y protección de `main`: [CONTRIBUTING.md](CONTRIBUTING.md) y
`scripts/configurar_proteccion.sh`.
