# 04 — Decisiones de arquitectura (ADR) y supuestos

Estado: **Aceptada** (confirmada por el equipo) o **Propuesta** (pendiente de confirmación).

## ADR-01 Arquitectura hexagonal por servicio — Aceptada
- Cada servicio: `dominio/` (entidades, VO, servicios de dominio), `aplicacion/` (casos de uso +
  puertos), `adaptadores/entrada` (FastAPI, lector CSV) y `adaptadores/salida` (SQLAlchemy, Redis,
  httpx, scipy, joblib). Las dependencias se conectan en `contenedor.py`.
- Puertos del backend: `PredictorPort`, `EstacionRepository`, `SerieRepository`,
  `PrediccionRepository`, `CachePort` (definidos en el enunciado) y además `MedicionRepository`,
  `ModeloRepository`, `CargaRepository`, `UsuarioRepository`, `DistribucionPort`, `HasherPort`,
  `ServicioTokens` y `UnidadDeTrabajo` (necesarios para RF-08..RF-18 y SEG).
- Puertos de los módulos M1–M7: `RefreshTokenRepository`, `ApiKeyRepository`,
  `VerificacionRepository`, `PlanRepository`, `SuscripcionRepository`, `PagoRepository`,
  `EventoWebhookRepository`, `NotificacionRepository`, `EnsoRepository`, `GeografiaRepository`,
  `RiesgoZonaRepository`, `CapaMapaRepository`, `PagoPort`, `NotificacionPort`, `CdnPort`,
  `ReportePort`, `LimitadorPort`, `BloqueoPort`, `RelojPort`, `GeneradorSecretos`.

## ADR-02 Dos servicios: backend + ml-service — Aceptada
La inferencia tiene su propio ciclo de vida; el modelo se cambia sin redeploy del backend.

## ADR-03 Predicciones precalculadas — Aceptada
Se generan al cargar datos, al activar un modelo o bajo demanda, y se guardan en la BD.
`GET /predicciones` solo lee de Redis/PostgreSQL y **nunca llama al ml-service**.

## ADR-04 Datos diarios y agregación por días válidos — Aceptada
- Se guarda el dato **diario** crudo (`medicion_diaria`) y se deriva el mensual. Así una carga
  parcial (días 1–15 y luego 16–31) produce el total correcto, y la regla de completitud puede
  cambiar y recalcularse sin volver a pedir archivos.
- `S/D` → nulo; `-888` (traza) → 0 solo en la precipitación, nulo en temperatura y humedad (S-12).
  La completitud se mide sobre los días del calendario, no sobre filas; el mes válido es la suma (S-9).

## ADR-05 SPI-3 y SPI-6 con calibración fija 1993–2014 — Aceptada
- Parámetros gamma + probabilidad de ceros por estación × escala × mes calendario, ajustados
  **solo** con 1993–2014 y guardados en `parametro_spi`. Los datos nuevos (2015+) se
  transforman con esos parámetros, igual que en el entrenamiento (evita *data leakage*).
- *Actualizada por ADR-32:* los parámetros se importan de `spi_params.json` (los del notebook) y
  **no se recalibran** nunca, ni siquiera si cambian datos del periodo 1993–2014.

## ADR-06 Artefacto del modelo — Aceptada
- `models/{version}.pkl`: `Pipeline` completo (escalador + clasificador) guardado con `joblib`.
- `models/{version}.json`: **obligatorio**, con `features` (orden y nombres de entrenamiento +
  nombre canónico), `umbral` (elegido en validación), `sklearn_version`, `metricas`.
- Modelo final (notebook): **árbol de decisión**, umbral 0,55, 17 variables (F1 0,636; ROC-AUC 0,905
  en prueba). Se sirve como `v1` (ADR-36). Logística y Random Forest quedan como alternativas. Sin PCA.
- El ml-service arma un `DataFrame` con las columnas del JSON en su orden y llama a
  `predict_proba(X)[:, idx_clase_positiva]`.
