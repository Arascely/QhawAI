# M5 — Mapa interactivo de Ayacucho (API y datos) y reportes PDF

**Requisitos:** RF-70…RF-79 · **Casos de uso:** CU-23…CU-26

## 1. Datos geográficos

| Capa | Fuente | Carga |
|---|---|---|
| Límites **distritales** y **provinciales** del departamento de Ayacucho (ubigeo `05xxxx`) | INEI, mediante la descarga publicada en GEO GPS Perú (shapefile). La URL exacta y la fecha de corte se registran en `fuente_geografica`. | `db/geo/cargar_limites.sh` |
| Estaciones | `db/seed/estaciones.csv` | Seed (paso 3) |

### Proceso de carga (`db/geo/cargar_limites.sh`, se ejecuta una vez)

```mermaid
flowchart LR
    A[Archivo .zip descargado manualmente a db/geo/fuentes/] --> B[Verificar SHA-256 con db/geo/fuentes.sha256]
    B --> C[shp2pgsql → esquema staging]
    C --> D[Filtrar ubigeo LIKE '05%', ST_Transform a 4326, ST_MakeValid, ST_Multi]
    D --> E[distrito: geom, geom_simplificada, punto_interior, area_km2]
    E --> F[provincia = ST_Union de sus distritos]
    F --> G[departamento = ST_Union de provincias]
    G --> H[estacion.distrito_ubigeo = ST_Contains]
    H --> I[Generar celda_grilla recortada al departamento]
    I --> J[Registrar fuente_geografica: url, sha256, fecha, licencia]
```

- Los shapefiles **no se versionan** en git (son pesados y tienen licencia propia). Solo se versiona
  `db/geo/fuentes.sha256`, para que todos carguen exactamente el mismo archivo.
- `shp2pgsql` ya viene en la imagen `postgis/postgis`, así que no hace falta GDAL.
- `geom_simplificada = ST_SimplifyPreserveTopology(geom, 0.001)` (≈ 100 m) para que las respuestas pesen poco.

## 2. Riesgo por estación → grilla IDW → distritos → provincias

```mermaid
flowchart TD
    P[(prediccion: riesgo_ajustado por estación, fecha_objetivo y modelo)] --> IDW
    G[(celda_grilla: centros fijos)] --> IDW[InterpoladorIDW]
    IDW --> RC[Riesgo y confianza por celda]
    RC --> D[Distrito = promedio de sus celdas; si no tiene ninguna, IDW en punto_interior]
    D --> PR[Provincia = promedio ponderado por área de sus distritos + máximo]
    RC --> S[(capa_mapa: snapshot GeoJSON + ETag sha256)]
    D --> RZ[(riesgo_zona)]
    PR --> S
    RZ --> S
    S --> R[(Redis)]
    S --> CDN[Purgar URLs en Cloudflare]
    RZ --> N[NotificarAlertasZona M2]
```

### 2.1 Interpolación IDW (servicio de dominio `InterpoladorIDW`, Python puro)

- Entradas: estaciones con `riesgo_ajustado` para `(fecha_objetivo, modelo)` y los puntos a evaluar.
- Distancia: haversine en km (radio 6371 km).
- `w_i = 1 / d_i^p`, con `p = IDW_POTENCIA = 2`, usando todas las estaciones con predicción
  (o las `IDW_K_VECINOS = 12` más cercanas).
- `riesgo(x) = Σ w_i·r_i / Σ w_i`. Si `d_i < 0,1 km`, se usa directamente `r_i`.
- Con menos de 3 estaciones con predicción, **no se genera** la grilla y la API responde
  `"estado": "insuficiente"`.
- El resultado es lo que pide el mapa: rojo cerca de las estaciones en riesgo y más claro al
  alejarse, porque el peso decae con la distancia.

> **Limitación conocida:** IDW ignora la altitud y el relieve andino. Se documenta en la API
> (`metodo: "IDW p=2"`) y se refleja en la confianza.

### 2.2 Confianza

