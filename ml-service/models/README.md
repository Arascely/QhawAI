# Modelos

Cada versión son dos archivos: `{version}.pkl` (Pipeline scikit-learn guardado con joblib) y
`{version}.json` (metadatos: features, umbral, `sklearn_version`, métricas). Ver `specs/03-modelo-de-datos.md §5`.

- Solo se versionan los modelos **de ejemplo** (`ejemplo-*`), entrenados con datos sintéticos por
  `ml-service/scripts/entrenar_ejemplo.py`. **No sirven para predecir sequía real.**
- Los modelos reales se copian aquí, pero no se suben a git (`.gitignore`).
- Antes de usarlos, registra sus SHA-256 (`POST /admin/modelos`) o ponlos en `.env`
  (`MODELO_*_SHA256`). El ml-service se niega a cargar un archivo cuyo hash no coincida.

## Modelo oficial (entregado el 2026-12-13, fuera de git)

| Archivo | SHA-256 |
|---|---|
| `modelo_sequia.joblib` | `22194de3948c05ec2f9d9bedcafeb7f8c979f4f5e3f2015eb106ce83e4ad340e` |
| `resultados_modelo.json` | `d45b6f14d1d7cc2c568fa6b2e5c6ff0bc0b6f6bf222b6bf04116001d548926e2` |

- Modelo final: **árbol de decisión**, umbral 0,55, 17 variables. Entrenado con scikit-learn **1.6.1**
  (leído del pickle con `pickletools`, sin ejecutarlo).
- `resultados_modelo.json` alimenta el frontend mediante `scripts/convertir_resultados.py`.
- `modelo_sequia.joblib` **todavía no lo carga el ml-service**: (1) no tiene el `.json` de metadatos
  que exige `metadatos.py`; (2) usa variables que no existen en `shared/qhawai_features`
  (`spi3_l1`, `dspi3`, `anom2`, `clim_t1`, `peso_t1`, `spi3_reg`), cuya definición falta en el repo;
  (3) el ml-service exige scikit-learn 1.9.1 (S-11).
