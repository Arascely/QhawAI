# QhawAI — Especificaciones (Spec-Driven Development)

> *Qhawai* (quechua): "mirar, observar".
> Plataforma web que muestra y predice sequía meteorológica para 12 estaciones SENAMHI de Ayacucho.

Esta carpeta es la **fuente de verdad** del sistema. El código se escribe *a partir de* estas
especificaciones y las pruebas verifican su cumplimiento. Si el comportamiento cambia, primero se
actualiza la spec (vía PR) y luego el código.

## Índice

| Archivo | Contenido |
|---|---|
| [01-requisitos.md](01-requisitos.md) | Requisitos funcionales (RF) y no funcionales (RNF) con criterios de aceptación |
| [02-casos-de-uso.md](02-casos-de-uso.md) | Actores, diagrama y casos de uso detallados (CU) |
| [03-modelo-de-datos.md](03-modelo-de-datos.md) | Dominio, agregación diaria→mensual, SPI, esquema relacional, CSV, features |
| [04-decisiones.md](04-decisiones.md) | Decisiones de arquitectura (ADR) y supuestos pendientes |
| [05-trazabilidad.md](05-trazabilidad.md) | Matriz RF ↔ CU ↔ endpoint ↔ prueba |
| [06-seguridad.md](06-seguridad.md) | Requisitos de seguridad de la aplicación y de la cadena de suministro |
| [07-arquitectura.md](07-arquitectura.md) | C4 (contexto, contenedores, componentes), capas hexagonales y modelo de dominio |
| [openapi/backend.yaml](openapi/backend.yaml) | Contrato OpenAPI 3.1 de la API principal |
| [openapi/ml-service.yaml](openapi/ml-service.yaml) | Contrato OpenAPI 3.1 del servicio de inferencia |

### Módulos

| Módulo | Contenido |
|---|---|
| [M1 Usuarios y roles](modulos/M1-usuarios-roles.md) | RBAC con scopes, JWT + refresh, verificación de email, API keys |
| [M2 Planes y suscripciones](modulos/M2-planes-suscripciones.md) | Planes, feature flags, ciclo de vida, job de vencimientos, alertas, métricas de negocio |
| [M3 Pagos](modulos/M3-pagos.md) | `PagoPort`, Mercado Pago sandbox / FakePago, webhook HMAC, idempotencia |
| [M4 Ajuste El Niño](modulos/M4-ajuste-enso.md) | Estado ENSO, `riesgo_ajustado`, recálculo |
| [M5 Mapa de Ayacucho](modulos/M5-mapa-ayacucho.md) | Límites INEI en PostGIS, IDW, confianza, snapshots, PDF |
| [M6 Infraestructura](modulos/M6-infraestructura.md) | Cloudflare, Varnish, Redis, rate limiting, despliegue |
| [M7 Ranuras de modelo](modulos/M7-ranuras-modelo-metricas.md) | Modelos `estandar` / `mejor`, métricas de modelo |

## Glosario

| Término | Definición |
|---|---|
| **SPI-k** | Índice de Precipitación Estandarizado con ventana de *k* meses (McKee et al., 1993). Se calculan SPI-3 y SPI-6. |
| **Sequía** | Mes con **SPI-3 ≤ −1,0** en una estación. Es la variable objetivo del modelo. |
| **Periodo de calibración** | 1993-01 a 2014-12. Los parámetros gamma del SPI se ajustan **solo** con este periodo y se guardan. |
| **Periodo útil** | Desde 1993-01 hasta el último mes con datos (entrenamiento usó hasta 2025). |
| **Mes t / t+1** | `t` = último mes con datos (fecha base); `t+1` = mes objetivo de la predicción. |
| **Mes nulo** | Mes cuya precipitación no se calcula por tener pocos días válidos. |
| **Predicción** | Probabilidad de sequía en t+1 y clase binaria según el **umbral del modelo** (leído de su JSON). |
| **Modelo / versión** | `Pipeline` scikit-learn (escalador + clasificador) en `ml-service/models/{version}.pkl` + `{version}.json`. |
| **Alerta** | Registro generado cuando el `nivel_riesgo` de una predicción es `vigilancia` o `alerta`. |
| **Riesgo ajustado** | `min(1, probabilidad_modelo × factor)` cuando hay El Niño activo; si no, igual a la probabilidad del modelo. |
| **Ranura** | `estandar` o `mejor`: qué versión de modelo ve cada plan. |
| **Zona** | Distrito de Ayacucho (ubigeo de 6 dígitos) al que se suscribe un usuario. |
| **Confianza** | `alta`, `media` o `baja` según la distancia a la estación más cercana. |
| **Owner** | Dueño de la plataforma (antes llamado "admin"). |

## Categorías SPI (McKee)

| Rango SPI | Categoría (`categoria_spi`) |
|---|---|
| ≥ 2,0 | `extremadamente_humedo` |
| 1,5 a 1,99 | `muy_humedo` |
| 1,0 a 1,49 | `moderadamente_humedo` |
| −0,99 a 0,99 | `normal` |
| −1,0 a −1,49 | `sequia_moderada` |
| −1,5 a −1,99 | `sequia_severa` |
| ≤ −2,0 | `sequia_extrema` |

## Convenciones

- Nombre del producto: **QhawAI**. Identificadores técnicos en minúsculas (`qhawai`).
- Identificadores de dominio en **español** (`Estacion`, `fecha_objetivo`, `es_sequia`).
- Fechas mensuales: siempre el **primer día del mes** (`2024-03-01`); en la API, `YYYY-MM`.
- Coordenadas: WGS84 (EPSG:4326), GeoJSON `[lon, lat]`.
- Errores HTTP: `application/problem+json` (RFC 9457).
- IDs: `RF-xx`, `RNF-xx`, `SEG-xx`, `CU-xx`, `ADR-xx`.
