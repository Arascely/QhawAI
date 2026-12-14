# 05 — Matriz de trazabilidad

Rutas de prueba relativas a `backend/` salvo que se indique otra cosa. Niveles: **U** unitario,
**I** integración (testcontainers), **A** API (TestClient con adaptadores falsos o contenedores),
**E** E2E contra `docker compose` (`tests-e2e/`), **C** carga (k6).

> Las tablas por módulo (M1–M7) conservan los nombres de prueba **planificados**; varios no existen
> con ese nombre. Los archivos reales están en «Estado de implementación» y en las secciones
> «Núcleo» y «Ciclo mensual», que sí están al día (2026-12-14).

## Estado de implementación (se actualiza al cerrar cada bloque)

| Bloque | Requisitos cubiertos | Pruebas reales |
|---|---|---|
| 2 · Esquema + seed | RF-70 (provisional), RNF-23 (esquema), SEG-39 | `backend/tests/unit/test_esquema.py`, `test_geografia.py`, `integracion/test_migraciones_seed.py` |
| 3 · Auth + RBAC | RF-30…RF-38, SEG-05…SEG-08, SEG-13, SEG-15…SEG-18, RNF-20 (base) | `unit/test_permisos.py`, `test_auth.py`, `test_seguridad.py`, `test_limitador.py`, `api/test_auth_api.py`, `api/test_matriz_permisos.py`, `integracion/test_repos_usuarios.py` |
| 4 · Predicciones, ENSO, mapa | RF-01…RF-06, RF-02b, RF-08…RF-16, RF-60…RF-65, RF-70…RF-77, RF-79, RF-80, RF-81, RNF-07, RNF-08 | `unit/test_riesgo.py`, `test_mapa.py`, `test_lector_csv.py`, `test_pipeline.py`, `api/test_publicas.py`, `integracion/test_pipeline_sql.py` |
| 5 · ml-service + modelos | RF-17…RF-24, RF-80…RF-84, SEG-01…SEG-03, SEG-10, RNF-12 | `ml-service/tests/test_integridad.py`, `test_api.py`, `test_modelos_sklearn.py`, `backend/tests/unit/test_modelos.py`, `api/test_admin_modelos.py`, `integracion/test_contrato_ml.py` |
| 6 · Suscripciones + pagos | RF-40…RF-57, RF-38 (cuota diaria), RNF-20, RNF-23, SEG-30…SEG-35 | `unit/test_suscripcion_dominio.py`, `test_suscripciones.py`, `test_firma_webhook.py`, `test_mercadopago.py`, `api/test_negocio.py`, `integracion/test_negocio_sql.py` |
| 7 · CI + carga | RNF-01…RNF-04, RNF-06, SEG-22…SEG-28 | `.github/workflows/ci.yml`, `codeql.yml`, `carga.yml`, `scripts/verificar_fijado.py`, `tests-load/*.js` |
| 8 · Frontend | RF-39 (vista pública), RF-71…RF-74 (visualización), CU-23, CU-24 | `frontend/e2e/mapa.spec.ts` (Playwright) |
| Paquete compartido | RF-10, RF-12, RNF-13 | `shared/qhawai_features/tests/*` (paridad con el notebook en `test_variables_modelo.py`) |
| 12 · Ciclo mensual | RF-08…RF-16b, RF-19b, RF-19c, RF-25, RNF-05 | ver sección «Ciclo mensual» |

## Núcleo

