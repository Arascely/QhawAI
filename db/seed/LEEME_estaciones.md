# estaciones.csv — PROVISIONAL (supuesto S-10)

Las 12 estaciones, sus códigos (`PROV-xxx`) y coordenadas son **aproximadas**: sirven para
desarrollar mientras llega la lista oficial. Para reemplazarlas:

1. Sustituye `estaciones.csv` conservando las columnas
   `codigo,nombre,provincia,distrito,latitud,longitud,altitud_m`.
2. Ejecuta `docker compose run --rm migrador` (el seed hace *upsert* por `codigo`).

Excluidas del estudio: Lampa, Lucanas, Pauza y Chilcayoc.
