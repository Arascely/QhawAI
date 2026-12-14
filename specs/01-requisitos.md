# 01 — Requisitos

Prioridad (MoSCoW): **M** = Must, **S** = Should, **C** = Could.
El detalle de cada módulo (flujos, tablas, pruebas) está en [modulos/](modulos/). Los requisitos
de seguridad están en [06-seguridad.md](06-seguridad.md) (`SEG-xx`).

## 1. Requisitos funcionales — núcleo (datos, SPI, predicción)

### Consulta pública (sin autenticación, cacheable por el CDN)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-01 | M | Listar las estaciones en **GeoJSON** con su último SPI-3 y su última predicción (ranura `estandar`). | `GET /estaciones` → `FeatureCollection` con las **12 estaciones activas** (sin Lampa, Lucanas, Pauza ni Chilcayoc). Cada `Feature` es un `Point` con `codigo`, `nombre`, `provincia`, `distrito`, `altitud_m`, `ultimo_spi`, `ultima_prediccion` (con `probabilidad_modelo`, `riesgo_ajustado`, `ajuste_enso_aplicado`, `nivel_riesgo`). |
| RF-02 | M | Serie SPI-3/6 pública **limitada a los últimos 12 meses**. | `GET /estaciones/{id}/spi?escala=3\|6`. 404 si la estación no existe. Para el historial completo, ver RF-02b. |
| RF-02b | M | Serie SPI completa. | `GET /estaciones/{id}/spi/historico?escala&desde&hasta` con el scope `historico:completo`. Rango máximo de 600 meses; `desde > hasta` → 422. |
| RF-03 | M | Predicciones de todas las estaciones para un mes objetivo (ranura `estandar`). | `GET /predicciones?fecha=YYYY-MM`. Sin `fecha` → el mes más reciente. **Nunca llama al ml-service.** |
| RF-04 | M | Historial de predicciones de una estación. | `GET /predicciones/{estacion_id}` con el scope `historico:completo`; incluye `observado`. La ranura depende de `modelo:mejor`. |
| RF-05 | M | Campos de cada predicción. | `probabilidad_modelo`, `riesgo_ajustado`, `ajuste_enso_aplicado`, `enso`, `es_sequia`, `nivel_riesgo`, `umbral`, `modelo_version`, `fecha_base`, `fecha_objetivo`. |
| RF-06 | S | Alertas por estación. | Una `Alerta` si `nivel_riesgo ∈ {vigilancia, alerta}` (calculado con `riesgo_ajustado`). Se cierra cuando se conoce el SPI-3 observado (⏳ pendiente: la verificación RF-16b ya guarda el real, falta cerrar la alerta). Solo t+1 genera alertas. |

