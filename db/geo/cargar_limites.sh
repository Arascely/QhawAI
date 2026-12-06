#!/bin/sh
# Carga los límites oficiales de Ayacucho en PostGIS (se ejecuta DENTRO del contenedor postgres).
# Verifica el SHA-256 antes de cargar (SEG-39). Ver db/geo/README.md.
set -eu
ARCHIVO="${ARCHIVO:?Indica ARCHIVO=nombre.zip (en /geo/fuentes)}"
COL_UBIGEO="${COL_UBIGEO:-UBIGEO}"
COL_DISTRITO="${COL_DISTRITO:-DISTRITO}"
COL_PROVINCIA="${COL_PROVINCIA:-PROVINCIA}"
SRID_ORIGEN="${SRID_ORIGEN:-4326}"
DIR=/geo/fuentes
PSQL="psql -v ON_ERROR_STOP=1 -U ${POSTGRES_USER} -d ${POSTGRES_DB}"

esperado=$(grep " ${ARCHIVO}\$" /geo/fuentes.sha256 2>/dev/null | cut -d' ' -f1 || true)
[ -n "$esperado" ] || { echo "Falta el hash de ${ARCHIVO} en db/geo/fuentes.sha256"; exit 1; }
real=$(sha256sum "${DIR}/${ARCHIVO}" | cut -d' ' -f1)
[ "$esperado" = "$real" ] || { echo "SHA-256 no coincide: esperado $esperado, obtenido $real"; exit 1; }

tmp=$(mktemp -d)
unzip -q -o "${DIR}/${ARCHIVO}" -d "$tmp"
shp=$(find "$tmp" -name '*.shp' | head -1)
[ -n "$shp" ] || { echo "No hay .shp dentro de ${ARCHIVO}"; exit 1; }

$PSQL -c "CREATE SCHEMA IF NOT EXISTS staging; DROP TABLE IF EXISTS staging.distritos;"
shp2pgsql -s "${SRID_ORIGEN}" -g geom -W UTF-8 "$shp" staging.distritos | $PSQL -q

$PSQL <<SQL
BEGIN;
DELETE FROM celda_grilla;
UPDATE estacion SET distrito_ubigeo = NULL;
DELETE FROM zona_suscrita WHERE distrito_ubigeo NOT IN (
  SELECT "${COL_UBIGEO}" FROM staging.distritos WHERE "${COL_UBIGEO}" LIKE '05%');
DELETE FROM distrito;
DELETE FROM provincia;

CREATE TEMP TABLE d AS
SELECT "${COL_UBIGEO}"::varchar(6) AS ubigeo,
       initcap("${COL_DISTRITO}") AS nombre,
       initcap("${COL_PROVINCIA}") AS provincia,
       ST_Multi(ST_MakeValid(ST_Transform(geom, 4326))) AS geom
FROM staging.distritos WHERE "${COL_UBIGEO}" LIKE '05%';

INSERT INTO provincia (ubigeo, nombre, geom, geom_simplificada, punto_interior, area_km2)
SELECT left(ubigeo, 4), min(provincia),
       ST_Multi(ST_Union(geom)),
       ST_Multi(ST_SimplifyPreserveTopology(ST_Union(geom), 0.001)),
       ST_PointOnSurface(ST_Union(geom)),
       round((ST_Area(ST_Union(geom)::geography) / 1e6)::numeric, 2)
FROM d GROUP BY left(ubigeo, 4);

INSERT INTO distrito (ubigeo, provincia_ubigeo, nombre, geom, geom_simplificada, punto_interior, area_km2)
SELECT ubigeo, left(ubigeo, 4), nombre, geom,
       ST_Multi(ST_SimplifyPreserveTopology(geom, 0.001)),
       ST_PointOnSurface(geom),
       round((ST_Area(geom::geography) / 1e6)::numeric, 2)
FROM d;

UPDATE estacion e SET distrito_ubigeo = di.ubigeo FROM distrito di
WHERE ST_Contains(di.geom, ST_SetSRID(ST_MakePoint(e.longitud, e.latitud), 4326));

INSERT INTO fuente_geografica (nombre, url, sha256, licencia, crs_origen, provisional)
VALUES ('INEI — límites distritales (GEO GPS Perú)', NULL, '${real}', 'INEI', 'EPSG:${SRID_ORIGEN}', false);
COMMIT;
SQL
rm -rf "$tmp"
echo "Límites cargados. Ahora ejecuta: qhawai regenerar-grilla"
