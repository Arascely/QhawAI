# /db — migraciones y seed

| Ruta | Contenido |
|---|---|
| `alembic.ini`, `migraciones/` | Migraciones Alembic. El esquema se define en `backend/src/qhawai/adaptadores/salida/sql/tablas.py`. |
| `migraciones/versions/0002_ciclo_mensual.py` | Ciclo mensual: humedad y `origen` en mediciones; horizonte, escenario y verificación en predicciones. Idempotente. |
| `seed/estaciones.csv` | 12 estaciones con coordenadas de los metadatos SENAMHI (S-10). |
| `seed/planes.json` | Planes y capacidades (M2). |
| `geo/` | Carga de límites de Ayacucho. Ver `geo/README.md`. |

```bash
docker compose run --rm migrador                           # migraciones + seed (idempotente)
docker compose run --rm backend qhawai crear-owner         # owner desde ADMIN_EMAIL / ADMIN_PASSWORD
docker compose run --rm backend qhawai cargar-csv /app/db/seed/ejemplo_diario.csv
```

Para datos reales: `qhawai importar-parametros-spi` y `qhawai importar-historico` (ver README raíz).