- Si la versión `major.minor` de scikit-learn del JSON difiere de la instalada → 422 (los pickles
  no son portables entre versiones).

## ADR-07 Verificación de integridad del modelo por SHA-256 — Aceptada
- **Problema:** `joblib.load` ejecuta código arbitrario si el archivo fue manipulado. Un hash
  guardado *junto al* `.pkl` no protege, porque quien cambia uno puede cambiar el otro.
- **Decisión:** el hash de confianza vive en la **BD** (`modelo_version`), registrado por el admin
  autenticado (CU-08). El backend lo envía en `/model/reload`; el ml-service verifica antes de
  deserializar. Al arrancar, el ml-service usa `MODELO_VERSION` + `MODELO_SHA256` +
  `MODELO_METADATOS_SHA256` del entorno; si no coinciden, arranca en estado `sin_modelo`.
- **Consecuencia:** se añade el flujo registrar → activar (`POST /admin/modelos`,
  `POST /admin/modelos/{version}/activar`). `GET /health/ready` del backend informa `degradado`
  si la versión cargada en el ml-service no coincide con la activa en BD.

## ADR-08 Caché en dos niveles: Redis + CDN — Aceptada
*Cache-aside* en los casos de uso (vía `CachePort`) e invalidación por prefijo tras escrituras.
Cabeceras `Cache-Control: public, max-age=60, s-maxage=300` + `ETag`. El CDN puede servir datos
hasta 5 min tras una carga; aceptable con datos mensuales.

## ADR-09 Autenticación y RBAC con scopes — Aceptada (actualizada)
JWT **HS256** de 15 min con los claims `rol`, `scope`, `plan` y `zonas`; **refresh token opaco** con
rotación y detección de reuso (cookie `HttpOnly`). Contraseñas con **Argon2id**. Scopes validados con
`Security(..., scopes=[...])` de FastAPI. Detalle en [M1](modulos/M1-usuarios-roles.md).

## ADR-10 Comunicación backend → ml-service — Propuesta
HTTP/JSON con `httpx`, timeout 5 s, 2 reintentos con backoff, solo en operaciones admin.
`X-Token-Interno` compartido para `/model/reload`.

## ADR-11 Pruebas de integración con testcontainers — Propuesta
`testcontainers-python` con `postgis/postgis:16-3.4` y `redis:7` (fijadas por digest). Funciona
igual en GitHub Actions.

## ADR-12 Capacidades del plan como scopes del JWT — Propuesta
- **Decisión:** al emitir el token, el plan activo se traduce en scopes y en el claim `zonas`. Las
  rutas solo comprueban scopes (sin consultar la BD en cada solicitud).
- **Consecuencia:** un cambio de plan tarda como máximo 15 min en reflejarse (hasta el siguiente
  refresh); al activarse un plan se envía `X-Permisos-Cambiaron` para que el cliente refresque antes.

## ADR-13 Una URL = una sola variante de respuesta — Propuesta
- **Contexto:** Cloudflare no separa la caché por `Authorization` (ignora `Vary` salvo para `Accept-Encoding`).
- **Decisión:** toda ruta cacheable devuelve lo mismo a todos (modelo `estandar`, sin detalle
  distrital). Lo que depende del plan va en rutas autenticadas con `private, no-store`.
- **Consecuencia:** hay rutas separadas, p. ej. `/estaciones/{id}/spi` (12 meses, pública) y
  `/estaciones/{id}/spi/historico` (privada).

## ADR-14 Ranuras de modelo con un contenedor de ml-service por ranura — Propuesta
- **Contexto:** los planes Pro y Empresa ven el "mejor modelo", y el resto otro.
- **Decisión:** dos contenedores de la misma imagen (`ml-estandar`, `ml-mejor`), cada uno con un solo
  modelo; un `PredictorPort` por ranura. El contrato del ml-service **no cambia**.