### Ingesta y procesamiento (owner)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-07 | M | Autenticación. | Ver M1 (RF-30…RF-39). |
| RF-08 | M | Carga de **datos diarios** desde CSV (scope `datos:cargar`). | ≤ 10 MB. Dos formatos (03 §4): el **CSV mensual del SENAMHI** (una estación, un mes; la primera línea da código y periodo) y el CSV diario genérico. `S/D` → nulo; `-888` → **0 solo en la precipitación** (traza, S-12) y nulo en temperatura y humedad. Las filas inválidas (fecha fuera del periodo, repetida o valor fuera de rango) se rechazan con número de fila y motivo; *upsert* por `(estacion, fecha)`; si todas son inválidas → 422. |
| RF-08b | M | Resumen antes de confirmar. | `POST /admin/datos/previsualizar` no guarda nada: estación, periodo, días con lluvia válida y mínimo exigido, días `S/D`, valores `-888`, lluvia del mes, medias de temperatura y humedad, rechazos, `duplicado` y si reemplaza un mes ya guardado. |
| RF-09 | M | Rechazar archivos ya cargados. | SHA-256 del archivo; si ya existe → 409 con el `carga_id` previo. |
| RF-10 | M | Agregación diaria → mensual por días válidos. | Se recalcula desde la BD; `dias_validos / dias_en_mes < MIN_FRACCION_DIAS_VALIDOS` (0,9) → mes nulo; si no, **suma** de los días válidos redondeada a 1 decimal (S-9). Se guarda el `origen` (`historico` o `carga`). |
| RF-11 | M | Parámetros SPI-3/6 **fijos** del ajuste 1993–2014 (ADR-32). | Se importan una vez desde `spi_params.json` (`qhawai importar-parametros-spi`) por estación × escala × mes. **Nunca se reajustan** al cargar meses nuevos; sin parámetros, la carga se rechaza (`sin-parametros-spi`). |
| RF-12 | M | Cálculo SPI con los parámetros guardados. | `Φ⁻¹(q + (1−q)·G(x))` con la probabilidad recortada a `[1e-6, 1−1e-6]` (como el notebook); sin SPI si la ventana tiene meses nulos. La tabla `spi` guarda el valor acotado a ±3,5 solo para mostrarlo; las variables del modelo usan el valor sin acotar. |
| RF-13 | M | Predicciones tras cada carga. | Para **ambas ranuras** (M7), con el ajuste ENSO (M4) y el precálculo del mapa (M5), con `fecha_base` = periodo cargado. **t+1** es el pronóstico del modelo; **t+2 y t+3** se guardan como **escenario** (lluvia futura = climatología ≤ 2014; ADR-34) y nunca generan alertas ni entran al desempeño. Si el ml-service no responde → `predicciones: "pendientes"`. |
| RF-14 | S | Regeneración bajo demanda. | `POST /admin/predicciones/generar`. |
| RF-15 | M | Invalidación de caché. | Redis y purga del CDN tras cualquier escritura que afecte a lecturas públicas. |
| RF-16 | S | Auditoría de cargas. | `carga_datos` con el usuario, el SHA-256 y los conteos. |
| RF-16b | M | Verificar predicciones anteriores. | Al conocerse el SPI-3 real de un mes, cada predicción con ese `fecha_objetivo` guarda `spi3_real`, `sequia_real` (SPI-3 ≤ −1), `acierto` y `verificado_en`. ⏳ Cerrar la alerta asociada (RF-06) aún no está implementado. |

### Modelos (owner) — ver [M7](modulos/M7-ranuras-modelo-metricas.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-17 | M | Registrar una versión con los SHA-256 de `.pkl` y `.json`. | `POST /admin/modelos`; versión duplicada → 409. |
| RF-18 | M | Activar una versión **en una ranura** (`estandar` o `mejor`). | El backend llama a `/model/reload` del contenedor de esa ranura con los hashes; si lo acepta, se actualiza `asignacion_modelo`; opcionalmente regenera. |
| RF-19 | S | Consultar modelos y su sincronización. | `GET /admin/modelos`, `GET /admin/modelo` (por ranura). |
| RF-19b | M | Reentrenar con versionado (ADR-33). | `POST /admin/modelos/reentrenar` (`modelos:gestionar`, solo a pedido del owner): entrena con 1993–2014 + meses ≥ 2026, elige algoritmo y umbral en 2015–2019, evalúa en 2020–2025 (intacto). Registra la versión siguiente (`vN`) con sus SHA-256 y la activa en `estandar` **solo si su F1 en prueba no es menor** que el del modelo activo. |
| RF-19c | M | Desempeño real (público). | `GET /desempeno?desde=YYYY-MM` (por defecto 2026-01): predicho vs. real de las predicciones t+1 verificadas, con F1, recall, precisión, exactitud balanceada y matriz; los escenarios se informan aparte. |

### Servicio de inferencia (red interna)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-20 | M | Predicción en lote. | `POST /predict` con 1..100 instancias; 422 si hay features faltantes o sobrantes. |
| RF-21 | M | Información del modelo. | `GET /model/info`. |
| RF-22 | M | Verificación SHA-256 antes de `joblib.load`. | Si no coincide → 422 y se conserva el modelo anterior. |
| RF-23 | M | Cambio atómico de modelo. | Se valida el JSON, `predict_proba` y la versión de scikit-learn. |
| RF-24 | M | Cualquier clasificador scikit-learn. | Logística, árbol o Random Forest como `Pipeline` (el modelo final del notebook es un árbol, umbral 0,55, 17 variables). |
| RF-25 | M | Entrenar una versión nueva. | `POST /model/train` (`X-Token-Interno`): repite el procedimiento del notebook, escribe `{version}.pkl` + `.json` y devuelve métricas por conjunto y los SHA-256; nunca sobrescribe una versión existente. No la activa. |

