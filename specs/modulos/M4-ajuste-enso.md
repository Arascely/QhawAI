# M4 — Ajuste de riesgo por El Niño (regla de negocio, sin reentrenar)

**Requisitos:** RF-60…RF-65 · **Casos de uso:** CU-22

## 1. Regla

```
si condicion_enso(mes) ∈ {nino_debil, nino_moderado, nino_fuerte}:
    riesgo_ajustado = min(1, probabilidad_modelo × factor(condicion))
    ajuste_enso_aplicado = true
si no:
    riesgo_ajustado = probabilidad_modelo
    ajuste_enso_aplicado = false
```

- `factor` es configurable: `ENSO_FACTOR=1.15` para todas las intensidades, o por intensidad con
  `ENSO_FACTORES='{"nino_debil":1.15,"nino_moderado":1.15,"nino_fuerte":1.15}'`. Debe estar en `[1, 2]`.
- **Mes de referencia:** el de `fecha_objetivo` (t+1). Si ese mes no está registrado, se usa el
  registro más reciente dentro de los `ENSO_VENTANA_MESES=2` meses anteriores (el ENSO es
  persistente). Si no hay ninguno, se trata como `neutral`.
- **Qué usa cada valor:**
  - `es_sequia` (clasificación del modelo) = `probabilidad_modelo ≥ umbral`. **No cambia** con el ajuste.
  - `nivel_riesgo` (`bajo`, `vigilancia`, `alerta`), las alertas, el mapa y las notificaciones usan
    `riesgo_ajustado`: `alerta` si `≥ CORTE_ALERTA` (0,7); `vigilancia` si `≥ umbral`; si no, `bajo`.
- Las métricas del modelo se calculan con `probabilidad_modelo`. Además se reportan las métricas de
  `riesgo_ajustado` para evaluar si la regla mejora o empeora la detección (M7).

## 2. Registro del estado ENSO

El owner registra la condición mensual tomando el **ICEN** (Índice Costero El Niño) de los
comunicados oficiales del **ENFEN**.

| Condición | Valor (`condicion`) | Aplica ajuste |
|---|---|---|
| Neutral | `neutral` | No |
| El Niño costero débil | `nino_debil` | Sí |
| El Niño costero moderado | `nino_moderado` | Sí |
| El Niño costero fuerte | `nino_fuerte` | Sí |

## 3. Flujo al registrar o cambiar el ENSO

```mermaid
sequenceDiagram
    actor O as Owner
    participant API as PUT /admin/enso/{mes}
    participant CU as RegistrarEstadoENSO
    participant E as EnsoRepository
    participant P as PrediccionRepository
    participant AJ as AjusteENSO (dominio)
    participant M as PrecalcularMapa (M5)
    participant N as NotificarAlertasZona (M2)
    participant C as CachePort / CdnPort

    O->>API: {condicion, valor_icen, comunicado, url_fuente}
    API->>CU: ejecutar(mes, datos, owner)
    CU->>E: upsert estado_enso(mes)
    CU->>P: predicciones con fecha_objetivo en [mes, mes + ventana]
    loop cada predicción afectada
        CU->>AJ: aplicar(probabilidad_modelo, condicion efectiva, factor)
        CU->>P: actualizar riesgo_ajustado, ajuste_enso_aplicado, factor_enso, condicion_enso
        CU->>P: crear, actualizar o cerrar la Alerta según el nivel
    end
    CU->>M: recalcular mapas de las fechas afectadas
    M->>N: notificar si sube el nivel
    CU->>C: invalidar caché (predicciones, estaciones, mapa) y purgar el CDN
    API-->>O: 200 {predicciones_actualizadas, fechas_recalculadas}
```

No se llama al ml-service: `probabilidad_modelo` ya está guardada.

El mismo ajuste se aplica dentro de `GenerarPredicciones` (CU-07), justo después de recibir la
respuesta del ml-service.

## 4. Comportamiento interno

| Capa | Elementos |
|---|---|
| **Dominio** | `CondicionENSO` (enum), `EstadoENSO` (VO: mes, condición, ICEN, fuente), `AjusteENSO` (servicio puro: `condicion_efectiva(mes, registros, ventana)`, `aplicar(p, condicion, factores) -> RiesgoAjustado`), `NivelRiesgo.desde(riesgo, umbral, corte)` |
| **Casos de uso** | `RegistrarEstadoENSO`, `EliminarEstadoENSO`, `ListarEstadosENSO`; `GenerarPredicciones` (modificado) |
| **Puertos** | `EnsoRepository`, `PrediccionRepository`, `CachePort`, `CdnPort` |
| **Adaptadores** | Repositorio SQLAlchemy; router `/enso` y `/admin/enso` |

