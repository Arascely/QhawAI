# /db — migraciones y seed

| Ruta | Contenido |
|---|---|
| `alembic.ini`, `migraciones/` | Migraciones Alembic. El esquema se define en `backend/src/qhawai/adaptadores/salida/sql/tablas.py`. |
| `seed/estaciones.csv` | **Provisional (S-10)**: 12 estaciones con coordenadas aproximadas. Reemplázalo por el CSV real con las mismas columnas. |
| `seed/planes.json` | Planes y capacidades (M2). |
| `geo/` | Carga de límites de Ayacucho. Ver `geo/README.md`. |

```bash
docker compose run --rm migrador                           # migraciones + seed (idempotente)
docker compose run --rm backend qhawai crear-owner         # owner desde ADMIN_EMAIL / ADMIN_PASSWORD
docker compose run --rm backend qhawai cargar-csv /app/db/seed/ejemplo_diario.csv
```