## 2. Requisitos funcionales — módulos de negocio

### M1 · Usuarios y roles — [detalle](modulos/M1-usuarios-roles.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-30 | M | Registro con email y contraseña para los roles `agricultor` y `empresa`. | `POST /auth/registro` → 202 siempre (no revela si el email existe); Argon2id; política de contraseñas. |
| RF-31 | M | Verificación de email **simulada**. | El token (sha256 en BD, 24 h, un solo uso) se "envía" por `NotificacionPort` (log). Sin verificar, el único scope es `cuenta`. |
| RF-32 | M | Login con JWT de 15 min y scopes. | Claims `sub`, `rol`, `scope`, `plan`, `zonas`, `aud`, `iss`, `exp`, `jti`. |
| RF-33 | M | Refresh token con rotación. | Cookie `HttpOnly; Secure; SameSite=Strict; Path=/auth`; reusar un token ya usado revoca toda la familia. |
| RF-34 | M | Logout. | Revoca la familia del refresh token. |
| RF-35 | M | Autorización por scopes. | Toda ruta declara sus scopes o `publica=True`; falta el token → 401; falta el scope → 403; ubigeo fuera de `zonas` → 403. |
| RF-36 | M | Owner solo por CLI. | No existe ningún endpoint que cree o promueva a un owner. |
| RF-37 | S | Perfil. | `GET/PATCH /cuenta` (teléfono E.164, canal de alertas). |
| RF-38 | M | API keys para Empresa. | Crear (el secreto se muestra una vez), listar (solo el prefijo) y revocar; se guarda solo el sha256; funcionan solo con el plan Empresa activo; máximo 5. |
| RF-39 | M | Visitante con datos limitados. | Sin detalle distrital ni historial completo (matriz de M5 §3). |

### M2 · Planes y suscripciones — [detalle](modulos/M2-planes-suscripciones.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-40 | M | Catálogo de planes. | `GET /planes`: Gratis (0), Agricultor Básico (S/ 5), Agricultor Pro (S/ 15), Empresa (S/ 150), con sus capacidades. |
| RF-41 | M | Crear una suscripción. | `POST /suscripciones {plan, zonas}` → `pendiente` + pago + `checkout_url`. Valida el rol, `max_zonas` y el email verificado. |
| RF-42 | M | Máquina de estados. | `pendiente → activa → vencida`, `→ cancelada`; como máximo una activa y una pendiente por usuario (índices parciales). |
| RF-43 | M | Job de vencimientos. | Cada hora: vence las activas, cancela las pendientes de más de 48 h, avisa 3 días antes; un advisory lock evita ejecuciones dobles. |
| RF-44 | M | Capacidades por plan (feature flags). | Las capacidades del plan se traducen en scopes del JWT; cambiarlas en la tabla `plan` no requiere desplegar código. |
| RF-45 | M | Renovación y cambio de plan. | Renovar: `fin = max(fin, ahora) + 30 d`. Cambiar de plan: la activa anterior se cancela sin prorrateo. |
| RF-46 | S | Cambio de zonas. | Una vez por periodo. |
| RF-47 | M | Alertas SMS/WhatsApp **simuladas**. | `NotificacionPort` con adaptador de consola; idempotentes por (suscripción, zona, fecha, nivel); se reenvía si sube el nivel. |
| RF-48 | M | Métricas de negocio (owner). | Suscriptores por plan, MRR, ingresos, altas, vencidas, churn, conversión. |
| RF-49 | S | Historial de notificaciones. | `GET /cuenta/notificaciones`. |

