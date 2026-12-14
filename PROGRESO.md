# PROGRESO — QhawAI

Última actualización: 2026-12-13 · Rama de trabajo: `feat/implementacion-base` (sin remoto todavía)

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
| 8 | Frontend esqueleto + Playwright | ✅ |
| 9 | Base visual del frontend (diseño Figma integrado) | ✅ (datos de demostración) |
| 10 | Frontend «Qhawai»: login simulado, roles, 8 páginas, datos en un solo archivo | ✅ |
| 11 | Modelo oficial en la app + mapa Leaflet (satélite por plan) + planes por usuario | ✅ (resultados reales; backend sin conectar) |

## Siguiente paso exacto

**Conectar el frontend a la API** cuando el equipo lo pida (hoy lee `frontend/src/data/resultados.json`
y usa auth simulada). Antes: servir el modelo oficial en el ml-service (ver pendientes). Sección por sección:

| Sección | Endpoint existente | Falta en el backend |
|---|---|---|
| Inicio (tarjetas, mapa, lista) | `GET /estaciones` (última predicción por estación) | — |
| Predicción | `GET /predicciones?fecha` (estándar); `GET /predicciones/{id}` (mejor, con login) | Elegir la ranura en una ruta pública o mostrar «requiere plan Pro» |
| Estaciones | `GET /estaciones/{id}/spi` (SPI-3, 12 meses) | `GET /estaciones/{id}/precipitacion` (lluvia mensual) |
| Modelos | `GET /admin/modelos/metricas` (solo owner) | Ruta pública con métricas, ROC y matriz de los 3 modelos (añadir al JSON del modelo) |
| Datos históricos | `GET /estaciones/{id}/spi/historico` (con login) | Serie pública mensual lluvia + SPI para tabla y CSV |
| Login, planes, panel owner | `/auth/*`, `/planes`, `/suscripciones`, `/admin/*` | Pantallas con el nuevo estilo (las anteriores se retiraron; están en el historial de git) |

Pendientes anteriores (siguen vigentes):

1. **Subir a GitHub y ver la CI por primera vez** (nunca se ha ejecutado):
   `gh repo create <dueño>/qhawai --private --source . --push` y abrir un PR de
   `feat/implementacion-base` a `main`. Luego `./scripts/configurar_proteccion.sh <dueño>/qhawai`.
   Lo primero a revisar en la CI son las **pruebas de integración** (`backend/tests/integracion/`),
   que solo se pudieron escribir, no ejecutar, en esta máquina.
2. **Levantar el stack con Docker** (`docker compose up -d --build` + `qhawai demo`) y probar el
   frontend contra la API real (`E2E_API_REAL=1 npm run e2e`).
3. Resolver los supuestos marcados ⚠️ abajo.

## Hecho (detalle)

- **Bloque 1:** monorepo, `docker-compose.yml` (postgis, redis, migrador, backend, worker,
  ml-estandar, ml-mejor; varnish y cloudflared por perfil), Dockerfiles multi-stage sin root,
  lockfiles con hashes, `.env.example`.
- **Paquete compartido** `shared/qhawai_features` (52 pruebas, 99 %): agregación por días válidos,
  `CalculadorSPI` (gamma MLE), features canónicas, pipeline para el notebook.
- **Bloque 2:** 28 tablas en `tablas.py`, migración `0001`, seed idempotente (`qhawai seed`):
  planes, geografía provisional (Voronoi), grilla, 12 estaciones, owner desde
  `ADMIN_EMAIL`/`ADMIN_PASSWORD` (`qhawai crear-owner`). Cargador oficial `db/geo/cargar_limites.sh`.
- **Bloque 3:** `ServicioAuth` (registro, verificación simulada, login con límite, refresh rotado
  con detección de reuso, API keys), `requiere(scopes)`/`publica`, `/auth/*`, `/cuenta*`,
  rate limiting GCRA (memoria y Redis/Lua), problem+json, cabeceras de seguridad.