| Requisito | CU | Endpoint / componente | Pruebas |
|---|---|---|---|
| RF-01 | CU-01 | `GET /estaciones` | A `tests/api/test_estaciones.py` |
| RF-02, RF-02b | CU-02 | `GET /estaciones/{id}/spi[/historico]` | U `test_consultar_spi.py` · A `test_spi.py` |
| RF-03 | CU-03 | `GET /predicciones` | A `test_predicciones.py` (no llama al `PredictorPort`) |
| RF-04 | CU-04 | `GET /predicciones/{estacion_id}` | A `test_predicciones_por_plan.py` |
| RF-05, RF-06 | CU-03, CU-07 | `Prediccion`, `Alerta` | U `test_prediccion.py`, `test_alerta.py` |
| RF-08, RF-08b, RF-09 | CU-06 | `lector_senamhi.py`, `lector_csv.py`, `lector_historico.py`, `POST /admin/datos[/previsualizar]` | U `test_ciclo_mensual.py`, `test_lector_csv.py` · I `test_pipeline_sql.py` |
| RF-10 | CU-06 | `shared/qhawai_features/agregacion.py` | U `shared/.../test_agregacion.py`, `test_ciclo_mensual.py` |
| RF-11, RF-12 | CU-06 | `importar_parametros_spi`, `variables_modelo.spi_gamma` | U `shared/.../test_variables_modelo.py`, `test_pipeline.py` · I `test_pipeline_sql.py` |
| RF-13, RF-14 | CU-07 | `GenerarPredicciones` (t+1 + escenarios) | U `test_pipeline.py`, `test_ciclo_mensual.py` · I `test_pipeline_sql.py`, `test_migraciones_seed.py` (checks de horizonte) |
| RF-16b | CU-29 | `PrediccionRepository.verificar`, `GET /desempeno` | U `test_ciclo_mensual.py` · I `test_pipeline_sql.py` |
| RF-19b, RF-25 | CU-30 | `ServicioModelos.reentrenar`, `POST /model/train` | U `test_ciclo_mensual.py` · I `test_pipeline_sql.py`, `test_contrato_ml.py` (escribe versión nueva, no sobrescribe) |
| RF-19c | CU-29 | `GET /desempeno`, `paginas/Operacion.tsx` | U `test_ciclo_mensual.py` |
| RF-15 | CU-06, CU-07 | `CachePort`, `CdnPort` | I `test_cache_redis.py` |
| RF-16 | CU-06 | `carga_datos` | I `test_repositorio_cargas.py` |
| RF-17…RF-19 | CU-08, CU-09 | `/admin/modelos*` | A `test_admin_modelos.py` · I `test_cliente_ml.py` |
| RF-20…RF-24 | CU-07, CU-09 | ml-service | `ml-service/tests/test_predict.py`, `test_model_info.py`, `test_integridad.py`, `test_reload.py`, `test_modelos_sklearn.py` |

## M1 · Usuarios y roles

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-30, RF-31 | CU-10, CU-11 | `RegistrarUsuario`, `VerificarEmail` | U `test_registrar_usuario.py` · A `test_auth.py` · E `test_flujo_cuenta.py` |
| RF-32, RF-35 | CU-12 | `ResolutorPermisos`, `principal_actual` | U `test_resolutor_permisos.py` · A `test_matriz_permisos.py` |
| RF-33, RF-34 | CU-12, CU-13 | `RenovarSesion`, `CerrarSesion` | U `test_renovar_sesion.py` · E `test_flujo_cuenta.py` |
| RF-36 | — | CLI `crear-owner` | A `test_matriz_permisos.py` (ninguna ruta crea un owner) |
| RF-37 | — | `/cuenta` | A `test_cuenta.py` |
| RF-38 | CU-14 | `/cuenta/api-keys`, `AutenticarApiKey` | U `test_api_keys.py` · A `test_api_keys.py` |
| RF-39 | CU-23 | rutas públicas | A `test_cabeceras_cache.py`, `test_mapa.py` |

## M2 · Planes y suscripciones

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-40 | — | `GET /planes` | A `test_planes.py` |
| RF-41, RF-44 | CU-15 | `CrearSuscripcion` | U `test_crear_suscripcion.py` · A `test_suscripciones.py` |
| RF-42, RF-45 | CU-15, CU-16 | `Suscripcion` | U `test_suscripcion.py` · I `test_repos_suscripciones.py` |
| RF-43 | CU-18 | `RevisarVencimientos` | U `test_revisar_vencimientos.py` · I advisory lock |
| RF-46 | CU-17 | `CambiarZonas` | U `test_cambiar_zonas.py` |
| RF-47, RF-49 | CU-19 | `NotificarAlertasZona` | U `test_notificar_alertas.py` · E `test_flujo_suscripcion.py` |
| RF-48 | CU-28 | `/admin/negocio/metricas` | A `test_metricas_negocio.py` |