### M3 · Pagos simulados — [detalle](modulos/M3-pagos.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-50 | M | `PagoPort` con dos adaptadores: `MercadoPagoSandbox` y `FakePago` (por defecto). | Se eligen con `PAGO_PROVEEDOR`. |
| RF-51 | M | Crear la preferencia y redirigir. | El monto lo pone el servidor; `external_reference` = UUID; no se envían datos personales. |
| RF-52 | M | Webhook firmado. | HMAC-SHA256 sobre el manifiesto `id;request-id;ts`, comparación en tiempo constante, ventana de 300 s; firma inválida → 401. |
| RF-53 | M | Confirmar con la API del proveedor. | El estado, el monto, la moneda y la referencia se toman de `GET /v1/payments/{id}`, no del cuerpo del webhook. |
| RF-54 | M | Idempotencia. | `UNIQUE (proveedor, id_solicitud)`, `UNIQUE id_pago_proveedor`, `aplicado_en`, `FOR UPDATE`, transiciones monótonas. |
| RF-55 | M | Activar o extender la suscripción. | Al aprobarse; un reembolso la cancela. |
| RF-56 | M | Sin datos de tarjeta. | Ninguna columna guarda datos de tarjeta ni del pagador. |
| RF-57 | S | Conciliación. | Job cada 15 min sobre los pagos pendientes de más de 15 min. |

### M4 · Ajuste por El Niño — [detalle](modulos/M4-ajuste-enso.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-60 | M | Registro del estado ENSO mensual (owner). | `PUT /admin/enso/{mes}` con `condicion ∈ {neutral, nino_debil, nino_moderado, nino_fuerte}`, ICEN, comunicado y URL; fuente por defecto "ICEN - ENFEN". |
| RF-61 | M | Regla de ajuste. | Con El Niño: `riesgo_ajustado = min(1, p × factor)`; factor configurable (1,15). Sin El Niño: `riesgo_ajustado = p`. |
| RF-62 | M | Mes efectivo. | El de `fecha_objetivo`; si no hay, el registro más reciente dentro de 2 meses; si no, neutral. |
| RF-63 | M | Persistencia y exposición. | Se guardan `probabilidad_modelo`, `riesgo_ajustado`, `ajuste_enso_aplicado`, `factor_enso`, `condicion_enso`, y se exponen en todas las respuestas de predicción y de mapa. |
| RF-64 | M | Recalcular al cambiar el ENSO. | Sin llamar al ml-service: se actualizan las predicciones de la ventana, las alertas, el mapa, la caché y el CDN. |
| RF-65 | S | Consulta pública. | `GET /enso`. |

### M5 · Mapa de Ayacucho — [detalle](modulos/M5-mapa-ayacucho.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-70 | M | Límites oficiales en PostGIS. | Distritos y provincias de Ayacucho (INEI vía GEO GPS Perú), verificados por SHA-256, válidos (`ST_IsValid`), en EPSG:4326. |
| RF-71 | M | Coroplético por provincia (público). | `GET /mapa/provincias?fecha` con `riesgo` (promedio por área), `riesgo_max`, `nivel_riesgo`, `confianza`. |
| RF-72 | M | Coroplético por distrito (privado). | `GET /mapa/distritos?fecha` filtrado por las zonas del token; ranura según el plan. |
| RF-73 | M | Grilla IDW (pública). | `GET /mapa/grilla?fecha&formato=geojson\|matriz`; IDW con p = 2 sobre las 12 estaciones; resolución de 0,05°; menos de 3 estaciones → `insuficiente`. |
| RF-74 | M | Confianza por distancia. | alta ≤ 15 km, media ≤ 35 km, baja > 35 km (configurable). |
| RF-75 | M | Precálculo y caché. | Snapshots en `capa_mapa` + Redis + ETag sha256; Cache-Control para Cloudflare; purga del CDN tras cada precálculo. |
| RF-76 | M | Detalle e historial de una zona. | `GET /zonas/{ubigeo}` y `/historial` solo para zonas propias (o `zonas:todas`). |
| RF-77 | S | Catálogo de distritos. | `GET /zonas` (para elegir zonas al suscribirse). |
| RF-78 | M | Reporte PDF (Empresa). | `GET /reportes/zonas.pdf` con mapa, tabla, ENSO, versión del modelo y nota metodológica; 10 por hora. |
| RF-79 | S | Precálculo manual. | `POST /admin/mapa/precalcular`. |

### M7 · Ranuras y métricas de modelo — [detalle](modulos/M7-ranuras-modelo-metricas.md)

