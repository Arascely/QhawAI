# M7 — Ranuras de modelo ("estándar" y "mejor") y métricas de modelo

**Requisitos:** RF-17…RF-19 (modificados), RF-80…RF-84 · **Casos de uso:** CU-08, CU-09 (modificados), CU-27

Este módulo responde a la condición del plan Pro y Empresa: **"acceso a la predicción del mejor
modelo disponible"**. Para eso, el sistema mantiene **dos modelos activos a la vez**.

## 1. Ranuras

| Ranura | Quién la ve | Modelo activo (2026-12-17) |
|---|---|---|
| `estandar` | Visitante, Gratis, Básico (y todos por defecto) | Árbol de decisión v1 (F1 0,635; umbral 0,55) |
| `mejor` | Pro, Empresa, owner, con el selector de modelo | Random Forest v5 (F1 0,611; ROC-AUC 0,931; umbral 0,70) — ADR-37 |

- El owner asigna una versión registrada a cada ranura (`POST /admin/modelos/{version}/activar?ranura=…`).
- Una misma versión puede ocupar **ambas** ranuras (por ejemplo, al principio, si solo hay un modelo).
- Si la ranura `mejor` está vacía, se usa la `estandar`.
- Cuál es "mejor" lo decide el owner; `GET /admin/modelos/metricas` le muestra la comparación.

### Propuesta de implementación (ADR-14): un contenedor de ml-service por ranura

```mermaid
flowchart LR
    BE[backend] -- PredictorPort ranura estandar --> MLE[ml-estandar :8001<br/>MODELO_VERSION=v-arbol]
    BE -- PredictorPort ranura mejor --> MLM[ml-mejor :8001<br/>MODELO_VERSION=v-logit]
```

- Es la misma imagen y el mismo contrato OpenAPI del ml-service; **no cambia su API**.
- El backend tiene un `PredictorPort` por ranura (`ML_URL_ESTANDAR`, `ML_URL_MEJOR`).
- Activar en una ranura = `POST /model/reload` (con hashes) en el contenedor de esa ranura.
- Alternativa (descartada por ahora): un único ml-service con varios modelos cargados a la vez. Cambiaría el contrato
  (`/predict` con `version`) y concentraría más memoria en un solo proceso.

### Efecto en las predicciones
- `GenerarPredicciones` llama a **las dos ranuras** (o a una sola si apuntan a la misma versión) y
  guarda las predicciones de cada `modelo_version_id`. La clave única
  `(estacion_id, fecha_objetivo, modelo_version_id)` ya lo permite.
- Las consultas resuelven `ranura → modelo_version_id` con `asignacion_modelo` y filtran por ese id.

## 2. Tabla `asignacion_modelo` (reemplaza `modelo_version.estado = 'activo'`)

| Columna | Tipo | Restricciones |
|---|---|---|
| ranura | `VARCHAR(10)` | PK, `CHECK IN ('estandar','mejor')` |
| modelo_version_id | `INT` | FK → modelo_version, NOT NULL |
| asignado_por | `UUID` | FK → usuario |
| asignado_en | `TIMESTAMPTZ` | NOT NULL |

`modelo_version.estado` queda en `registrado` / `en_uso` / `retirado` (`en_uso` = ocupa al menos una ranura).
Historial: tabla `asignacion_modelo_historial` (ranura, modelo_version_id, desde, hasta).

## 3. Métricas de modelo (owner)

`GET /admin/modelos/metricas?desde&hasta` (scope `modelos:metricas`):

| Bloque | Contenido |
|---|---|
| **Offline** | Las `metricas` del JSON de cada versión (F1, ROC-AUC… medidos en validación). |
| **En operación** | Para las predicciones cuyo mes objetivo ya tiene SPI-3 observado: `n`, matriz de confusión, precisión, recall, F1, exactitud, **Brier score** y ROC-AUC, por versión y por estación. |
| **Ajuste ENSO** | Las mismas métricas calculadas con `riesgo_ajustado ≥ umbral`, para comparar con el modelo puro. |
| **Ranuras** | Qué versión ocupa cada ranura y desde cuándo. |

- Servicio de dominio `EvaluadorPredicciones`, en Python puro (sin scikit-learn en el backend).
- Se cachea en Redis 10 min y se invalida cuando entran datos nuevos.

## 4. Endpoints (modificados y nuevos)

| Método y ruta | Scope | Cambio |
|---|---|---|
| `POST /admin/modelos` | `modelos:gestionar` | Sin cambios (registra la versión y sus hashes). |
| `POST /admin/modelos/{version}/activar?ranura=estandar\|mejor&regenerar=true` | `modelos:gestionar` | Nuevo parámetro `ranura` (obligatorio). |
| `GET /admin/modelos` | `modelos:gestionar` | Incluye la ranura de cada versión. |
| `GET /admin/modelo` | `modelos:gestionar` | Devuelve el `/model/info` de **cada** ranura y si está sincronizado. |
| `GET /admin/modelos/metricas` | `modelos:metricas` | Nuevo. |

## 5. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | `EvaluadorPredicciones` contra valores calculados a mano (incluye casos sin positivos) | `tests/unit/test_evaluador.py` |
| Unitario | `GenerarPredicciones` con dos `PredictorPort` falsos; con una sola versión en ambas ranuras llama una sola vez | `tests/unit/test_generar_predicciones.py` |
| Unitario | Resolución de ranura: `mejor` vacía → `estandar` | `tests/unit/test_ranuras.py` |
| Integración | Dos contenedores ml-service con modelos distintos (LR y árbol) | `tests/integracion/test_cliente_ml.py` |
| API | Un usuario Pro ve la probabilidad del modelo `mejor`; uno Básico, la del `estandar` | `tests/api/test_predicciones_por_plan.py` |
