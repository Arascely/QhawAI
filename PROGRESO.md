# PROGRESO — QhawAI

Última actualización: 2026-12-17 · Rama por defecto: `main` en GitHub (`feat/implementacion-base` también publicada)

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
| 11 | Modelo oficial en la app + mapa Leaflet (satélite por plan) + planes por usuario | ✅ |
| 12 | Ciclo mensual: carga CSV SENAMHI, SPI fijo, verificación, predicción t+1 + escenarios, desempeño real, reentrenamiento; frontend conectado a la API | ✅ |
| 13 | Publicación en `qhawai.site` (Cloudflare Tunnel), Random Forest para planes de pago con selector de modelo, documento de arquitectura | ✅ |

## Bloque 13 — publicación y modelo de pago (2026-12-16/17)

- **Publicado** en `https://app.qhawai.site` (frontend) y `https://api.qhawai.site` (backend) con
  Cloudflare Tunnel (perfil `prod`: imagen nginx del frontend + `cloudflared`). Probado en celular.
- **Random Forest en la ranura `mejor`** (ADR-37): v5 entrenada con `reentrenar?ranura=mejor`
  (`familia=random_forest`). Agricultor Pro y Empresa ven un **selector «Árbol de decisión /
  Random Forest»** en Inicio y Predicción; en Gratis y Agricultor Básico el botón RF sale bloqueado.
  `GET /predicciones?ranura=mejor` responde 403 sin el plan.
- **Resultado honesto:** con scikit-learn 1.9.1 el RF da F1 0,611 en prueba (ROC-AUC 0,931): no
  supera al árbol (0,635) ni a la persistencia (0,612) en F1, aunque ordena mejor el riesgo. Se
  activó a mano por decisión del equipo; enero 2026: 9/9 estaciones en sequía con ambos modelos.
- **Corregido** (ADR-38): resincronización del ml-service tras reinicios (antes, activar v2–v5 daba
  502), `RETURNING` en webhooks (SQLAlchemy 2.1), JSONB doblemente codificado en las capas del mapa,
  healthcheck TCP de PostgreSQL y puerto del host configurable.
- **Cuentas de demostración** en la base real: owner, Gratis, Agricultor Básico y Agricultor Pro
  (las contraseñas no se guardan en el repositorio).
- **Arquitectura documentada:** [specs/07-arquitectura.md](specs/07-arquitectura.md) (C4 niveles
  1–3, hexagonal con sus reglas, modelo de dominio, ciclo mensual).
- **Probado:** CI de `main` en verde (9 trabajos + CodeQL); backend con integración en PostgreSQL;
  recorrido con Playwright en la web publicada (Gratis y Básico: RF bloqueado; Pro: cambia a RF,
  F1 0,61, umbral 70 %).
- **Turnstile** (ADR-39, SEG-40): widget de Cloudflare en login y registro; el backend valida el
  token en `siteverify` antes de Argon2. Se activa al poner `TURNSTILE_SITE_KEY` y `TURNSTILE_SECRETO`
  en `.env` (y `VITE_TURNSTILE_SITE_KEY` en `frontend/.env` para `npm run dev`). Probado con las
  claves de prueba de Cloudflare: el botón se habilita al resolver el desafío y el login envía el token.
- **Entorno:** `.env` con `ENTORNO=dev` para la exposición (aprobación de pagos simulados y enlaces
  de verificación en los logs). Después: `ENTORNO=prod` y
  `docker compose --profile prod up -d backend worker`.

## Bloque 12 — ciclo mensual (2026-12-14)

- **Modelo v1** reentrenado en Qhawai con scikit-learn 1.9.1 (`scripts/entrenar_v1.py`): mismo
  procedimiento del notebook; prueba 2020-2025 F1 0,6355 y ROC-AUC 0,9049; diferencia máxima de
  probabilidad con el notebook 4,95·10⁻⁵ (3 620 filas); pronóstico de enero 2026 igual en 9/9 estaciones.
- **17 variables** del notebook en `shared/qhawai_features/variables_modelo.py`, con test de paridad
  contra valores del notebook (2005-03, 12 estaciones).
- **Carga mensual (admin):** CSV diario SENAMHI → resumen → confirmar. Mes válido con ≥ 90 % de días
  (suma de días válidos, S-9). SPI-3/6 con `spi_params.json` fijo (nunca se reajusta). Verifica las
  predicciones previas (acierto/fallo) y genera t+1; t+2 y t+3 son **escenarios** con climatología.
- **Desempeño real** (`GET /desempeno`): F1, recall y exactitud balanceada de los meses ≥ 2026.
- **Reentrenamiento** (`POST /admin/modelos/reentrenar`): entrena con 1993-2014 + meses nuevos,
  elige umbral en 2015-2019 y solo activa si su F1 en 2020-2025 no es menor que el del activo.
