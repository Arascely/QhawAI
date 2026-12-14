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
- `modelo_sequia.joblib` no lo carga el ml-service (scikit-learn 1.6.1); queda como referencia.
  Se sirve `v1.pkl`, que reproduce sus resultados (ADR-36 en `specs/04-decisiones.md`).

## v1 y versiones siguientes (fuera de git)

- `spi_params.json`: parámetros gamma del notebook (ajuste 1993-2014). Se importan con
  `qhawai importar-parametros-spi` y **no se reajustan** (ADR-32).
- `v1.pkl` + `v1.json`: el modelo del notebook reentrenado con scikit-learn 1.9.1 por
  `scripts/entrenar_v1.py` (comprueba F1 0,6355 y ROC-AUC 0,9049 en prueba). El script imprime los SHA-256.
- `v2`, `v3`…: los escribe el ml-service al pulsar **Reentrenar** (`POST /model/train`); nunca
  sobrescribe una versión existente. El JSON guarda métricas, división y umbral elegido.