Según la distancia `d_min` a la estación más cercana:

| Confianza | Condición (configurable) |
|---|---|
| `alta` | `d_min ≤ 15 km` (`CONFIANZA_ALTA_KM`) |
| `media` | `15 < d_min ≤ 35 km` (`CONFIANZA_MEDIA_KM`) |
| `baja` | `d_min > 35 km` |

En un distrito o provincia se usa la distancia desde su `punto_interior`.

### 2.3 Grilla

- Resolución `GRILLA_RESOLUCION_GRADOS = 0.05` (≈ 5,5 km): cerca de 1 400 celdas cuyo centro cae
  dentro del departamento.
- `celda_grilla` es **fija**: se genera una vez, junto con su `distrito_ubigeo` y la distancia a
  cada estación. Cada precálculo solo combina pesos (milisegundos).

### 2.4 Cuándo se precalcula

El caso de uso `PrecalcularMapa(fecha_objetivo, modelo)` se ejecuta:
- al final de `GenerarPredicciones` (carga de CSV, regeneración, activación de un modelo);
- después de `RegistrarEstadoENSO`;
- con `qhawai mapa precalcular` (CLI) o `POST /admin/mapa/precalcular`.

Calcula los snapshots de los **dos** modelos asignados (`estandar` y `mejor`, ver M7) y los guarda
en `capa_mapa` (persistente) y en Redis. Las lecturas solo sirven el snapshot, sin cálculo en línea.

## 3. Acceso por plan (una URL = una sola variante)

| Endpoint | Visitante / Gratis | Básico | Pro | Empresa / Owner | Caché |
|---|---|---|---|---|---|
| `GET /mapa/provincias` | ✔ modelo estándar | ✔ | ✔ | ✔ | pública (CDN) |
| `GET /mapa/grilla` | ✔ modelo estándar | ✔ | ✔ | ✔ | pública (CDN) |
| `GET /mapa/distritos` | ✖ 401 | sus zonas, estándar | sus zonas, mejor | todas, mejor | `private, no-store` + Redis interno |
| `GET /zonas` (catálogo de distritos, sin riesgo) | ✔ | ✔ | ✔ | ✔ | pública |
| `GET /zonas/{ubigeo}` (detalle + estaciones cercanas) | ✖ | si es su zona | si es su zona | ✔ | privada |
| `GET /zonas/{ubigeo}/historial` | ✖ | si es su zona | si es su zona | ✔ | privada |
| `GET /reportes/zonas.pdf` | ✖ | ✖ | ✖ | ✔ (`reportes:pdf`) | privada |

**Regla de diseño:** una respuesta cacheable por el CDN **nunca** depende de quién la pide. Lo que
varía por plan está en rutas autenticadas con `Cache-Control: private, no-store`. Así se evita que
Cloudflare sirva datos de pago a un visitante (Cloudflare no respeta `Vary: Authorization`).

## 4. Formatos de respuesta

### `GET /mapa/provincias?fecha=YYYY-MM`
`FeatureCollection` de `MultiPolygon` (geometría simplificada). Propiedades de cada provincia:
`ubigeo`, `nombre`, `riesgo` (promedio ponderado por área), `riesgo_max`, `nivel_riesgo`,
`confianza`, `ajuste_enso_aplicado`. A nivel de colección: `fecha_objetivo`, `modelo` (`estandar`),
`metodo`, `generado_en`, `enso`.

### `GET /mapa/grilla?fecha=YYYY-MM&formato=geojson|matriz`
- `geojson` (por defecto): un `Polygon` por celda, con `riesgo`, `nivel_riesgo`, `confianza`,
  `distancia_km` y `estacion_cercana`.
- `matriz` (compacto, para mapas de calor): `{origen:[lon,lat], paso:0.05, filas, columnas,
  riesgo:[…], confianza:[…]}`, con `null` fuera del departamento.

### `GET /mapa/distritos?fecha=YYYY-MM`
Igual que provincias, pero por distrito, filtrado por las zonas del token.

