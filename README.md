# QhawAI

Plataforma web que muestra y **predice sequía meteorológica** (SPI-3 ≤ −1 en el mes siguiente)
para 12 estaciones SENAMHI de Ayacucho, con mapa de riesgo, planes de suscripción y pagos simulados.
Proyecto del curso de Ingeniería de Software — UNSCH.

> Estado actual y siguiente paso: **[PROGRESO.md](PROGRESO.md)**.
> Especificaciones (fuente de verdad): **[specs/](specs/README.md)**.

## Arquitectura

```mermaid
flowchart LR
    FE[frontend React + Leaflet] --> API[backend FastAPI]
    API --> PG[(PostgreSQL 16 + PostGIS)]
    API --> RD[(Redis)]
    API -->|ranura estandar| MLE[ml-estandar]
    API -->|ranura mejor| MLM[ml-mejor]
    WK[worker: jobs] --> PG
    SH[[shared/qhawai_features]] -.-> API
    SH -.-> NB[notebook de entrenamiento]
```

Cada servicio sigue **arquitectura hexagonal** (dominio → casos de uso → puertos → adaptadores).

## Estructura del monorepo

| Carpeta | Contenido |
|---|---|
| `specs/` | Requisitos, casos de uso, modelo de datos, ADR, OpenAPI, módulos M1–M7 |
| `backend/` | API principal (`qhawai`): dominio, casos de uso, puertos, adaptadores |
| `ml-service/` | Servicio de inferencia (`qhawai_ml`) con verificación SHA-256 de modelos |
| `shared/qhawai_features/` | Agregación diaria→mensual, SPI-3/6 y features, **compartido con el notebook** |
| `db/` | Migraciones Alembic, seed (estaciones, planes, geografía) |
| `frontend/` | React + Vite + TypeScript + Leaflet |
| `tests-load/` | Scripts k6 |
| `tests-e2e/` | Pruebas E2E |
| `docker/` | Configuración de Varnish |
| `scripts/` | Utilidades (locks, protección de rama, verificación de fijado) |
| `.github/` | CI (ruff, pytest, build), CodeQL, Dependabot |

## Cómo correr todo en local

Requisitos: Docker Desktop (o Docker Engine + Compose v2). Para desarrollar sin Docker: Python ≥ 3.12 y Node ≥ 20.

```bash
cp .env.example .env              # y reemplaza los valores "cambiar-..."
docker compose up -d --build      # postgres, redis, migrador (migraciones + seed), backend, worker, ml-estandar, ml-mejor
docker compose run --rm backend qhawai crear-owner
curl http://localhost:8000/health
```

- API: <http://localhost:8000/docs> (Swagger)
- Varnish opcional: `docker compose --profile varnish up -d` → <http://localhost:8080>

### Desarrollo sin Docker (pruebas)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e shared/qhawai_features[dev] -e backend[dev] -e ml-service[dev]
pytest shared/qhawai_features backend ml-service          # las pruebas de integración se omiten sin Docker
ruff check .
```

## Documentación

- [specs/README.md](specs/README.md): índice de especificaciones.
- [specs/04-decisiones.md](specs/04-decisiones.md): decisiones de arquitectura y supuestos pendientes.
- [specs/05-trazabilidad.md](specs/05-trazabilidad.md): requisito → caso de uso → endpoint → prueba.
- [SECURITY.md](SECURITY.md) y [CONTRIBUTING.md](CONTRIBUTING.md).
