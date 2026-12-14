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
        +float? humedad_rel
    }
    class MedicionMensual {
        +int estacion_id
        +Mes fecha
        +float? precipitacion_mm
        +int dias_validos
        +int dias_en_mes
        +Origen origen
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
        +int horizonte
        +bool es_escenario
        +float probabilidad_modelo
        +float riesgo_ajustado
        +bool ajuste_enso_aplicado
        +bool es_sequia
        +NivelRiesgo nivel_riesgo
        +str modelo_version
        +bool? sequia_real
        +float? spi3_real
        +bool? acierto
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

> **Implementación:** `Mes`, las reglas del SPI y las 17 variables viven en `shared/qhawai_features`;
> `Estacion`, `MedicionMensual`, `Prediccion`, `ModeloVersion` y `Alerta` son *dataclasses* de los
> puertos (`backend/src/qhawai/aplicacion/puertos_datos.py`) y sus invariantes se aplican en los casos
> de uso y en los `CHECK` de la BD. `backend/src/qhawai/dominio/` contiene Usuario, permisos,
> suscripción/pago, ajuste ENSO e IDW. `test_arquitectura.py` comprueba que dominio y aplicación no
> importan infraestructura.

### Reglas e invariantes

| Entidad / VO | Regla |
|---|---|
| `Mes` (VO) | Día 1; `siguiente()`, `anterior(n)`; se serializa `YYYY-MM`; `dias()` = días del calendario (bisiestos incluidos). |
| `MedicionDiaria` | `precipitacion_mm` nulo o ≥ 0 (`-888` = traza = 0); `temp_*` y `humedad_rel` nulas si `S/D` o `-888`; `humedad_rel ∈ [0, 100]`; fecha ≥ `PERIODO_UTIL_INICIO` y no futura; única por `(estacion_id, fecha)`. |
| `MedicionMensual` | `dias_validos ≤ dias_en_mes`; `precipitacion_mm` es `NULL` ⇔ `dias_validos / dias_en_mes < MIN_FRACCION_DIAS_VALIDOS` (0,9); si no, = suma de los días válidos redondeada a 1 decimal (S-9). `origen ∈ {historico, carga}`. |
| `ParametroSPI` | `escala ∈ {3, 6}`; `mes_calendario ∈ 1..12`; `0 ≤ prob_cero < 1`; `alfa, beta > 0`. Se **importan** de `spi_params.json` (ajuste 1993-01…2014-12 del notebook) y no se reajustan (ADR-32). |
| `SPI` | Se calcula sin acotar (variables del modelo); se **guarda** acotado a `[-3.5, 3.5]` y con 3 decimales; categoría derivada (tabla del README); `es_sequia() ⇔ escala = 3 ∧ valor ≤ -1`. |
| `ModeloVersion` | `estado ∈ {registrado, en_uso, retirado}`; hashes = 64 hex minúsculas; versiones `v1`, `v2`… (las nuevas las crea el reentrenamiento, nunca se sobrescriben). Las ranuras `estandar` y `mejor` se asignan en `asignacion_modelo` (M7). |
| `Prediccion` | `fecha_objetivo = fecha_base + horizonte` meses, `horizonte ∈ 1..3`, `es_escenario ⇔ horizonte > 1` (ADR-34); `0 ≤ p ≤ 1`; `es_sequia ⇔ probabilidad_modelo ≥ umbral`; `probabilidad_modelo ≤ riesgo_ajustado ≤ 1` (M4); `nivel_riesgo` derivado de `riesgo_ajustado`. Verificada: `sequia_real ⇔ spi3_real ≤ −1`; `acierto ⇔ es_sequia = sequia_real`. |
| `Alerta` | Solo para `horizonte = 1` y si `nivel_riesgo ∈ {vigilancia, alerta}`: `alerta` si `riesgo_ajustado ≥ CORTE_ALERTA` (0,7), `vigilancia` si `≥ umbral`; `activa` → `cerrada` al conocerse el SPI-3 observado (⏳ cierre pendiente, RF-06). |
| `Usuario` | Ver [M1](modulos/M1-usuarios-roles.md): roles `owner`, `agricultor`, `empresa`; contraseña solo como hash Argon2id. |

## 2. Procesamiento de datos

```mermaid
flowchart LR
    CSV[CSV mensual SENAMHI] -->|S/D → nulo; -888 → 0 solo en lluvia| D[(medicion_diaria)]
    D -->|días válidos / días del mes ≥ 0,9 → suma| M[(medicion_mensual)]
    J[spi_params.json<br/>ajuste 1993–2014] -->|importar una vez| P[(parametro_spi)]
    M --> S[(spi 3 y 6)]
    P --> S
    S -->|SPI-3 real| V[verificar predicciones<br/>sequia_real, acierto]
    V --> PR
    S --> F[17 variables<br/>variables_modelo.py]
    M --> F
    F -->|POST /predict: t+1 y escenarios t+2, t+3| ML[[ml-service]]
    ML --> PR[(prediccion)] -->|solo t+1| AL[(alerta)]
```

### 2.1 Agregación diaria → mensual (servicio de dominio `AgregadorMensual`)
1. Para el mes `m` de la estación `e`, se leen **de la BD** todos los días guardados de `m` (no solo los del archivo actual).
2. `dias_en_mes = calendario(m)`; `dias_validos = |{fechas con precipitación no nula}|`. Los días ausentes del archivo cuentan como faltantes.
3. Si `dias_validos / dias_en_mes < MIN_FRACCION_DIAS_VALIDOS` → mes nulo. Si no → `Σ precipitación de días válidos`.

### 2.2 Parámetros SPI fijos (ADR-32)
1. Los parámetros (`alfa`, `beta`, `prob_cero` por estación × escala × mes calendario) son los del
   notebook, ajustados **solo** con las ventanas que terminan en 1993-01…2014-12, y llegan en
   `ml-service/models/spi_params.json` (fuera de git).
2. `qhawai importar-parametros-spi spi_params.json` los guarda en `parametro_spi`. Se hace una vez.
3. Ninguna carga los reajusta: un mes nuevo no cambia el SPI de los meses anteriores ni las variables
   con que se entrenó el modelo. Sin parámetros, la carga se rechaza (`sin-parametros-spi`).

> El calibrador MLE (`CalculadorSPIGammaMLE`, `shared/qhawai_features/spi.py`) se conserva para
> datos sintéticos y pruebas; no interviene en el ciclo mensual.

### 2.3 Cálculo SPI (`variables_modelo.spi_gamma`, igual que el notebook)
1. Suma móvil `X_k(m) = Σ P(m−k+1 … m)`; nula si algún mes de la ventana es nulo.
2. `H(x) = q + (1 − q)·G(x; α, β)`, recortada a `[1e-6, 1 − 1e-6]`; `SPI = Φ⁻¹(H(x))`.
3. Las variables del modelo usan ese valor sin acotar; la tabla `spi` lo guarda acotado a ±3,5 con 3 decimales.

> `scipy` (`gamma.cdf`, `norm.ppf`) se usa solo en `shared/qhawai_features`; ni el dominio ni la
> aplicación del backend lo importan directamente (`test_arquitectura.py`). El método coincide con
> el del notebook: `test_variables_modelo.py` compara contra valores del notebook (S-7 resuelto).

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
| humedad_rel | `NUMERIC(4,1)` | NULL, `CHECK BETWEEN 0 AND 100` (migración 0002) |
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
| origen | `VARCHAR(10)` | NOT NULL DEFAULT 'carga', `CHECK IN ('historico','carga')` (0002) |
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
| periodo_desde, periodo_hasta | `DATE` | NOT NULL (1993-01-01, 2014-12-01: periodo del ajuste importado) |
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
| fecha_base, fecha_objetivo | `DATE` | `CHECK (fecha_objetivo = fecha_base + horizonte · INTERVAL '1 month')` |
| horizonte | `SMALLINT` | NOT NULL DEFAULT 1, `CHECK BETWEEN 1 AND 3` (0002) |
| es_escenario | `BOOLEAN` | NOT NULL DEFAULT false, `CHECK (es_escenario = (horizonte > 1))` (0002) |
| probabilidad_modelo | `NUMERIC(5,4)` | `CHECK BETWEEN 0 AND 1` |
| riesgo_ajustado | `NUMERIC(5,4)` | `CHECK (riesgo_ajustado BETWEEN probabilidad_modelo AND 1)` |
| ajuste_enso_aplicado | `BOOLEAN` | NOT NULL |
| condicion_enso | `VARCHAR(15)` | NOT NULL |
| mes_enso | `DATE` | NULL |
| factor_enso | `NUMERIC(4,3)` | NOT NULL |
| es_sequia | `BOOLEAN` | NOT NULL (`probabilidad_modelo ≥ umbral`) |
| nivel_riesgo | `VARCHAR(10)` | `CHECK IN ('bajo','vigilancia','alerta')` |
| umbral | `NUMERIC(5,4)` | NOT NULL (copiado del modelo en el momento de predecir) |
| sequia_real, acierto | `BOOLEAN` | NULL hasta verificar (0002) |
| spi3_real | `NUMERIC(6,3)` | NULL hasta verificar (0002) |
| verificado_en | `TIMESTAMPTZ` | NULL hasta verificar (0002) |
| creado_en, actualizado_en | `TIMESTAMPTZ` | NOT NULL |

Índices: **`UNIQUE (estacion_id, fecha_objetivo, modelo_version_id, horizonte)`** (0002), `(fecha_objetivo, modelo_version_id)` y `(fecha_objetivo)`.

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

## 4. Formatos de carga

### 4.1 CSV mensual del SENAMHI (pantalla «Carga de datos») — formato real

Una estación y un mes por archivo, UTF-8 (se acepta BOM). Ejemplo completo en
`backend/tests/fixtures/senamhi_wayllapampa_2026-02.csv`. Adaptador: `lector_senamhi.py`.

```csv
Estación: WAYLLAPAMPA - Código: 000664 - Periodo: 2026-02
AÑO / MES / DÍA,TEMPERATURA MÁXIMA (°C),TEMPERATURA MÍNIMA (°C),HUMEDAD RELATIVA (%),PRECIPITACIÓN (mm/día)
2026-02-01,20.3,13.0,80.4,1.3
2026-02-02,S/D,S/D,S/D,S/D
2026-02-03,21.0,12.4,78.0,-888
Fuente: SENAMHI / DRD * ...
Leyenda: * S/D = Sin Datos.
```

| Regla | Detalle |
|---|---|
| Línea 1 (metadatos) | No es dato. De ella salen el **código** de la estación y el **periodo** `AAAA-MM`; el nombre del archivo no se usa. Sin esa línea → 422. |
| Columnas | Se reconocen por su texto (sin tildes ni mayúsculas); el orden no importa. |
| `S/D` o vacío | Nulo en cualquier columna. |
| `-888` | Traza de lluvia: **0 en la precipitación** (`VALOR_888=cero`, S-12); **nulo** en temperatura y humedad. |
| Filas rechazadas (con número y motivo) | Fecha fuera del periodo, fecha repetida, precipitación fuera de [0, 500], temperatura fuera de [-30, 45] o mínima > máxima, humedad fuera de [0, 100]. |
| Estación | Debe existir y estar activa (422 si no). |
| Pie (`Fuente:`, `Leyenda:`) | Se ignora. |

### 4.2 CSV diario genérico (varias estaciones; CLI `qhawai cargar-csv` y `POST /admin/datos`)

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
| precipitacion_mm | sí | `S/D` → nulo; `-888` → 0 si `VALOR_888=cero`; número ≥ 0 y ≤ 500 |
| temp_max_c, temp_min_c | no | `S/D`/`-888` → nulo; [-30, 45] |

También acepta el Excel/CSV del expediente SENAMHI (`CODIGO, NOBRE, AÑO, MES, DIA, TMAX, TMIN, HR_M, PP`);
el histórico 1993-2025 se siembra con `qhawai importar-historico` (`lector_historico.py`, mismas reglas).
Estaciones: `db/seed/estaciones.csv` (`codigo,nombre,provincia,distrito,latitud,longitud,altitud_m`).

## 5. Variables del modelo (17, notebook final)

Definidas una sola vez en `shared/qhawai_features/variables_modelo.py` y usadas igual para entrenar
(`scripts/entrenar_v1.py`, reentrenamiento) y para predecir. Paridad con el notebook:
`shared/qhawai_features/tests/test_variables_modelo.py`.

| Variable | Definición (estación, mes t) |
|---|---|
| `pp` | Lluvia del mes t (mm) |
| `pp_l1`, `pp_l2`, `pp_l3` | Lluvia de t−1, t−2, t−3 |
| `spi3`, `spi6` | SPI-3 y SPI-6 de t (parámetros fijos, §2.2) |
| `spi3_l1` | SPI-3 de t−1 |
| `dspi3` | `spi3 − spi3_l1` |
| `anom2` | `(pp + pp_l1) − (clim_t + clim_l1)` |
| `clim_t1` | Lluvia media del mes calendario t+1 (años ≤ 2014) |
| `peso_t1` | `clim_t1 / (clim_l1 + clim_t + clim_t1)` |
| `spi3_reg` | Media del SPI-3 de t de todas las estaciones con dato |
| `mes_sin`, `mes_cos` | `sin(2π·mes/12)`, `cos(2π·mes/12)` con el mes de **t** (S-8 resuelto) |
| `alt`, `lat`, `lon` | Altitud y coordenadas de la estación |

`clim_*` es la climatología mensual con años ≤ 2014 (sin fuga de información). Si falta alguna
variable (mes nulo o sin SPI), no se predice esa estación en esa fecha. Para los escenarios t+2 y
t+3, la lluvia de los meses futuros se rellena con `clim` (ADR-34).

### JSON de metadatos del modelo (`models/{version}.json`)

Lo escribe el ml-service al entrenar (`scripts/entrenar_v1.py` o «Reentrenar»). Ejemplo resumido de `v1.json`:

```json
{
  "version": "v1",
  "algoritmo": "Árbol de decisión",
  "sklearn_version": "1.9.1",
  "umbral": 0.55,
  "features": ["pp", "pp_l1", "pp_l2", "pp_l3", "spi3", "spi6", "spi3_l1", "dspi3", "anom2",
               "clim_t1", "peso_t1", "spi3_reg", "mes_sin", "mes_cos", "alt", "lat", "lon"],
  "mes_ciclico": "t",
  "metricas": {"f1_prueba": 0.6355, "roc_auc_prueba": 0.9049, "...": "por conjunto"},
  "division": {"entrenamiento": "1993-2014 + 2026 en adelante", "validacion": "2015-2019", "prueba": "2020-2025"},
  "seleccion": {"Árbol de decisión": {"umbral": 0.55, "f1_validacion": "..."}},
  "filas": {"entrenamiento": 2468, "validacion": 584, "prueba": 568}
}
```

- `features`: nombres exactos de las columnas usadas en `fit`, **en ese orden**. Cada elemento
  puede ser un texto (columna = nombre canónico) o `{"columna", "canonico"}` cuando difieren (lo usan
  los modelos de ejemplo de 11 variables; el backend traduce los nombres antiguos con `ALIAS_VARIABLES`).
- `umbral` y `features` son **obligatorios**; no hay valor por defecto.
- **Modelo servido:** `v1.pkl` es el notebook final reentrenado en Qhawai con scikit-learn 1.9.1
  (ADR-36). El `modelo_sequia.joblib` original (1.6.1) no se sirve.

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