- **Alternativa:** un único ml-service con varios modelos y `version` en `/predict`. Se descarta por
  ahora porque cambia el contrato y mezcla los ciclos de vida.

## ADR-15 Pagos simulados con webhook verificado y confirmación por API — Aceptada
`PagoPort` (`FakePago` por defecto, `MercadoPagoSandbox` opcional). Firma HMAC-SHA256 + ventana de
300 s; el estado se confirma siempre con `GET /v1/payments/{id}`; idempotencia en cuatro niveles (M3 §3).

## ADR-16 El Niño como regla de negocio posterior al modelo — Aceptada
No se reentrena: `riesgo_ajustado = min(1, p × factor)`. Se guardan ambos valores. `es_sequia` sigue
siendo la salida pura del modelo; los niveles, alertas y mapas usan `riesgo_ajustado` (M4).

## ADR-17 Mapa precalculado con IDW en Python puro — Propuesta
- Grilla fija (0,05°) y distancias precalculadas; el IDW se calcula en el dominio (testeable sin
  PostGIS). PostGIS se usa solo para la geometría (carga, recorte, `ST_AsGeoJSON` al precalcular).
- Las respuestas son snapshots JSON con ETag sha256 en Redis y en `capa_mapa`, sin cálculo en línea.

## ADR-18 Worker separado para jobs — Propuesta
El mismo código del backend con el comando `qhawai worker` (APScheduler) y advisory locks de
PostgreSQL. Así los jobs no corren dentro de los procesos web ni se duplican si hay varias réplicas.

## ADR-19 Origen detrás de Cloudflare Tunnel — Propuesta
`cloudflared` mantiene una conexión saliente: no se abren puertos ni hace falta IP pública ni gestionar
certificados en el origen. Alternativa: Origin CA + Caddy + firewall abierto solo a Cloudflare.

## ADR-20 Notificaciones simuladas — Aceptada
`NotificacionPort` con un adaptador de consola (log enmascarado) y otro en memoria para las pruebas.
El email de verificación, los avisos de vencimiento y las alertas SMS/WhatsApp pasan por el mismo puerto.

## ADR-21 Migración base generada desde el metadata — Aceptada
- **Contexto:** el esquema tiene 28 tablas definidas una sola vez en `tablas.py`.
- **Decisión:** la migración `0001` ejecuta `metadata.create_all()` (más las extensiones
  `postgis`, `citext`, `pgcrypto`). Todo cambio posterior es una migración **incremental**
  (`alembic revision --autogenerate`); la `0001` no se edita nunca más.
- **Consecuencia:** una sola fuente de verdad del esquema. Las pruebas de integración aplican
  `alembic upgrade head` sobre PostGIS real (testcontainers).

## ADR-22 Ingeniería de features en un paquete compartido — Aceptada
`shared/qhawai_features` contiene la agregación diaria→mensual, el SPI (`CalculadorSPI`) y el
catálogo de features. Lo instalan el backend y el notebook de entrenamiento, así ambos calculan
exactamente lo mismo. Es lógica de dominio pura (numpy/scipy); el backend la usa a través de la
interfaz `CalculadorSPI`.

## ADR-23 Geografía provisional para desarrollo — Aceptada
Hasta cargar los límites del INEI, `qhawai seed` genera 11 provincias por Voronoi de las capitales
sobre un contorno aproximado del departamento (un distrito capital por provincia) y la marca
`provisional = true`. `db/geo/cargar_limites.sh` la reemplaza por la oficial, verificando su SHA-256.

## ADR-24 Puertos publicados solo en 127.0.0.1 — Aceptada
En lugar de un perfil `dev` con puertos, `docker-compose.yml` publica `backend` (8000) y
`postgres` (5432) únicamente en `127.0.0.1`. Así el mismo archivo sirve en local y en el servidor
detrás de Cloudflare Tunnel sin exponer servicios a la red. ml-service y Redis no publican puertos.