- **Bloque 4:** dominio (AjusteENSO, niveles, IDW, confianza), pipeline CSV → SPI → predicciones
  (2 ranuras) → mapa precalculado, ENSO sin reentrenar, consultas con caché Redis + ETag,
  rutas públicas/privadas/admin, códigos reales de las 12 estaciones.
- **Bloque 5:** ml-service con verificación SHA-256 previa a `joblib.load`, validación de JSON y de
  la versión de scikit-learn, carga atómica, 2 modelos de ejemplo (árbol, logística) y en el
  backend registro/activación por ranura, estado de sincronización y métricas. Contrato
  backend ↔ ml-service probado con los modelos de ejemplo.
- **Bloque 6:** suscripciones (máquina de estados, una pendiente/activa por usuario, cambio de
  zonas, renovación, cambio de plan sin prorrateo), FakePago con webhook HMAC-SHA256 idempotente
  (FOR UPDATE), MercadoPagoSandbox con interfaz lista, job de vencimientos con advisory lock,
  alertas simuladas por zona, métricas de negocio, rate limit por plan y cuota diaria por API key.
- **Bloque 7:** `ci.yml` (ruff, verificación de fijado, pruebas con cobertura ≥ 70 % en los tres
  paquetes, integración con testcontainers, frontend + Playwright, pip-audit, gitleaks,
  build + trivy), `codeql.yml`, `dependabot.yml`, `carga.yml` (compose + k6) y scripts k6.
- **Frontend Qhawai (10):** nombre y logo Qhawai, Outfit + Inter, login/registro con validación,
  autenticación simulada (localStorage, SHA-256 con sal, «Recordarme»), rutas protegidas y menú por rol
  (Administrador / Usuario), menú de usuario, Inicio, Predicción (semáforo + comparación de modelos),
  Estaciones (tabla + mapa; el admin edita y activa/desactiva), Datos históricos 1993-2025 (filtros,
  gráficos y CSV), Modelos (5 con persistencia, aviso honesto), Acerca, Mi perfil y Gestión de usuarios.
  Todos los datos en `frontend/src/data/mock.ts`; formato para los resultados reales en `frontend/README.md`.
  12 pruebas Playwright.
- **Base visual (9):** el diseño de Figma Make reemplaza al esqueleto: sidebar colapsable, paleta
  pergamino/guindo/verde, Lora + Inter, 6 secciones, tooltips SPI-3, selector de modelo, CSV,
  responsive; estaciones y modelos alineados al proyecto; 5 pruebas Playwright.
- **Bloque 8:** frontend React + Vite + TS + Leaflet (mapa calor ↔ coroplético, leyendas de
  riesgo y confianza, login/registro, planes con pago simulado, panel owner) y 2 pruebas
  Playwright (API simulada).

- **Bloque 11 (2026-12-13):**
  - Resultados oficiales del modelo (árbol de decisión, umbral 0,55) en la app vía
    `scripts/convertir_resultados.py` → `frontend/src/data/resultados.json` (ADR-30, S-13). Se
    eliminó `mock.ts` y la etiqueta «Datos de demostración».
  - Decisión del equipo: **3 modelos + 2 referencias** (logística, árbol, Random Forest; persistencia
    y clase mayoritaria). Lo que no tiene resultados no aparece (sin MLP, sin precipitación mensual).
  - Modelos: selector de conjunto (entrenamiento / validación / prueba), nota honesta automática
    (hoy: la logística no supera a persistencia en F1 de prueba, 0,593 frente a 0,612), ROC y matriz
    del modelo final. Predicción: solo el modelo final; Puquio, Paucaray y Huancasancos quedan
    «sin pronóstico» en enero 2026 (falta dato válido de diciembre 2025).
  - Mapa Leaflet (ADR-31): Esri World Imagery por defecto en planes de pago, OpenStreetMap para
    todos, límites del INEI (`ayacucho-limites.json`), estaciones coloreadas por probabilidad y
    atribución de Esri/OSM.
  - Planes en la auth simulada (`auth/planes.ts`); cuenta nueva `agricultor@qhawai.pe` /
    `Agricultor2026` (Agricultor Básico); plan editable en Gestión de usuarios y visible en Mi perfil.
  - Corregida una carrera en el portero de rutas (`App.tsx`): tras cerrar sesión, una ruta privada
    podía quedarse en la URL mostrando el login.