## M3 · Pagos

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-50, RF-51 | CU-20 | `PagoPort`, `IniciarPago` | U `test_pago.py` · I `test_adaptador_mercadopago.py` |
| RF-52 | CU-21 | `verificar_firma` | U `test_firma_mercadopago.py` · A `test_webhooks.py` |
| RF-53…RF-55 | CU-21 | `ProcesarWebhookPago` | U `test_procesar_webhook.py` · I `test_pagos_concurrencia.py` · E `test_flujo_pago.py` |
| RF-56 | — | esquema `pago` | I revisión del esquema (sin columnas de tarjeta) |
| RF-57 | — | `ConciliarPagos` | U `test_conciliar_pagos.py` |

## M4 · El Niño

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-60, RF-65 | CU-22 | `/admin/enso`, `/enso` | A `test_enso.py` |
| RF-61, RF-62 | CU-07, CU-22 | `AjusteENSO` | U `test_ajuste_enso.py`, `test_ajuste_enso_propiedades.py` |
| RF-63 | CU-01…04 | respuestas de predicción | A `test_predicciones.py` |
| RF-64 | CU-22 | `RegistrarEstadoENSO` | U `test_registrar_enso.py` · E `test_flujo_enso.py` |

## M5 · Mapa

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-70 | — | `db/geo/cargar_limites.sh` | I `test_geografia.py` |
| RF-71, RF-73, RF-74 | CU-23 | `InterpoladorIDW`, `/mapa/provincias`, `/mapa/grilla` | U `test_interpolador_idw.py`, `test_agregador_zonas.py` · A `test_mapa.py` · C `tests-load/mapa.js` |
| RF-72, RF-76, RF-77 | CU-24 | `/mapa/distritos`, `/zonas*` | A `test_zonas.py` |
| RF-75, RF-79 | CU-26 | `PrecalcularMapa` | U `test_precalcular_mapa.py` · I `test_capa_mapa.py` · E `test_flujo_mapa.py` |
| RF-78 | CU-25 | `GenerarReportePdf` | A `test_reportes.py` |

## M7 · Ranuras y métricas

| Requisito | CU | Componente | Pruebas |
|---|---|---|---|
| RF-80, RF-81 | CU-07, CU-09 | `asignacion_modelo`, `PredictorPort` por ranura | U `test_ranuras.py`, `test_generar_predicciones.py` · A `test_predicciones_por_plan.py` |
| RF-82 | CU-27 | `EvaluadorPredicciones` | U `test_evaluador.py` · A `test_metricas_modelo.py` |
| RF-83, RF-84 | CU-09 | historial y sincronización | A `test_admin_modelos.py` |

## No funcionales y seguridad

| Requisito | Pruebas |
|---|---|
| RNF-01…03 | C `tests-load/predicciones.js`, `mapa.js` |
| RNF-04, RNF-06 | `.github/workflows/ci.yml` |
| RNF-05 | U `backend/tests/unit/test_arquitectura.py` (dominio, aplicación y `shared`) |
| RNF-07 | I `test_cache_caida.py` |
| RNF-08, SEG-37 | A `test_cabeceras_cache.py` |
| RNF-12 | I `test_contrato_ml.py` |
| RNF-13 | U `shared/qhawai_features/tests/test_variables_modelo.py` · `scripts/entrenar_v1.py` (ADR-36) |
| RNF-20, SEG-35, SEG-36 | U `test_limitador.py` · I `test_limitador_redis.py` · A `test_rate_limit.py` · C `rate_limit.js` |
| RNF-21 | Manual `docs/cloudflare.md` |
| RNF-22 | E `test_varnish.py` |
| RNF-23 | I `test_repos_suscripciones.py` (lock) |
| RNF-24 | U `test_precalcular_mapa.py::test_rendimiento` |
| RNF-26 | E `tests-e2e/` completo en CI |
| SEG-01…03 | `ml-service/tests/test_integridad.py` |
| SEG-04…09, 11, 13, 15…18 | A `test_auth.py`, `test_matriz_permisos.py`, `test_cabeceras.py`, `test_logs.py` |
| SEG-20…28 | `.github/` (workflows, dependabot, CodeQL), `SECURITY.md`, `scripts/verificar_fijado.py`, `scripts/configurar_firma.sh`, `scripts/configurar_proteccion.sh` |
| SEG-30…34 | U `test_firma_mercadopago.py` · A `test_webhooks.py` |
| SEG-39 | I `test_geografia.py` (hash incorrecto → aborta) |