## ADR-25 La carga recalcula la serie completa de cada estación afectada — Aceptada
En lugar de recalcular solo los meses afectados, `CargarDatos` reagrega y recalcula el SPI de
toda la serie de cada estación tocada (≈ 400 meses: milisegundos) y la guarda en una transacción.
Es más simple, determinista y evita errores de bordes. La recalibración sigue la regla exacta:
solo si algún mes tocado es ≤ `CALIBRACION_HASTA` (o si no hay parámetros guardados).

## ADR-26 Metadatos del modelo guardados como objeto — Aceptada
`modelo_version.features` guarda `{"columnas": [{columna, canonico}…], "mes_ciclico": "t"}` para
que el backend construya las features igual que en el entrenamiento (S-8) sin otra columna.

## ADR-27 El webhook simulado de FakePago se procesa en el mismo proceso — Aceptada
`POST /dev/pagos/{id}/{resultado}` genera el webhook firmado y lo pasa por el **mismo** caso de uso
`procesar_webhook` (verificación HMAC incluida) sin hacer una llamada HTTP a sí mismo. El estado
simulado vive en memoria del proceso (FakePago es solo para dev/test con un worker de uvicorn).
`POST /webhooks/fake` sigue disponible para probar el flujo HTTP completo.

## ADR-28 Frontend con la API en el mismo origen durante el desarrollo — Aceptada
Vite reenvía por proxy las rutas de la API (`/auth`, `/mapa`, `/planes`…) para que la cookie de
refresh (`HttpOnly; SameSite=Strict; Path=/auth`) funcione sin CORS. Por eso las páginas del
frontend usan rutas que no chocan con la API (`/suscribirse`, `/panel`). En producción se usa
`VITE_API_URL=https://api.<dominio>` (mismo sitio, subdominio distinto).

## ADR-29 El rate limit usa el plan del token y un catálogo en caché — Aceptada
El límite por usuario se obtiene del claim `plan` del JWT y del catálogo de planes (leído una vez
por proceso), no de una consulta por solicitud. Las API keys tienen además una cuota diaria.

## ADR-30 El frontend muestra los resultados precalculados del notebook — Aceptada (2026-12-13)
- **Contexto:** el modelo oficial (árbol de decisión, umbral 0,55) se entregó como
  `ml-service/models/resultados_modelo.json` + `modelo_sequia.joblib`. El backend aún no se conecta
  y el `.joblib` usa variables que `shared/qhawai_features` no calcula.
- **Decisión:** `scripts/convertir_resultados.py` verifica el JSON (estaciones = seed, S-13,
  ROC-AUC recalculado = notebook) y genera `frontend/src/data/resultados.json`, que se versiona con el
  SHA-256 de su origen. Se elimina `mock.ts`. **Lo que no tiene resultados no aparece en la app**:
  3 modelos (logística, árbol, Random Forest) + 2 referencias; sin MLP ni precipitación mensual.
  Solo el modelo final tiene predicciones mes a mes, así que la ROC y la matriz son solo suyas.
- **Consecuencia:** cambiar de modelo = reemplazar el JSON y volver a correr el script. El ml-service
  sigue con los modelos de ejemplo hasta tener las definiciones de las 6 variables nuevas.

## ADR-31 Mapa Leaflet con teselas externas; satélite solo para planes de pago — Aceptada (2026-12-13)
- **Decisión:** el mapa SVG se reemplaza por Leaflet (`react-leaflet` 5, `leaflet` 1.9.4). Capa base
  Esri World Imagery (por defecto en Agricultor Básico, Agricultor Pro y Empresa) u OpenStreetMap
  (todos). Encima, el GeoJSON del INEI (`frontend/src/data/ayacucho-limites.json`, generado por
  `scripts/generar_mapa_ayacucho.py`) con borde blanco y relleno al 5 %, y las estaciones coloreadas
  por el nivel de probabilidad. Atribución de Esri y de OpenStreetMap siempre visible.
