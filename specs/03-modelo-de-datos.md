# 03 — Modelo de datos

## 1. Modelo de dominio

```mermaid
classDiagram
    class Estacion {
        +int id
        +str codigo
        +str nombre
        +str provincia
        +str distrito
        +float latitud
        +float longitud
        +float altitud_m
        +bool activa
    }
    class MedicionDiaria {
        +int estacion_id
        +date fecha
        +float? precipitacion_mm
        +float? temp_max_c
        +float? temp_min_c
    }
    class MedicionMensual {
        +int estacion_id
        +Mes fecha
        +float? precipitacion_mm
        +int dias_validos
        +int dias_en_mes
        +bool es_nulo()
    }
    class ParametroSPI {
        +int estacion_id
        +int escala
        +int mes_calendario
        +float alfa
        +float beta
        +float prob_cero
        +int n_muestras
    }
    class SPI {
        +int estacion_id
        +Mes fecha
        +int escala
        +float valor
        +CategoriaSPI categoria
        +bool es_sequia()
    }
    class ModeloVersion {
        +str version
        +str sha256_artefacto
        +str sha256_metadatos
        +str algoritmo
        +list features_requeridas
        +float umbral
        +EstadoModelo estado
    }
    class Prediccion {
        +int estacion_id
        +Mes fecha_base
        +Mes fecha_objetivo
        +float probabilidad_modelo
        +float riesgo_ajustado
        +bool ajuste_enso_aplicado
        +bool es_sequia
        +NivelRiesgo nivel_riesgo
        +str modelo_version
    }
    class Alerta {
        +NivelAlerta nivel
        +EstadoAlerta estado
    }
    class Usuario {
        +str email
        +str hash_password
        +Rol rol
        +bool activo
    }

    Estacion "1" --> "*" MedicionDiaria
    Estacion "1" --> "*" MedicionMensual : agregación
    Estacion "1" --> "*" ParametroSPI : 2 escalas × 12 meses
    Estacion "1" --> "*" SPI
    Estacion "1" --> "*" Prediccion
    ModeloVersion "1" --> "*" Prediccion
    Prediccion "1" --> "0..1" Alerta
```

### Reglas e invariantes

| Entidad / VO | Regla |
|---|---|
| `Mes` (VO) | Día 1; `siguiente()`, `anterior(n)`; se serializa `YYYY-MM`; `dias()` = días del calendario (bisiestos incluidos). |
| `MedicionDiaria` | `precipitacion_mm` nulo o ≥ 0; fecha ≥ `PERIODO_UTIL_INICIO` y no futura; única por `(estacion_id, fecha)`. |
| `MedicionMensual` | `dias_validos ≤ dias_en_mes`; `precipitacion_mm` es `NULL` ⇔ `dias_validos / dias_en_mes < MIN_FRACCION_DIAS_VALIDOS`; si no, = suma de los días válidos. |
| `ParametroSPI` | `escala ∈ {3, 6}`; `mes_calendario ∈ 1..12`; `0 ≤ prob_cero < 1`; `alfa, beta > 0`; calibrado solo con ventanas que terminan en 1993-01…2014-12. |
| `SPI` | Valor acotado a `[-3.5, 3.5]`; categoría derivada (tabla del README); `es_sequia() ⇔ escala = 3 ∧ valor ≤ -1`. |
| `ModeloVersion` | `estado ∈ {registrado, en_uso, retirado}`; hashes = 64 hex minúsculas. Las ranuras `estandar` y `mejor` se asignan en `asignacion_modelo` (M7). |
| `Prediccion` | `fecha_objetivo = fecha_base.siguiente()`; `0 ≤ p ≤ 1`; `es_sequia ⇔ probabilidad_modelo ≥ umbral`; `probabilidad_modelo ≤ riesgo_ajustado ≤ 1` (M4); `nivel_riesgo` derivado de `riesgo_ajustado`. |
| `Alerta` | Solo si `nivel_riesgo ∈ {vigilancia, alerta}`: `alerta` si `riesgo_ajustado ≥ CORTE_ALERTA` (0,7), `vigilancia` si `≥ umbral`; `activa` → `cerrada` al conocerse el SPI-3 observado. |
| `Usuario` | Ver [M1](modulos/M1-usuarios-roles.md): roles `owner`, `agricultor`, `empresa`; contraseña solo como hash Argon2id. |

## 2. Procesamiento de datos