## Frontend con resultados reales y mapa satelital (2026-12-13)

| Requisito | Componente | Pruebas |
|---|---|---|
| Resultados del modelo final en la app (ADR-30) | `scripts/convertir_resultados.py`, `frontend/src/data/fuente.ts` | Validaciones del script (estaciones, S-13, ROC-AUC) · E `app.spec.ts` (Predicción, Modelos, Históricos) |
| Mapa satelital solo en planes de pago, OSM para todos (ADR-31) | `frontend/src/componentes/MapaEstaciones.tsx`, `frontend/src/auth/planes.ts` | E `mapa: plan Gratis…`, `mapa: plan de pago…` |
| Estaciones coloreadas por probabilidad y límites del INEI | `MapaEstaciones.tsx`, `scripts/generar_mapa_ayacucho.py` | E `administrador: … colorea las 12 estaciones por probabilidad` |
| Plan por usuario (gestión y perfil) | `servicioAuth.ts`, `paginas/Cuenta.tsx` | E `Gestión de usuarios…`, `menú de usuario…` |

## Ciclo mensual de datos y predicción (2026-12-14)

| Requisito | Componente | Pruebas |
|---|---|---|
| Carga CSV SENAMHI con resumen previo (admin), validaciones y SHA-256 | `adaptadores/entrada/lector_senamhi.py`, `CargarDatos.previsualizar`, `POST /admin/datos/previsualizar` | U `test_ciclo_mensual.py` (fixture WAYLLAPAMPA 2026-02) |
| Agregación mensual ≥ 90 % y suma, `origen=carga` (S-9) | `shared/qhawai_features/agregacion.py`, `CargarDatos` | U `test_agregacion.py`, `test_ciclo_mensual.py` |
| SPI-3/6 con parámetros fijos (ADR-32) | `variables_modelo.spi_gamma`, `importar_parametros_spi` | U `test_variables_modelo.py`, `test_pipeline.py` |
| Verificación de predicciones previas | `PrediccionRepository.verificar` | U `test_ciclo_mensual.py` · I `test_pipeline_sql.py` |
| Predicción t+1 con 17 variables + escenarios t+2/t+3 (ADR-34) | `variables_modelo.py`, `GenerarPredicciones` | U `test_variables_modelo.py` (paridad con el notebook), `test_pipeline.py` |
| Desempeño real (F1, recall, exactitud balanceada) | `GET /desempeno`, `frontend/src/paginas/Operacion.tsx` | U `test_ciclo_mensual.py` · recorrido manual en modo API |
| Reentrenamiento con versionado y regla de F1 (ADR-33) | `ml-service/.../entrenamiento.py`, `POST /model/train`, `POST /admin/modelos/reentrenar` | U `test_ciclo_mensual.py` · I `test_contrato_ml.py`, `test_pipeline_sql.py` |
| Migración `0002_ciclo_mensual` | `db/migraciones/versions/0002_ciclo_mensual.py` | U `test_esquema.py` · I `test_migraciones_seed.py` (escrita; se ejecuta en CI/Docker) |
| `-888` = 0 solo en la lluvia | `lector_senamhi.py`, `lector_csv.py`, `lector_historico.py` | U `test_ciclo_mensual.py`, `test_lector_csv.py` |
| Modelo servido = notebook (ADR-36) | `scripts/entrenar_v1.py`, `ml-service/models/v1.*` | Comprobaciones del script (F1, ROC-AUC, probabilidades, enero 2026) |
| Frontend en modo API (ADR-35) | `frontend/src/auth/SesionContext.tsx`, `backend/datosApi.ts` | E `app.spec.ts` (modo demo) · recorrido manual con `scripts/servidor_local.py` |