- **Frontend en modo API** por defecto (`VITE_MODO=demo` conserva la auth simulada para E2E).
- Probado: pruebas unitarias/API del backend, ml-service y shared; E2E demo 14/14; recorrido completo
  en modo API contra `scripts/servidor_local.py` (login, recarga con sesión, escenarios, carga
  WAYLLAPAMPA 2026-02, desempeño).

## Auditoría y correcciones (2026-12-14)

Se revisó el proyecto contra las specs. Corregido:
- **Docker:** `ml-estandar` puede escribir en `ml-service/models` (Reentrenar); `openpyxl` en el
  lockfile del backend (`importar-historico` fallaba en el contenedor).
- **`-888` = 0 solo en la lluvia**; en temperatura y humedad es nulo (antes 0 °C / 0 %).
- **Pruebas de integración** al día con el ciclo mensual (`test_pipeline_sql.py`), checks de la
  migración 0002 y contrato `/model/train` (este último sí corre sin Docker).
- **`test_arquitectura.py`** (RNF-05): dominio, aplicación y `shared` sin dependencias prohibidas.
- **Specs y OpenAPI** alineadas con lo construido (RF-08…RF-25, CU-29, CU-30, 03 §1-§5, ADR-36,
  S-3/S-7/S-8 resueltos); el contrato coincide con las rutas reales salvo el PDF (no implementado).
- **Firma SSH** (`scripts/configurar_firma.sh`) y `configurar_proteccion.sh` con merge solo por squash.
- «Acerca del proyecto»: autora Grissel Rodriguez.

## Siguiente paso exacto

1. Volver a `ENTORNO=prod` después de la exposición.
2. Configurar la firma SSH de commits (`scripts/configurar_firma.sh`) y la protección de `main`.
3. Lo demás queda como trabajo futuro (README, «Trabajo futuro»).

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
- **k6**: scripts listos; no se corrió la carga.
- Ya verificado (2026-12-16/17): pruebas de integración en PostgreSQL/PostGIS/Redis, imágenes Docker
  y `docker compose`, GitHub Actions en `main`.

### Funcionalidad de las specs aún no implementada
- Cerrar la alerta al verificar su predicción (RF-06): la verificación guarda el real, pero ninguna
  alerta pasa a `cerrada`.
- Commits sin firmar: el historial actual no tiene firma (el script ya está; ver SEG-20).
- Reporte PDF (RF-78, `/reportes/zonas.pdf`): ReportLab ya es dependencia, falta el caso de uso.
- Job `LimpiarTokens` (refresh/verificaciones vencidos); purga de CDN probada solo con `CdnNulo`.
- `GET /admin/suscripciones` y `/admin/pagos` sin paginación real (devuelven todo).
- Flujos E2E de API contra `docker compose` (`tests-e2e/`): cubiertos por ahora con pruebas de API
  en memoria (`backend/tests/api/test_negocio.py`).
- `docs/cloudflare.md` (checklist de DNS/SSL/caché). El dominio ya está (D-8: `qhawai.site`).

### Supuestos ⚠️ que necesitan una decisión del equipo
- **S-12 y S-9 ✅ resueltos:** `-888 → 0` en la lluvia (nulo en temperatura y humedad); el mes es
  la suma de los días válidos (`MODO_AGREGACION=sumar`).
- **S-3, S-7, S-8 ✅ resueltos (2026-12-14):** formato real del CSV SENAMHI, SPI con los parámetros y
  la fórmula del notebook, mes cíclico = t.
- **S-11 ✅ resuelto (2026-12-14):** el modelo se reentrena en Qhawai con 1.9.1 (v1); el
  `modelo_sequia.joblib` de Colab (1.6.1) queda solo como referencia.
- **SPI del ciclo mensual:** usa los parámetros fijos de `spi_params.json` (fórmula del notebook).
- La carga de WAYLLAPAMPA 2026-02 sola no da SPI-3: faltan los meses 2026-01 (y anteriores del trimestre).
- **S-14:** licencia comercial de las teselas de Esri antes de cobrar (hoy, servicio público con
  atribución; URL configurable con `VITE_TESELAS_SATELITE`).
- **S-10 ✅ resuelto (2026-12-13):** coordenadas y altitudes exactas de los metadatos SENAMHI.
- **D-9 (parcial):** los límites del INEI ya dibujan el mapa del frontend
  (`scripts/generar_mapa_ayacucho.py` → `frontend/src/data/ayacucho-limites.json`); en PostGIS la
  geografía sigue siendo provisional (Voronoi) hasta cargarlos con `cargar_limites.sh`.
- Los **modelos de ejemplo** se entrenaron con lluvia sintética: no predicen sequía real.

### Datos locales
- El Excel SENAMHI (`ml-service/entrenamiento/datos/`), los límites del INEI (`db/geo/fuentes/`), el
  modelo oficial (`modelo_sequia.joblib`, `resultados_modelo.json`), `spi_params.json` y `v1.pkl`/`v1.json`
  (`ml-service/models/`) están fuera de git.