| ID | P | Requisito | Criterios de aceptación |
|---|---|---|---|
| RF-80 | M | Dos ranuras activas (`estandar`, `mejor`). | Una versión puede ocupar ambas; si `mejor` está vacía, se usa `estandar`. |
| RF-81 | M | Predicción por ranura. | Las predicciones se generan para cada versión distinta asignada; la respuesta usa la ranura que corresponde al plan. |
| RF-82 | M | Métricas de modelo (owner). | Offline (del JSON) y en operación (confusión, precisión, recall, F1, Brier, ROC-AUC) por versión, y comparación con el riesgo ajustado. |
| RF-83 | S | Historial de asignaciones. | `asignacion_modelo_historial`. |
| RF-84 | S | Sincronización por ranura. | `GET /admin/modelo` compara cada contenedor con la BD. |

## 3. Requisitos no funcionales

| ID | Categoría | Requisito | Verificación |
|---|---|---|---|
| RNF-01 | Rendimiento | p95 < 500 ms en lecturas públicas **y autenticadas** (`/mapa/*`, `/zonas/*`, `/predicciones`). | k6 |
| RNF-02 | Carga | 100 usuarios concurrentes, error < 1 %. | k6, 5 min |
| RNF-03 | Estrés | Punto de quiebre y recuperación. | k6, rampa hasta 400 VUs |
| RNF-04 | Calidad | Cobertura ≥ 70 % por servicio. | `--cov-fail-under=70` |
| RNF-05 | Mantenibilidad | Hexagonal: el dominio no importa infraestructura; la aplicación no importa adaptadores. | `backend/tests/unit/test_arquitectura.py` |
| RNF-06 | Mantenibilidad | `ruff` sin errores; tipado. | CI |
| RNF-07 | Caché | Redis con TTL configurable; si Redis cae, se sirve desde PostgreSQL. | Integración |
| RNF-08 | CDN | `public` + ETag en las rutas públicas; `private, no-store` en todo lo autenticado; **una URL = una sola variante**. | `test_cabeceras_cache.py` |
| RNF-09 | Disponibilidad | `/health` y `/health/ready` en todos los servicios. | Healthchecks |
| RNF-10 | Observabilidad | Logs JSON con `request_id`, sin secretos ni datos personales (teléfonos y emails enmascarados). | `test_logs.py` |
| RNF-11 | Portabilidad | `docker compose --profile dev up` levanta todo. | README + CI |
| RNF-12 | Intercambiabilidad | Cambiar de modelo no toca el backend. | Contrato con dos modelos |
| RNF-13 | Reproducibilidad | SPI y las 17 variables coherentes con el notebook (± 0,01); el modelo servido reproduce sus resultados. | `shared/.../test_variables_modelo.py` (paridad con el notebook) · `scripts/entrenar_v1.py` |
| RNF-20 | Rate limiting | Límite por plan, por API key y por IP, con GCRA en Redis; 429 + `Retry-After` + `RateLimit-*`. | `test_rate_limit.py`, k6 |
| RNF-21 | CDN | DNS, SSL Full (strict) y CDN en Cloudflare; subdominio `api.`; reglas de bypass para rutas autenticadas. | Checklist en `docs/cloudflare.md` |
| RNF-22 | Caché HTTP local | Varnish opcional (perfil `varnish`) que no cachea solicitudes autenticadas. | `test_varnish.py` |
| RNF-23 | Jobs | Jobs idempotentes y con exclusión mutua (advisory lock). | Integración |
| RNF-24 | Precálculo | El precálculo de los mapas de un mes y dos ranuras tarda < 10 s. | Prueba de rendimiento en CI |
| RNF-25 | Privacidad | Datos personales mínimos (email, nombre, teléfono); nada se envía al proveedor de pagos. | Revisión + pruebas |
| RNF-26 | E2E | Los flujos completos (cuenta, suscripción, pago, ENSO, mapa) se prueban contra `docker compose`. | `tests-e2e/` en CI |

## 4. Restricciones

- Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL 16 + PostGIS, Redis, Docker.
- Frontend React (ADR-35): consulta, carga mensual, desempeño y reentrenamiento contra la API. Las
  pantallas de suscripción, pago, ENSO, API keys y mapa distrital quedan como trabajo futuro.
- Pagos y notificaciones **simulados**: no se cobra dinero real ni se envían SMS o WhatsApp reales.
- 12 estaciones SENAMHI de Ayacucho; datos de entrada diarios; análisis mensual.