- **Consecuencias:** (1) el navegador pide teselas a Esri/OSM (servicio externo; ven la IP del
  usuario); (2) las pruebas E2E bloquean esas teselas para no depender de internet; (3) licencia: el
  uso comercial de Esri requiere cuenta ArcGIS (S-14); la URL es configurable con `VITE_TESELAS_SATELITE`.
  El plan del usuario vive por ahora en la auth simulada (`frontend/src/auth/planes.ts`, espejo de
  `db/seed/planes.json`).

## ADR-32 Ciclo mensual con parámetros SPI fijos — Aceptada (2026-12-14)
- **Decisión:** cada mes el admin sube el CSV diario del SENAMHI (una estación, un mes; la primera
  línea da código y periodo). Se agrega con la regla del notebook (≥ 90 % de días, suma; S-9) y se
  guarda con `origen=carga`. El SPI-3/6 usa los parámetros gamma de `spi_params.json` (ajuste
  1993-2014 del notebook) y **nunca se reajusta**: así un mes nuevo no cambia el SPI de los anteriores
  ni las variables del modelo. Antes de predecir se verifican las predicciones cuyo mes objetivo ya
  tiene SPI-3 real (acierto/fallo).
- **Consecuencias:** sin parámetros importados la carga se rechaza (`sin-parametros-spi`). Las 17
  variables viven en `shared/qhawai_features/variables_modelo.py` (una sola definición para
  entrenamiento y predicción, con test de paridad contra el notebook).

## ADR-33 El ml-service entrena versiones nuevas — Aceptada (2026-12-14)
- **Decisión:** `POST /model/train` (token interno) recibe las filas, repite el procedimiento del
  notebook (entrenamiento 1993-2014 + meses ≥ 2026, selección en 2015-2019, prueba 2020-2025 intacta)
  y escribe `{version}.pkl` + `.json` sin sobrescribir versiones existentes. El backend registra los
  SHA-256 y activa la versión solo si su F1 en prueba no es menor que el del modelo activo.
- **Consecuencias:** el volumen de modelos es de escritura **solo en `ml-estandar`** (el que
  entrena); `ml-mejor` lo monta en solo lectura (SEG-03). Escribir no da poder de carga: el
  ml-service solo deserializa un archivo cuyo SHA-256 registró el owner (ADR-07). En Linux, la
  carpeta del host debe ser escribible por el UID 10001. v1 se generó con scikit-learn 1.9.1 (S-11).

## ADR-34 Horizontes: t+1 es pronóstico, t+2 y t+3 son escenarios — Aceptada (2026-12-14)
- **Decisión:** la tabla `prediccion` añade `horizonte` (1-3) y `es_escenario`. Solo t+1 usa datos
  reales; t+2 y t+3 rellenan la lluvia futura con la climatología (≤ 2014) y se muestran como
  «escenario», nunca como pronóstico. Las alertas y el desempeño usan solo t+1.

## ADR-35 Frontend en dos modos — Aceptada (2026-12-14)
- **Decisión:** `VITE_MODO=api` (por defecto) usa el backend (JWT en memoria, refresh en cookie
  `HttpOnly`); `VITE_MODO=demo` conserva la auth simulada y `resultados.json` (lo usa Playwright).
  La evaluación del notebook (métricas, matriz, ROC) sigue en `resultados.json`; los datos
  operativos (estaciones, predicciones, escenarios, desempeño) vienen de la API.
- **Consecuencias:** en modo API todavía no hay gestión de usuarios ni cambio de contraseña (faltan
  endpoints) y las ediciones de estaciones quedan en el navegador.

## ADR-36 Se sirve `v1.pkl` en lugar de `modelo_sequia.joblib` — Aceptada (2026-12-14)
- **Contexto:** el notebook guardó `modelo_sequia.joblib` con scikit-learn 1.6.1; el ml-service
  fija 1.9.1 y los pickles no son portables entre versiones (S-11). Además faltaba su `.json`.