```mermaid
flowchart LR
    CSV[CSV diario SENAMHI] -->|S/D, -888 → nulo| D[(medicion_diaria)]
    D -->|días válidos / días del mes ≥ 0,9| M[(medicion_mensual)]
    M -->|ventanas 1993–2014| P[(parametro_spi)]
    M --> S[(spi 3 y 6)]
    P --> S
    S --> F[ConstructorFeatures]
    M --> F
    F -->|POST /predict| ML[[ml-service]]
    ML --> PR[(prediccion)] --> AL[(alerta)]
```

### 2.1 Agregación diaria → mensual (servicio de dominio `AgregadorMensual`)
1. Para el mes `m` de la estación `e`, se leen **de la BD** todos los días guardados de `m` (no solo los del archivo actual).
2. `dias_en_mes = calendario(m)`; `dias_validos = |{fechas con precipitación no nula}|`. Los días ausentes del archivo cuentan como faltantes.
3. Si `dias_validos / dias_en_mes < MIN_FRACCION_DIAS_VALIDOS` → mes nulo. Si no → `Σ precipitación de días válidos`.

### 2.2 Calibración SPI (servicio de dominio `CalibradorSPI`)
1. Suma móvil `X_k(m) = Σ P(m−k+1 … m)`; nula si algún mes de la ventana es nulo.
2. Para cada `mes_calendario`, se toman los `X_k` no nulos cuyo mes final esté en **1993-01…2014-12**.
3. `prob_cero = #(X = 0) / n`; `alfa, beta` = ajuste gamma (MLE, `loc = 0`) sobre los valores > 0.
4. Si `n < MIN_MUESTRAS_CALIBRACION` o hay menos de 3 valores > 0, ese mes calendario queda sin parámetros (SPI no calculable).

### 2.3 Cálculo SPI (servicio de dominio `CalculadoraSPI`)
`H(x) = q + (1 − q)·G(x; α, β)` y `SPI = Φ⁻¹(H(x))`, acotado a ±3,5.

> Las funciones numéricas (`gamma.fit`, `gamma.cdf`, `norm.ppf`) se inyectan a través de un puerto
> `DistribucionPort` cuya implementación usa `scipy`, para que el dominio no dependa de `scipy`.
> **El método debe coincidir con el del notebook de entrenamiento** (ver S-7 en [04](04-decisiones.md)).

## 3. Esquema relacional (PostgreSQL 16 + PostGIS)

```mermaid
erDiagram
    estacion ||--o{ medicion_diaria : registra
    estacion ||--o{ medicion_mensual : agrega
    estacion ||--o{ parametro_spi : calibra
    estacion ||--o{ spi : tiene
    estacion ||--o{ prediccion : recibe
    distrito ||--o{ estacion : contiene
    modelo_version ||--o{ prediccion : genera
    modelo_version ||--o{ asignacion_modelo : ocupa
    prediccion ||--o| alerta : dispara
    estado_enso ||--o{ prediccion : ajusta
    usuario ||--o{ carga_datos : realiza
    carga_datos ||--o{ medicion_diaria : origina
    usuario ||--o{ refresh_token : tiene
    usuario ||--o{ api_key : tiene
    usuario ||--o{ verificacion_email : tiene
    usuario ||--o{ suscripcion : contrata
    plan ||--o{ suscripcion : define
    suscripcion ||--o{ zona_suscrita : cubre
    distrito ||--o{ zona_suscrita : es
    suscripcion ||--o{ pago : cobra
    pago ||--o{ evento_webhook : notifica
    usuario ||--o{ notificacion : recibe
    provincia ||--o{ distrito : agrupa
    distrito ||--o{ celda_grilla : contiene
    distrito ||--o{ riesgo_zona : tiene
    modelo_version ||--o{ riesgo_zona : calcula
    modelo_version ||--o{ capa_mapa : genera
```

### Dónde se define cada tabla