### `GET /zonas/{ubigeo}`
Riesgo actual del distrito, confianza, las 3 estaciones más cercanas (distancia y su predicción)
y el estado ENSO.

## 5. Reporte PDF (plan Empresa)

`GET /reportes/zonas.pdf?fecha=YYYY-MM&ubigeos=050101,050402` (sin `ubigeos` = todo el departamento).
- Contenido: portada (fecha objetivo, modelo y versión, estado ENSO), mapa coroplético por distrito,
  tabla por distrito (probabilidad del modelo, riesgo ajustado, nivel, confianza), estaciones usadas,
  nota metodológica (IDW, limitaciones) y descargo de responsabilidad.
- `ReportePort.generar(datos) -> bytes`; adaptador `ReportePdfReportLab` (ReportLab + mapa dibujado
  con matplotlib, sin dependencias del sistema).
- Se cachea en Redis 1 h con clave `sha256(ubigeos + fecha + etag_snapshot)`. Límite de 10 reportes por hora por usuario.
- Cabeceras: `Content-Disposition: attachment; filename="qhawai-2026-04.pdf"`, `Cache-Control: private, no-store`.

## 6. Comportamiento interno

| Capa | Elementos |
|---|---|
| **Dominio** | `Celda`, `Zona` (distrito o provincia), `Confianza`, `InterpoladorIDW`, `AgregadorZonas`, `NivelRiesgo` |
| **Casos de uso** | `PrecalcularMapa`, `ObtenerCapaMapa` (snapshot + ETag), `ObtenerDistritos` (filtra por zonas), `ObtenerDetalleZona`, `ObtenerHistorialZona`, `GenerarReportePdf` |
| **Puertos** | `GeografiaRepository` (provincias, distritos, celdas), `RiesgoZonaRepository`, `CapaMapaRepository`, `PrediccionRepository`, `CachePort`, `CdnPort`, `ReportePort` |
| **Adaptadores** | Repositorios SQLAlchemy + GeoAlchemy2 (`ST_AsGeoJSON` se genera **en el precálculo**, no al leer), `CacheRedis`, `CdnCloudflare` (purga por URL con un token de API de alcance mínimo) y `CdnNulo` (local), `ReportePdfReportLab` |

## 7. Tablas

### `provincia`
| Columna | Tipo | Restricciones |
|---|---|---|
| ubigeo | `CHAR(4)` | PK |
| nombre | `VARCHAR(80)` | NOT NULL |
| geom | `GEOMETRY(MultiPolygon, 4326)` | NOT NULL |
| geom_simplificada | `GEOMETRY(MultiPolygon, 4326)` | NOT NULL |
| punto_interior | `GEOMETRY(Point, 4326)` | NOT NULL |
| area_km2 | `NUMERIC(10,2)` | NOT NULL |

Índice `GIST (geom)`.

### `distrito`
Mismas columnas que `provincia`, más `ubigeo CHAR(6)` PK y `provincia_ubigeo CHAR(4)` FK.
Índices `GIST (geom)` y `(provincia_ubigeo)`.

### `fuente_geografica`
`id`, `nombre`, `url`, `sha256 CHAR(64)`, `fecha_corte DATE`, `licencia`, `crs_origen`, `cargado_en`.

### `celda_grilla`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `INT` | PK |
| fila, columna | `SMALLINT` | `UNIQUE (fila, columna)` |
| centro | `GEOMETRY(Point, 4326)` | NOT NULL |
| geom | `GEOMETRY(Polygon, 4326)` | NOT NULL |
| distrito_ubigeo | `CHAR(6)` | FK → distrito |
| resolucion | `NUMERIC(5,3)` | NOT NULL |

Índices `GIST (geom)` y `(distrito_ubigeo)`.

