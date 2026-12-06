"""Entrena los modelos DE EJEMPLO con datos sintéticos y escribe .pkl + .json + SHA-256.

Uso (desde la raíz del monorepo, con shared/qhawai_features instalado):
    python ml-service/scripts/entrenar_ejemplo.py

Sirve como plantilla para guardar el modelo real del notebook:
  - Pipeline completo (escalador + clasificador) con joblib.
  - JSON con el orden de columnas, su nombre canónico, el umbral elegido en validación,
    la versión de scikit-learn y las métricas.
⚠ Los modelos de ejemplo NO predicen sequía real: se entrenan con lluvia sintética.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from qhawai_features.dataset import construir_dataset_estacion
from qhawai_features.features import FEATURES_CANONICAS, AtributosEstacion
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

DESTINO = Path(__file__).resolve().parents[1] / "models"

# El modelo logístico usa nombres de columna distintos para demostrar el mapeo columna→canónico.
COLUMNAS_LOGISTICA = {
    "precip_t": "pp_t", "precip_t1": "pp_lag1", "precip_t2": "pp_lag2", "precip_t3": "pp_lag3",
    "spi3_t": "spi3", "spi6_t": "spi6", "mes_sin": "mes_sin", "mes_cos": "mes_cos",
    "altitud_m": "altitud", "latitud": "lat", "longitud": "lon",
}  # fmt: skip


def lluvia_sintetica(semilla: int) -> dict[date, float | None]:
    rng = random.Random(semilla)
    factor = 0.7 + 0.6 * rng.random()
    datos: dict[date, float | None] = {}
    dia = date(1993, 1, 1)
    # Persistencia mensual: años secos y húmedos para que haya señal predecible.
    anomalia = 1.0
    while dia <= date(2024, 12, 31):
        if dia.day == 1:
            anomalia = 0.6 * anomalia + 0.4 * rng.lognormvariate(0, 0.5)
        prob = (0.6 if dia.month in (12, 1, 2, 3) else 0.08) * min(anomalia, 2)
        datos[dia] = round(rng.expovariate(1 / (8 * factor)), 1) if rng.random() < prob else 0.0
        dia += timedelta(days=1)
    return datos


def dataset() -> pd.DataFrame:
    filas = []
    for i in range(12):
        atributos = AtributosEstacion(2500 + 100 * i, -12.9 - 0.2 * i, -74.9 + 0.1 * i)
        filas += construir_dataset_estacion(lluvia_sintetica(100 + i), atributos)
    return pd.DataFrame(filas)


def mejor_umbral(y: np.ndarray, p: np.ndarray) -> float:
    candidatos = np.arange(0.1, 0.9, 0.01)
    return float(max(candidatos, key=lambda u: f1_score(y, p >= u, zero_division=0)))


def guardar(
    version: str, algoritmo: str, pipeline: Pipeline, columnas: dict[str, str], df: pd.DataFrame
) -> None:
    entrenamiento = df[df.fecha_base <= "2014-12"]
    validacion = df[df.fecha_base > "2014-12"]
    nombres = [columnas[c] for c in FEATURES_CANONICAS]

    def X(parte: pd.DataFrame) -> pd.DataFrame:
        return parte[list(FEATURES_CANONICAS)].rename(columns=columnas)[nombres]

    pipeline.fit(X(entrenamiento), entrenamiento.sequia_t1)
    p = pipeline.predict_proba(X(validacion))[:, 1]
    umbral = round(mejor_umbral(validacion.sequia_t1.to_numpy(), p), 2)
    metricas = {
        "f1": round(f1_score(validacion.sequia_t1, p >= umbral), 3),
        "roc_auc": round(roc_auc_score(validacion.sequia_t1, p), 3),
    }
    ruta_pkl, ruta_json = DESTINO / f"{version}.pkl", DESTINO / f"{version}.json"
    joblib.dump(pipeline, ruta_pkl)
    metadatos = {
        "version": version,
        "algoritmo": algoritmo,
        "sklearn_version": sklearn.__version__,
        "umbral": umbral,
        "mes_ciclico": "t",
        "features": [{"columna": columnas[c], "canonico": c} for c in FEATURES_CANONICAS],
        "metricas": metricas,
        "entrenado_en": date.today().isoformat(),
        "periodo_entrenamiento": ["1993-01", "2014-12"],
        "nota": "EJEMPLO con datos sintéticos; no usar para decisiones reales.",
    }
    # LF explícito: el SHA-256 debe ser igual en Windows y Linux.
    with ruta_json.open("w", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(metadatos, ensure_ascii=False, indent=2) + "\n")
    for ruta in (ruta_pkl, ruta_json):
        print(f"{hashlib.sha256(ruta.read_bytes()).hexdigest()}  {ruta.name}")
    print(f"  -> {algoritmo}: umbral={umbral}, métricas={metricas}")


def main() -> None:
    DESTINO.mkdir(exist_ok=True)
    df = dataset()
    identidad = {c: c for c in FEATURES_CANONICAS}
    guardar(
        "ejemplo-arbol", "DecisionTreeClassifier",
        Pipeline([("escalador", StandardScaler()),
                  ("modelo", DecisionTreeClassifier(max_depth=4, class_weight="balanced", random_state=0))]),
        identidad, df,
    )  # fmt: skip
    guardar(
        "ejemplo-logistica", "LogisticRegression",
        Pipeline([("escalador", StandardScaler()),
                  ("modelo", LogisticRegression(class_weight="balanced", max_iter=1000))]),
        COLUMNAS_LOGISTICA, df,
    )  # fmt: skip


if __name__ == "__main__":
    main()