## 5. Endpoints

| Método y ruta | Scope | Descripción |
|---|---|---|
| `GET /enso?desde&hasta` | público (cacheable) | Historial de estados ENSO registrados (por defecto, los últimos 24 meses). |
| `PUT /admin/enso/{mes}` | `enso:gestionar` | Crear o actualizar el estado de un mes (idempotente). |
| `DELETE /admin/enso/{mes}` | `enso:gestionar` | Eliminar un registro (vuelve a aplicarse la regla de la ventana). |

Todas las respuestas de predicción (`/predicciones`, `/estaciones`, `/zonas/*`, `/mapa/*`) incluyen:

```json
{
  "probabilidad_modelo": 0.62,
  "riesgo_ajustado": 0.713,
  "ajuste_enso_aplicado": true,
  "enso": {"condicion": "nino_moderado", "mes": "2026-03", "factor": 1.15},
  "nivel_riesgo": "alerta"
}
```

> El campo `probabilidad` de la versión anterior de las specs pasa a llamarse `probabilidad_modelo`.

## 6. Tablas

### `estado_enso`
| Columna | Tipo | Restricciones |
|---|---|---|
| mes | `DATE` | PK, `CHECK (EXTRACT(DAY FROM mes) = 1)` |
| condicion | `VARCHAR(15)` | `CHECK IN ('neutral','nino_debil','nino_moderado','nino_fuerte')` |
| valor_icen | `NUMERIC(4,2)` | NULL |
| fuente | `VARCHAR(60)` | NOT NULL DEFAULT 'ICEN - ENFEN' |
| comunicado | `VARCHAR(40)` | NULL (p. ej. "Comunicado Oficial ENFEN N° 05-2026") |
| url_fuente | `VARCHAR(300)` | NULL, `https://` |
| registrado_por | `UUID` | FK → usuario |
| actualizado_en | `TIMESTAMPTZ` | NOT NULL |

### Columnas nuevas en `prediccion`
| Columna | Tipo | Restricciones |
|---|---|---|
| probabilidad_modelo | `NUMERIC(5,4)` | (renombrada desde `probabilidad`) |
| riesgo_ajustado | `NUMERIC(5,4)` | NOT NULL, `CHECK (riesgo_ajustado >= probabilidad_modelo AND riesgo_ajustado <= 1)` |
| ajuste_enso_aplicado | `BOOLEAN` | NOT NULL |
| condicion_enso | `VARCHAR(15)` | NOT NULL (la efectiva, `neutral` si no había registro) |
| mes_enso | `DATE` | NULL (el mes del registro que se usó) |
| factor_enso | `NUMERIC(4,3)` | NOT NULL (1.000 si no se aplicó) |
| nivel_riesgo | `VARCHAR(10)` | `CHECK IN ('bajo','vigilancia','alerta')` |

Índice nuevo: `(fecha_objetivo)` (recálculo por ventana de meses).

## 7. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | `aplicar`: neutral, cada intensidad, tope en 1, factor por intensidad, factor fuera de rango → error | `tests/unit/test_ajuste_enso.py` |
| Unitario (propiedades, `hypothesis`) | Para todo `p ∈ [0,1]` y `f ∈ [1,2]`: `p ≤ r ≤ 1`; si es neutral, `r = p` | `tests/unit/test_ajuste_enso_propiedades.py` |
| Unitario | `condicion_efectiva`: mes exacto, ventana de 1 y 2 meses, fuera de ventana → neutral | `tests/unit/test_ajuste_enso.py` |
| Unitario | `RegistrarEstadoENSO`: recalcula solo las fechas de la ventana; cambia el nivel y la alerta; no llama al `PredictorPort` | `tests/unit/test_registrar_enso.py` |
| Integración | `CHECK` de `riesgo_ajustado`; upsert de `estado_enso` | `tests/integracion/test_repo_enso.py` |
| API | `PUT /admin/enso` con y sin scope; los campos aparecen en `/predicciones` | `tests/api/test_enso.py` |
| E2E | Cargar datos → predicción con p = 0,65 → registrar El Niño moderado → `/predicciones` muestra 0,7475 y nivel `alerta` → llega la notificación | `tests-e2e/test_flujo_enso.py` |