| Tablas | Especificación |
|---|---|
| `estacion`, `medicion_diaria`, `medicion_mensual`, `parametro_spi`, `spi`, `modelo_version`, `prediccion`, `alerta`, `carga_datos` | Este documento |
| `usuario`, `verificacion_email`, `refresh_token`, `api_key` | [M1](modulos/M1-usuarios-roles.md#6-tablas) |
| `plan`, `suscripcion`, `zona_suscrita`, `notificacion` | [M2](modulos/M2-planes-suscripciones.md#8-tablas) |
| `pago`, `evento_webhook` | [M3](modulos/M3-pagos.md#7-tablas) |
| `estado_enso` + columnas ENSO de `prediccion` | [M4](modulos/M4-ajuste-enso.md#6-tablas) |
| `provincia`, `distrito`, `fuente_geografica`, `celda_grilla`, `riesgo_zona`, `capa_mapa` | [M5](modulos/M5-mapa-ayacucho.md#7-tablas) |
| `asignacion_modelo`, `asignacion_modelo_historial` | [M7](modulos/M7-ranuras-modelo-metricas.md#2-tabla-asignacion_modelo-reemplaza-modelo_versionestado--activo) |

Convenciones: las claves de usuario, suscripción, pago y API key son `UUID` (no enumerables); los
importes son enteros en céntimos; las fechas y horas son `TIMESTAMPTZ` en UTC.

### `estacion`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `SERIAL` | PK |
| codigo | `VARCHAR(20)` | UNIQUE, NOT NULL (código SENAMHI) |
| nombre | `VARCHAR(120)` | NOT NULL |
| provincia, distrito | `VARCHAR(80)` | NOT NULL |
| altitud_m | `NUMERIC(6,1)` | NOT NULL |
| ubicacion | `GEOGRAPHY(Point, 4326)` | NOT NULL |
| activa | `BOOLEAN` | NOT NULL DEFAULT true |
| creado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

Índice `GIST (ubicacion)`. El seed carga solo las 12 estaciones del estudio (sin Lampa, Lucanas, Pauza ni Chilcayoc).

### `medicion_diaria`
| Columna | Tipo | Restricciones |
|---|---|---|
| estacion_id | `INT` | FK → estacion, NOT NULL |
| fecha | `DATE` | NOT NULL, `CHECK (fecha >= '1993-01-01')` |
| precipitacion_mm | `NUMERIC(6,1)` | NULL, `CHECK (>= 0)` |
| temp_max_c, temp_min_c | `NUMERIC(4,1)` | NULL |
| carga_id | `INT` | FK → carga_datos, NULL |
| actualizado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

PK **`(estacion_id, fecha)`** (sirve para buscar por rango).

### `medicion_mensual`
| Columna | Tipo | Restricciones |
|---|---|---|
| estacion_id | `INT` | FK → estacion, NOT NULL |
| fecha | `DATE` | NOT NULL, `CHECK (EXTRACT(DAY FROM fecha) = 1)` |
| precipitacion_mm | `NUMERIC(7,1)` | NULL (mes nulo), `CHECK (>= 0)` |
| dias_validos | `SMALLINT` | NOT NULL, `CHECK (dias_validos BETWEEN 0 AND dias_en_mes)` |
| dias_en_mes | `SMALLINT` | NOT NULL, `CHECK BETWEEN 28 AND 31` |
| actualizado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

PK **`(estacion_id, fecha)`**.

### `parametro_spi`
| Columna | Tipo | Restricciones |
|---|---|---|
| estacion_id | `INT` | FK → estacion |
| escala | `SMALLINT` | `CHECK IN (3, 6)` |
| mes_calendario | `SMALLINT` | `CHECK BETWEEN 1 AND 12` |
| alfa, beta | `DOUBLE PRECISION` | NOT NULL, `> 0` |
| prob_cero | `DOUBLE PRECISION` | NOT NULL, `[0, 1)` |
| n_muestras | `SMALLINT` | NOT NULL |
| periodo_desde, periodo_hasta | `DATE` | NOT NULL (1993-01-01, 2014-12-01) |
| calculado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

PK **`(estacion_id, escala, mes_calendario)`**.

### `spi`
| Columna | Tipo | Restricciones |
|---|---|---|
| estacion_id | `INT` | FK → estacion |
| escala | `SMALLINT` | `CHECK IN (3, 6)` |
| fecha | `DATE` | NOT NULL |
| valor | `NUMERIC(5,3)` | NOT NULL, `CHECK BETWEEN -3.5 AND 3.5` |
| categoria | `VARCHAR(25)` | NOT NULL |
| calculado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

PK **`(estacion_id, escala, fecha)`**.

### `modelo_version`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `SERIAL` | PK |
| version | `VARCHAR(40)` | UNIQUE, `CHECK (version ~ '^[A-Za-z0-9._-]{1,40}$')` |
| sha256_artefacto | `CHAR(64)` | NOT NULL, `CHECK (~ '^[0-9a-f]{64}$')` |
| sha256_metadatos | `CHAR(64)` | NOT NULL, ídem |
| algoritmo | `VARCHAR(60)` | NULL hasta la activación |
| features | `JSONB` | NULL hasta la activación (orden de entrenamiento + canónicas) |
| umbral | `NUMERIC(5,4)` | NULL hasta la activación |
| metricas | `JSONB` | NULL |
| estado | `VARCHAR(10)` | `CHECK IN ('registrado','en_uso','retirado')` |
| registrado_por | `UUID` | FK → usuario |
| registrado_en | `TIMESTAMPTZ` | NOT NULL |

Qué versión ocupa cada ranura (`estandar`, `mejor`) se guarda en `asignacion_modelo` (M7).

### `prediccion`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| estacion_id | `INT` | FK → estacion |
| modelo_version_id | `INT` | FK → modelo_version |
| fecha_base, fecha_objetivo | `DATE` | `CHECK (fecha_objetivo = fecha_base + INTERVAL '1 month')` |
| probabilidad_modelo | `NUMERIC(5,4)` | `CHECK BETWEEN 0 AND 1` |
| riesgo_ajustado | `NUMERIC(5,4)` | `CHECK (riesgo_ajustado BETWEEN probabilidad_modelo AND 1)` |
| ajuste_enso_aplicado | `BOOLEAN` | NOT NULL |
| condicion_enso | `VARCHAR(15)` | NOT NULL |
| mes_enso | `DATE` | NULL |
| factor_enso | `NUMERIC(4,3)` | NOT NULL |
| es_sequia | `BOOLEAN` | NOT NULL (`probabilidad_modelo ≥ umbral`) |
| nivel_riesgo | `VARCHAR(10)` | `CHECK IN ('bajo','vigilancia','alerta')` |
| umbral | `NUMERIC(5,4)` | NOT NULL (copiado del modelo en el momento de predecir) |
| creado_en, actualizado_en | `TIMESTAMPTZ` | NOT NULL |

Índices: **`UNIQUE (estacion_id, fecha_objetivo, modelo_version_id)`**, `(fecha_objetivo, modelo_version_id)` y `(fecha_objetivo)`.

### `alerta`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| prediccion_id | `BIGINT` | FK → prediccion ON DELETE CASCADE, UNIQUE |
| estacion_id | `INT` | FK → estacion |
| fecha_objetivo | `DATE` | NOT NULL |
| nivel | `VARCHAR(12)` | `CHECK IN ('vigilancia','alerta')` |
| estado | `VARCHAR(10)` | `CHECK IN ('activa','cerrada')` DEFAULT 'activa' |
| creado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

Índices `(estacion_id, fecha_objetivo)` y `(estado) WHERE estado = 'activa'`.

### `usuario`
Definida en [M1 §6](modulos/M1-usuarios-roles.md#6-tablas). El owner se crea con el comando CLI
`qhawai crear-owner` (lee `ADMIN_EMAIL` / `ADMIN_PASSWORD`); nunca en una migración.

### `carga_datos`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `SERIAL` | PK |
| usuario_id | `UUID` | FK → usuario, NULL (= seed) |
| nombre_archivo | `VARCHAR(255)` | NOT NULL (solo para mostrar; nunca se usa como ruta) |
| sha256 | `CHAR(64)` | **UNIQUE**, NOT NULL |
| filas_leidas, filas_insertadas, filas_actualizadas, filas_rechazadas, valores_nulos | `INT` | NOT NULL |
| meses_recalculados, meses_nulos | `INT` | NOT NULL |
| creado_en | `TIMESTAMPTZ` | NOT NULL DEFAULT now() |

## 4. Formato CSV de carga (⚠ provisional hasta recibir filas reales)

UTF-8 (se acepta BOM), separador `,` o `;` (autodetectado), decimal `.`, con cabecera.

```csv
estacion_codigo,fecha,precipitacion_mm,temp_max_c,temp_min_c
000123,1993-01-01,4.2,19.8,7.1
000123,1993-01-02,S/D,-888,6.9
000123,1993-01-04,0.0,,
```

| Columna | Obligatoria | Validación |
|---|---|---|
| estacion_codigo | sí, salvo que venga como campo del formulario | estación activa existente |
| fecha | sí (o `anio`,`mes`,`dia`) | fecha real, ≥ 1993-01-01, no futura, no repetida en el archivo |
| precipitacion_mm | sí | `S/D`/`-888` → nulo; número ≥ 0 y ≤ 500 |
| temp_max_c, temp_min_c | no | `S/D`/`-888` → nulo; [-30, 45] |

El `LectorCSVSenamhi` es un **adaptador de entrada**: si el formato real difiere, solo cambia ese adaptador.
Estaciones: `db/seed/estaciones.csv` (`codigo,nombre,provincia,distrito,latitud,longitud,altitud_m`).

## 5. Vector de features (catálogo canónico)

El backend calcula las features por **nombre canónico**. El JSON del modelo define **qué** features
usa y **en qué orden** las recibió en el entrenamiento; el ml-service las reordena y renombra.

| Nombre canónico | Cálculo |
|---|---|
| `precip_t` | Precipitación mensual en t (mm) |
| `precip_t1`, `precip_t2`, `precip_t3` | Precipitación en t−1, t−2, t−3 |
| `spi3_t` | SPI-3 en t |
| `spi6_t` | SPI-6 en t |
| `mes_sin`, `mes_cos` | `sin(2π·mes/12)`, `cos(2π·mes/12)` con `mes` = mes de t (⚠ confirmar, S-8) |
| `altitud_m`, `latitud`, `longitud` | Atributos de la estación |

Si alguna feature es nula (mes nulo o sin SPI), no se predice esa estación en esa fecha.

### JSON de metadatos del modelo (`models/{version}.json`)

```json
{
  "version": "v1",
  "algoritmo": "LogisticRegression",
  "sklearn_version": "1.5.2",
  "umbral": 0.37,
  "features": [
    {"columna": "precip_t",  "canonico": "precip_t"},
    {"columna": "precip_lag1", "canonico": "precip_t1"},
    {"columna": "precip_lag2", "canonico": "precip_t2"},
    {"columna": "precip_lag3", "canonico": "precip_t3"},
    {"columna": "spi3",      "canonico": "spi3_t"},
    {"columna": "spi6",      "canonico": "spi6_t"},
    {"columna": "mes_sin",   "canonico": "mes_sin"},
    {"columna": "mes_cos",   "canonico": "mes_cos"},
    {"columna": "altitud",   "canonico": "altitud_m"},
    {"columna": "latitud",   "canonico": "latitud"},
    {"columna": "longitud",  "canonico": "longitud"}
  ],
  "metricas": {"f1": 0.63, "roc_auc": 0.91},
  "entrenado_en": "2026-11-20",
  "periodo_entrenamiento": ["1993-01", "2014-12"]
}
```

- `features[].columna`: nombre exacto de la columna usada en `fit` (el `Pipeline` recibe un
  `DataFrame` con esas columnas **en ese orden**). `canonico`: nombre del catálogo del backend.
  Si se omite `canonico`, se asume igual a `columna`.
- `umbral` y `features` son **obligatorios**; no hay valor por defecto.
- El umbral 0,37 del ejemplo es ilustrativo.

## 6. Claves de caché (Redis)

| Clave | Contenido | TTL por defecto |
|---|---|---|
| `qhawai:v1:estaciones` | GeoJSON de RF-01 | `CACHE_TTL_ESTACIONES=600` |
| `qhawai:v1:spi:{id}:{escala}:{desde}:{hasta}` | Serie RF-02 | `CACHE_TTL_SPI=3600` |
| `qhawai:v1:predicciones:{YYYY-MM\|ultima}` | RF-03 | `CACHE_TTL_PREDICCIONES=600` |
| `qhawai:v1:predicciones:estacion:{id}:{limite}` | RF-04 | `CACHE_TTL_PREDICCIONES=600` |
| `qhawai:v1:login:{sha256(ip+email)}` | Contador de intentos (SEG-07) | 900 |
| `qhawai:v1:mapa:*`, `qhawai:v1:zonas:*`, `qhawai:v1:pdf:*` | Snapshots del mapa, catálogo y PDF (M5 §8) | 3600–86400 |
| `rl:*` | Rate limiting GCRA (M6 §4) | según la ventana |

Invalidación por prefijo (`SCAN` + `UNLINK`). Valores en JSON. Las claves de predicciones incluyen
la ranura: `qhawai:v1:predicciones:{ranura}:{YYYY-MM|ultima}`.