- **Decisión:** `scripts/entrenar_v1.py` repite el procedimiento del notebook con 1.9.1 sobre el
  mismo histórico (Excel SENAMHI, 17 variables, parámetros SPI fijos) y genera `v1.pkl` + `v1.json`.
  Solo se acepta si reproduce el notebook; si no, el script falla.
- **Equivalencia comprobada:** mismo algoritmo (árbol) y umbral (0,55); F1 en prueba 0,6355 y
  ROC-AUC 0,9049 (iguales al notebook); diferencia máxima de probabilidad 4,95·10⁻⁵ en las 3 620
  filas de `resultados_modelo.json`; pronóstico de enero 2026 igual en las 9 estaciones con dato.
- **Consecuencias:** `modelo_sequia.joblib` queda solo como referencia (fuera de git, con su
  SHA-256 en `ml-service/models/README.md`). El frontend sigue mostrando la evaluación del notebook
  (`resultados_modelo.json`), que coincide con la de v1.

## ADR-37 Random Forest en la ranura `mejor` y selector de modelo — Aceptada (2026-12-17)
- **Contexto:** las dos ranuras servían el mismo árbol (v1), así que Agricultor Pro y Empresa no
  veían nada distinto. Griss eligió el Random Forest (extensión del notebook) para los planes de pago.
- **Decisión:**
  - El ml-service acepta `familia` (`logistica`, `arbol`, `random_forest`) al entrenar; sin ella
    elige la mejor por F1 en validación, como antes.
  - `POST /admin/modelos/reentrenar?ranura=mejor` entrena siempre en `ml-estandar` (único con volumen
    escribible) con `familia=random_forest` y solo activa la versión en la ranura pedida si su F1 en
    prueba no es menor que el del activo de esa ranura. La ranura `estandar` no se toca.
  - `GET /predicciones?ranura=mejor` exige `modelo:mejor` (403 `plan-insuficiente`) y responde
    `private`; la respuesta incluye `algoritmo`, `umbral` y `f1_prueba`.
  - En el frontend, Inicio y Predicción tienen un selector «Árbol de decisión / Random Forest».
    En Gratis y Agricultor Básico el botón RF aparece **bloqueado** con candado; en modo demo no hay RF.
- **Resultado honesto:** con scikit-learn 1.9.1 el RF (v5) obtiene en prueba F1 **0,611**, ROC-AUC
  **0,931**, recall 0,663, precisión 0,567, umbral 0,70. El notebook (1.6.1) daba F1 0,637: mismos
  datos y misma grilla, cambia la implementación del bosque. **No supera al árbol (0,635) ni a la
  persistencia (0,612) en F1**, pero sí tiene el mejor ROC-AUC (ordena mejor el riesgo). Por eso no se
  activó solo: el owner lo activó a mano (`POST /admin/modelos/v5/activar?ranura=mejor`). Se revierte
  activando v1 en `mejor`.
- **Consecuencias:** el RF solo tiene el pronóstico vigente; los históricos siguen siendo del árbol.

## ADR-38 Correcciones de operación (2026-12-16/17) — Aceptada
- **ml-service reiniciado:** tras un `docker compose up --build`, `ml-estandar` cargaba el modelo de
  ejemplo del `.env` y activar v2–v5 fallaba con 502. Ahora `sincronizar_predictor` compara versión y
  SHA-256 del ml-service con la asignación en BD y lo recarga antes de predecir o entrenar.
- **SQLAlchemy 2.1:** `INSERT … ON CONFLICT DO NOTHING` devuelve `rowcount = -1`; el webhook simulado
  quedaba como «duplicado». Se usa `RETURNING` explícito.
- **JSONB doblemente codificado:** `cast(str, JSONB)` guardaba un texto JSON dentro de JSON; las capas
  del mapa salían vacías. Se usa `cast(literal(x, Text()), JSONB)`.
- **Frontend en contenedor:** imagen nginx-unprivileged (puerto 8080) y servicio `cloudflared` con IP
  fija `172.30.0.250`, único proxy confiable; ambos en el perfil `prod`.