### `riesgo_zona`
| Columna | Tipo | Restricciones |
|---|---|---|
| ubigeo | `VARCHAR(6)` | distrito (6) o provincia (4) |
| nivel_zona | `VARCHAR(9)` | `CHECK IN ('distrito','provincia')` |
| fecha_objetivo | `DATE` | NOT NULL |
| modelo_version_id | `INT` | FK → modelo_version |
| probabilidad_modelo, riesgo_ajustado | `NUMERIC(5,4)` | NOT NULL |
| riesgo_max | `NUMERIC(5,4)` | NULL (solo provincias) |
| nivel_riesgo | `VARCHAR(10)` | NOT NULL |
| confianza | `VARCHAR(5)` | `CHECK IN ('alta','media','baja')` |
| distancia_km | `NUMERIC(6,2)` | NOT NULL |
| estacion_cercana_id | `INT` | FK → estacion |
| ajuste_enso_aplicado | `BOOLEAN` | NOT NULL |
| calculado_en | `TIMESTAMPTZ` | NOT NULL |

PK `(ubigeo, fecha_objetivo, modelo_version_id)`; índice `(fecha_objetivo, modelo_version_id, nivel_zona)`.

### `capa_mapa` (snapshots servidos por la API)
| Columna | Tipo | Restricciones |
|---|---|---|
| tipo | `VARCHAR(20)` | `provincias`, `grilla_geojson`, `grilla_matriz`, `distritos` |
| fecha_objetivo | `DATE` | |
| modelo_version_id | `INT` | FK |
| contenido | `JSONB` | NOT NULL |
| etag | `CHAR(64)` | sha256 del contenido serializado |
| generado_en | `TIMESTAMPTZ` | NOT NULL |

PK `(tipo, fecha_objetivo, modelo_version_id)`.

## 8. Caché

| Clave Redis | TTL | Cache-Control (origen) |
|---|---|---|
| `qhawai:v1:mapa:{tipo}:{fecha}:{modelo}` | `CACHE_TTL_MAPA=3600` | público: `public, max-age=300, s-maxage=3600, stale-while-revalidate=600` |
| `qhawai:v1:zonas:catalogo` | 86400 | `public, max-age=3600, s-maxage=86400` |
| `qhawai:v1:pdf:{sha256}` | 3600 | `private, no-store` |

Después de cada precálculo: se reemplazan las claves en Redis y `CdnPort.purgar(urls)` purga las URLs
públicas afectadas (`/mapa/provincias?fecha=…`, `/mapa/grilla?…`, y las versiones sin `fecha`).

## 9. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | IDW: en una estación devuelve su valor; equidistante → promedio; el peso decrece con la distancia; menos de 3 estaciones → insuficiente | `tests/unit/test_interpolador_idw.py` |
| Unitario | Confianza en los bordes (15 km, 35 km); agregación por área; distrito sin celdas → IDW en punto interior | `tests/unit/test_agregador_zonas.py` |
| Unitario | `PrecalcularMapa` genera los snapshots de los dos modelos, invalida la caché, purga el CDN y llama a `NotificarAlertasZona` | `tests/unit/test_precalcular_mapa.py` |
| Integración (PostGIS) | Carga de un *fixture* pequeño (2 provincias, 3 distritos en GeoJSON): `ST_MakeValid`, unión de provincias, recorte de celdas, `ST_Contains` estación → distrito | `tests/integracion/test_geografia.py` |
| Integración | Snapshot en `capa_mapa` + Redis; el ETag cambia solo si cambia el contenido | `tests/integracion/test_capa_mapa.py` |
| API | Acceso por plan (tabla §3), `ETag`/304, `Cache-Control` público vs. privado, `formato=matriz` | `tests/api/test_mapa.py`, `test_zonas.py` |
| API | PDF: `Content-Type`, empieza con `%PDF`, sin scope → 403, límite → 429 | `tests/api/test_reportes.py` |
| E2E | Cargar CSV → `/mapa/grilla` cambia → el distrito suscrito recibe la alerta | `tests-e2e/test_flujo_mapa.py` |
| Carga (k6) | `/mapa/provincias` y `/mapa/grilla` con 100 VUs, p95 < 500 ms | `tests-load/mapa.js` |