**Pruebas en esta máquina:** shared 52 ✔ (99 %), ml-service 36 ✔ (96 %), backend 206 ✔ (80 %),
frontend 14 E2E ✔ (repetidas 4 veces, 56/56). Se omiten 19 de integración por falta de Docker.

## Pendiente / limitaciones conocidas

### No verificado todavía
- **Pruebas de integración contra PostgreSQL/PostGIS/Redis reales**: escritas
  (`backend/tests/integracion/`), pero nunca ejecutadas aquí (no hay Docker y no se permitió levantar
  un PostgreSQL local). Correrán en la CI.
- **Imágenes Docker y `docker compose`**: nunca construidas ni levantadas aquí. `qhawai demo` y el
  worker tampoco se probaron en contenedores.
- **Workflows de GitHub Actions**: escritos y fijados por SHA, sin ejecutar (no hay remoto).
- **k6**: scripts listos; no se corrió la carga (necesita el stack levantado).

### Funcionalidad de las specs aún no implementada
- Reporte PDF (RF-78, `/reportes/zonas.pdf`): ReportLab ya es dependencia, falta el caso de uso.
- Job `LimpiarTokens` (refresh/verificaciones vencidos); purga de CDN probada solo con `CdnNulo`.
- `GET /admin/suscripciones` y `/admin/pagos` sin paginación real (devuelven todo).
- Flujos E2E de API contra `docker compose` (`tests-e2e/`): cubiertos por ahora con pruebas de API
  en memoria (`backend/tests/api/test_negocio.py`).
- `docs/cloudflare.md` (checklist de DNS/SSL/caché) y el dominio (D-8).

### Supuestos ⚠️ que necesitan una decisión del equipo
- **S-12 ✅ resuelto (2026-12-13):** `-888 → 0` confirmado; `VALOR_888=cero` por defecto.
  Queda abierto solo el modo de agregación: el script suma los días válidos (`MODO_AGREGACION=sumar`)
  y el valor por defecto es `escalar`.
- **S-7:** el método SPI del notebook no está confirmado (por defecto gamma MLE `floc=0`);
  `test_coincide_con_notebook` está en `skip` hasta recibir valores de referencia.
- **S-8, S-11:** mes cíclico (`t` por defecto, configurable en el JSON) y versión de scikit-learn:
  el ml-service exige `1.9.1`, pero **el modelo oficial se entrenó con 1.6.1**.
- **Modelo oficial en el ml-service (pendiente):** `modelo_sequia.joblib` usa 17 variables; 6 no
  existen en `shared/qhawai_features` (`spi3_l1`, `dspi3`, `anom2`, `clim_t1`, `peso_t1`,
  `spi3_reg`) y faltan sus definiciones (notebook). Tampoco tiene el `.json` de metadatos.
- **S-14:** licencia comercial de las teselas de Esri antes de cobrar (hoy, servicio público con
  atribución; URL configurable con `VITE_TESELAS_SATELITE`).
- **S-10 ✅ resuelto (2026-12-13):** coordenadas y altitudes exactas de los metadatos SENAMHI.
- **D-9 (parcial):** los límites del INEI ya dibujan el mapa del frontend
  (`scripts/generar_mapa_ayacucho.py` → `frontend/src/data/ayacucho-limites.json`); en PostGIS la
  geografía sigue siendo provisional (Voronoi) hasta cargarlos con `cargar_limites.sh`.
- Los **modelos de ejemplo** se entrenaron con lluvia sintética: no predicen sequía real.

### Datos locales
- El Excel SENAMHI (`ml-service/entrenamiento/datos/`), los límites del INEI (`db/geo/fuentes/`) y el
  modelo oficial (`ml-service/models/modelo_sequia.joblib`, `resultados_modelo.json`) están fuera de git.