- **PostgreSQL:** puerto del host configurable (`POSTGRES_PUERTO_HOST`, para convivir con un Postgres
  local en 5432) y healthcheck por TCP (`pg_isready -h 127.0.0.1`) para que el migrador no arranque
  durante la inicialización.

## ADR-39 Cloudflare Turnstile en login y registro — Aceptada (2026-12-17)
- **Contexto:** el login y el registro son públicos; el rate limit (SEG-35) frena por IP, pero no
  distingue personas de bots que rotan IPs.
- **Decisión:** widget Turnstile (modo *Managed*) en las pantallas de login y registro
  (`@marsidev/react-turnstile` 1.7.0, versión fija). El backend valida el token con
  `siteverify` mediante el puerto `VerificadorHumanoPort` (adaptador `adaptadores/salida/turnstile.py`),
  después del rate limit y antes de verificar la contraseña. Es **opcional por configuración**:
  sin `TURNSTILE_SECRETO` no se exige (pruebas, CI, modo demo); sin `VITE_TURNSTILE_SITE_KEY` /
  `TURNSTILE_SITE_KEY` el widget no aparece.
- **Consecuencias:** con Turnstile activo, `/auth/token` ya no se puede usar desde Swagger, curl o
  scripts sin un token; las integraciones de Empresa usan API keys, que no pasan por el login.
  Si Cloudflare no responde, el login devuelve 503 (falla cerrada). Las claves de prueba de
  Cloudflare (`1x00000000000000000000AA` / `1x0000000000000000000000000000000AA`) sirven para
  desarrollo; en `app.qhawai.site` deben usarse las reales.

---

## Supuestos y preguntas abiertas

