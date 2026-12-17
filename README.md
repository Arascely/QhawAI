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
→ `adaptadores/` (FastAPI, SQLAlchemy, Redis, httpx, joblib). Detalle con C4, reglas de capas y
modelo de dominio: **[specs/07-arquitectura.md](specs/07-arquitectura.md)**. Las decisiones están en
[specs/04-decisiones.md](specs/04-decisiones.md).

### Modelos por plan

| Plan | Modelo | Mapa satelital |
|---|---|---|
| Gratis | Árbol de decisión (ranura `estandar`) | no |
| Agricultor Básico (S/ 5) | Árbol de decisión | sí |
| Agricultor Pro (S/ 15) y Empresa | Selector Árbol / **Random Forest** (ranura `mejor`) | sí |

En Gratis y Básico el botón «Random Forest» aparece bloqueado. Ver ADR-37 (incluye por qué el RF,
con scikit-learn 1.9.1, no supera al árbol en F1).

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
En Linux, `ml-service/models/` debe ser escribible por el UID 10001 del contenedor (Reentrenar guarda
ahí las versiones nuevas) sin quitarte tus permisos: `setfacl -m u:10001:rwx ml-service/models`.
En Docker Desktop (Windows/macOS) no hace falta.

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

### Sin Docker (rápido, datos en memoria)

Para probar el frontend contra la API real sin PostgreSQL. Necesita los archivos fuera de git
(Excel SENAMHI, `ml-service/models/spi_params.json` y `v1.pkl`/`v1.json`).

```bash
.venv/Scripts/python scripts/entrenar_v1.py          # una vez: genera v1 con scikit-learn 1.9.1 y lo compara con el notebook
ADMIN_EMAIL=admin@qhawai.pe ADMIN_PASSWORD='<12+ caracteres>' .venv/Scripts/python scripts/servidor_local.py
cd frontend && npm run dev                           # http://localhost:5173 (modo API)
```
Los datos se pierden al cerrar el servidor.

### Datos reales y modelo v1 (con Docker)

```bash
docker compose run --rm -v "$PWD/ml-service/models:/modelos" backend qhawai importar-parametros-spi /modelos/spi_params.json
docker compose run --rm -v "$PWD/ml-service/entrenamiento/datos:/datos" backend \
  qhawai importar-historico "/datos/INF METEOROLOGICA DIARIA - 16209.xlsx"
```
Luego registra v1 (`POST /admin/modelos` con los SHA-256 que imprime `entrenar_v1.py`) y actívalo
(`POST /admin/modelos/v1/activar?ranura=estandar`).

### Ciclo mensual

1. El admin entra a **Carga de datos** y sube el CSV diario del SENAMHI (una estación, un mes; la primera
   línea indica estación, código y periodo). `S/D` → nulo; `-888` → 0.
2. Revisa el resumen (días válidos, lluvia del mes, filas rechazadas) y pulsa **Confirmar carga**.
3. Qhawai calcula SPI-3/6 con los parámetros fijos, verifica las predicciones anteriores y genera t+1
   (t+2 y t+3 como escenario). **Desempeño real** muestra F1, recall y exactitud balanceada.
4. **Reentrenar** (elige la ranura) crea una versión nueva y solo la activa en esa ranura si su F1 en
   2020-2025 no es menor. Para `mejor` entrena siempre un Random Forest.

## Pruebas

```bash
python -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e "shared/qhawai_features[dev]" -e "backend[dev]" -e "ml-service[dev]"
pytest shared/qhawai_features && pytest ml-service
pytest backend -m "not integracion"                                    # unitarias + API
pytest backend -m integracion                                          # PostgreSQL/PostGIS: requiere Docker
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

## Publicar con Cloudflare Tunnel (qhawai.site)

1. En `.env`: `CF_TUNNEL_TOKEN` (solo el token `eyJ…`), `URL_PUBLICA_API=https://api.qhawai.site`,
   `URL_FRONTEND=https://app.qhawai.site`, `CORS_ORIGENES=https://app.qhawai.site` y
   `PROXIES_CONFIABLES=172.30.0.250/32`. Opcional, para purgar el CDN: `CF_API_TOKEN` y `CF_ZONA_ID`.
2. En Cloudflare → Zero Trust → Networks → Tunnels → *Public hostnames*:
   `app.qhawai.site` → `HTTP` `frontend:8080` y `api.qhawai.site` → `HTTP` `backend:8000`.
3. `docker compose --profile prod up -d --build` (construye el frontend con `VITE_API_URL` = `URL_PUBLICA_API`).

### Turnstile (anti-bots en login y registro, opcional)

1. Cloudflare → menú de la **cuenta** → **Turnstile** → **Add widget**: hostnames `qhawai.site` y
   `localhost`, modo **Managed**, *Pre-clearance* **No**.
2. En `.env`: `TURNSTILE_SITE_KEY=<site key>` y `TURNSTILE_SECRETO=<secret key>`.
   Para `npm run dev`: `VITE_TURNSTILE_SITE_KEY=<site key>` en `frontend/.env` (reinicia Vite).
3. `docker compose --profile prod up -d --build frontend backend worker` (la site key se compila en
   el frontend: hay que reconstruirlo).

Sin claves todo funciona igual que antes. Con Turnstile activo, el login desde Swagger o curl
devuelve 422 (falta el token).

## Subir a GitHub (una vez)

```bash
SUBIR_A_GITHUB=1 ./scripts/configurar_firma.sh               # clave ed25519 + firma en este repo (SEG-20)
gh repo create <dueño>/qhawai --private --source . --remote origin
git push origin feat/implementacion-base:main                 # main = estado actual; la CI corre en este push
./scripts/configurar_proteccion.sh <dueño>/qhawai             # desde aquí: main protegida, solo PR + squash
```

Desde entonces, cada cambio va en una rama nueva con PR hacia `main`. Lo primero a revisar en la
primera ejecución de la CI son las pruebas de integración (`pytest backend -m integracion`), que aquí
no se pudieron ejecutar sin Docker.

## Trabajo futuro

- Cerrar la alerta cuando se verifica su predicción (RF-06; la verificación ya guarda el dato real).
- Reporte PDF (`/reportes/zonas.pdf`, RF-78), job `LimpiarTokens` y `docs/cloudflare.md`.
- Pruebas E2E del sistema completo contra `docker compose` (`tests-e2e/`, RNF-26) y carga con k6.
- Pantallas de suscripción, pago, ENSO, API keys y mapa distrital (el backend ya tiene sus endpoints).
- Gestión de usuarios y cambio de contraseña en el backend (hoy solo en el modo demo del frontend).
- Licencia comercial de las teselas satelitales de Esri antes de cobrar (S-14).
- Entidades de dominio con sus reglas para `Estacion`, `MedicionMensual`, `Prediccion` y `Alerta`
  (hoy son DTOs de los puertos; ver specs/03 §1).
