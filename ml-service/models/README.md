# Modelos

Cada versión son dos archivos: `{version}.pkl` (Pipeline scikit-learn guardado con joblib) y
`{version}.json` (metadatos: features, umbral, `sklearn_version`, métricas). Ver `specs/03-modelo-de-datos.md §5`.

- Solo se versionan los modelos **de ejemplo** (`ejemplo-*`), entrenados con datos sintéticos por
  `ml-service/scripts/entrenar_ejemplo.py`. **No sirven para predecir sequía real.**
- Los modelos reales se copian aquí, pero no se suben a git (`.gitignore`).
- Antes de usarlos, registra sus SHA-256 (`POST /admin/modelos`) o ponlos en `.env`
  (`MODELO_*_SHA256`). El ml-service se niega a cargar un archivo cuyo hash no coincida.