| # | Pregunta | Estado / supuesto actual |
|---|---|---|
| S-1 | Features del modelo | ✅ Confirmado (03 §5). |
| S-2 | Datos de entrada | ✅ Precipitación diaria cruda. |
| S-3 | Formato CSV SENAMHI | ✅ **Resuelto (2026-12-14):** CSV mensual real del SENAMHI (03 §4.1, `lector_senamhi.py`, fixture WAYLLAPAMPA 2026-02); el CSV diario genérico y el Excel del expediente se mantienen (03 §4.2). |
| S-4 | Predicciones precalculadas | ✅ Confirmado. |
| S-5 | Umbrales | ✅ Umbral desde el JSON del modelo; corte de alerta 0,7 configurable. |
| S-6 | Periodo de calibración SPI | ✅ 1993–2014, parámetros persistidos. |
| S-7 | Método exacto de SPI del notebook | ✅ **Resuelto (2026-12-14):** se usan los parámetros del notebook (`spi_params.json`, ADR-32) y su fórmula con la probabilidad recortada a [1e-6, 1−1e-6] (`variables_modelo.spi_gamma`). `test_variables_modelo.py` compara SPI y variables con el notebook (2005-03, 12 estaciones). El test antiguo de `CalculadorSPIGammaMLE` sigue en `skip`: ese calibrador ya no interviene. |
| S-8 | `mes_sin` / `mes_cos`: mes de t o de t+1 | ✅ **Resuelto:** mes de **t**, como el notebook (`"mes_ciclico": "t"` en `v1.json`; verificado por la paridad de S-7). |
| S-9 | Regla de completitud mensual | ✅ **Resuelto (2026-12-14):** ≥ 90 % de días válidos y **suma** de los días válidos, redondeada a 1 decimal (como el notebook; 4 295 meses). `MODO_AGREGACION=sumar` por defecto (sigue configurable). |
| S-10 | Lista oficial de las 12 estaciones | ✅ **Resuelto (2026-12-13):** códigos, nombres, distrito, latitud, longitud y altitud tomados de los metadatos SENAMHI (Exp. 2026-0016209; columnas `LON`/`LAT` en grados-minutos-segundos → decimal). Todas caen en su distrito según los límites del INEI. |
| S-11 | Versión de scikit-learn del entrenamiento | ✅ **Resuelto (2026-12-14):** el modelo se reentrenó en Qhawai con 1.9.1 (`scripts/entrenar_v1.py`, v1, mismos resultados que el notebook). Antes: fijada en `SKLEARN_VERSION=1.9.1` y en `ml-service/pyproject.toml`; el ml-service rechaza (422 `sklearn-incompatible`) un modelo cuyo JSON declare otra versión. **El modelo oficial se entrenó con 1.6.1** (Colab): para servirlo hay que reentrenarlo con 1.9.1 o fijar 1.6.1 en el ml-service. |
| S-12 | `-888` en la precipitación: ¿nulo o 0 (traza)? | ✅ **Confirmado (2026-12-13): `-888` = traza = 0.** Igual que `ml-service/entrenamiento/QhawAI_model.py`; cuadra con los 4 295 meses válidos. `VALOR_888=cero` por defecto (sigue siendo configurable). `MODO_AGREGACION` sigue en `escalar` por defecto (el script usa `sumar`; ver S-9). |
| S-13 | `anio`/`mes` de `predicciones` en `resultados_modelo.json` | ✅ **Verificado:** es el mes **t**; `spi3` es el SPI-3 de t y `clase_real` la sequía de **t+1** (coincide en todas las filas con SPI-3 de t+1 ≤ −1). En `pronostico_ene2026`, `anio`/`mes` ya es el mes objetivo. `scripts/convertir_resultados.py` lo comprueba en cada conversión. |
| S-14 | Licencia de las teselas satelitales de Esri para un plan de pago | ⏳ Para el prototipo académico se usa el servicio público con atribución. Antes de cobrar en producción: cuenta ArcGIS Location Platform (API key) o un proveedor con licencia comercial; la URL se cambia en `VITE_TESELAS_SATELITE`. |
| D-1 | ¿Qué modelo va en cada ranura? | ✅ **Resuelto (2026-12-17):** árbol (v1) en `estandar`, Random Forest (v5) en `mejor`, dos contenedores (ADR-14, ADR-37). |
| D-2 | ¿Basta con que el visitante vea **provincias + grilla** con el modelo estándar (y probabilidades numéricas por estación)? | ⏳ Supuesto: sí. |
| D-3 | ¿Básico y Pro incluyen el historial completo **de sus zonas**? | ⏳ Supuesto: sí. |
| D-4 | ¿Empresa recibe alertas (email, webhook)? | ⏳ Supuesto: no; solo API y PDF. |
| D-5 | ¿El nivel y las alertas se calculan con `riesgo_ajustado` mientras `es_sequia` sigue siendo la salida pura del modelo? | ⏳ Supuesto: sí (ADR-16). |
| D-6 | ¿El factor ENSO es único (1,15) o distinto por intensidad? ¿Se incluyen La Niña y "El Niño extraordinario" del ENFEN? | ⏳ Supuesto: 1,15 único, configurable por intensidad; solo los 4 estados pedidos. |
| D-7 | Origen: ¿dónde corre el backend y se aprueba Cloudflare Tunnel? | ✅ PC del equipo con Cloudflare Tunnel (ADR-38). |
| D-8 | Dominio del prototipo. | ✅ `qhawai.site` (`app.` frontend, `api.` backend). |
| D-9 | Límites distritales: ¿qué archivo exacto de GEO GPS Perú / INEI (año de corte)? | 🟡 **Parcial (2026-12-13):** el equipo entregó `Lim_Departamental.geojson` y `Lim_Distrital.geojson` (INEI vía GEO GPS Perú); SHA-256 en `db/geo/fuentes.sha256`. Ya los usa el mapa del frontend. Falta: año de corte y cargarlos en PostGIS (el cargador espera un shapefile). |
| D-10 | Radios de confianza (15 / 35 km) y resolución de la grilla (0,05°). | ⏳ Supuesto: esos valores, configurables. |
