# Límites de Ayacucho (M5, RF-70)

Mientras no haya límites oficiales, `qhawai seed` genera una **geografía provisional**
(11 provincias por Voronoi de capitales sobre un contorno aproximado, un distrito capital por
provincia). Sirve solo para desarrollo y se marca `provisional = true` en `fuente_geografica`.

## Cargar los límites oficiales (INEI vía GEO GPS Perú)

1. Descarga el shapefile de **límites distritales** (INEI) desde GEO GPS Perú y guárdalo en
   `db/geo/fuentes/` (por ejemplo, `distritos_inei.zip`). Ese archivo **no** se sube a git.
2. Registra su SHA-256 en `db/geo/fuentes.sha256` (sí se sube a git):
   ```bash
   cd db/geo/fuentes && sha256sum distritos_inei.zip > ../fuentes.sha256
   ```
3. Ejecuta la carga dentro del contenedor de PostGIS (`shp2pgsql` ya viene incluido):
   ```bash
   docker compose exec -e ARCHIVO=distritos_inei.zip postgres sh /geo/cargar_limites.sh
   docker compose run --rm backend qhawai regenerar-grilla
   ```

Variables opcionales de `cargar_limites.sh` (cambian según la versión del shapefile):
`COL_UBIGEO` (por defecto `UBIGEO`), `COL_DISTRITO` (`DISTRITO`), `COL_PROVINCIA` (`PROVINCIA`),
`SRID_ORIGEN` (`4326`).
