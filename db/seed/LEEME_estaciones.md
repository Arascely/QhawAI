# estaciones.csv — códigos REALES, coordenadas PROVISIONALES (supuesto S-10)

- **Códigos y nombres**: tomados del archivo SENAMHI del equipo (`Modelo/INF METEOROLOGICA DIARIA - 16209.xlsx`):
  16 estaciones, menos las excluidas Lampa (157223), Lucanas (157206), Pauza (000745) y Chilcayoc (156212).
- **Latitud, longitud, altitud, distrito**: **aproximados**. Reemplázalos por los oficiales de SENAMHI
  conservando las columnas `codigo,nombre,provincia,distrito,latitud,longitud,altitud_m` y ejecuta
  `docker compose run --rm migrador` (el seed hace *upsert* por `codigo`).
