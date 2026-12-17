"""Entrenamiento con el procedimiento EXACTO del notebook final (secciones 6-10).

- División temporal fija: validación 2015-2019 y prueba 2020-2025 (intacta). Entrenamiento:
  1993-2014 más los meses nuevos (año ≥ 2026) que llegan con las cargas mensuales.
- Preprocesamiento: imputación por mediana + StandardScaler, ajustados solo con entrenamiento.
- Candidatos: regresión logística, árbol de decisión y Random Forest (rejillas del notebook).
- Hiperparámetros y umbral (0,10…0,85) se eligen por F1 en validación; el final es el de mayor F1
  en validación. La prueba solo se usa para informar y para comparar con el modelo activo.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from qhawai_ml.integridad import PATRON_VERSION, sha256_archivo

SEMILLA = 42
FIN_ENTRENAMIENTO, FIN_VALIDACION, INICIO_NUEVOS = 2014, 2019, 2026
NOMBRES = {
    "logistica": "Regresión logística",
    "arbol": "Árbol de decisión",
    "random_forest": "Random Forest",
}


@dataclass(frozen=True, slots=True)
class Fila:
    anio: int
    variables: Mapping[str, float]
    sequia_t1: int


def conjunto(anio: int) -> str:
    if anio <= FIN_ENTRENAMIENTO or anio >= INICIO_NUEVOS:
        return "entrenamiento"
    return "validacion" if anio <= FIN_VALIDACION else "prueba"


def _candidatos() -> dict[str, list[Any]]:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier

    return {
        "logistica": [LogisticRegression(C=c, class_weight="balanced", max_iter=3000) for c in (0.01, 0.1, 1, 10)],
        "arbol": [DecisionTreeClassifier(max_depth=d, min_samples_leaf=20, class_weight="balanced",
                                         random_state=SEMILLA) for d in (3, 4, 5, 6, 8)],
        "random_forest": [RandomForestClassifier(n_estimators=300, max_depth=d, min_samples_leaf=10,
                                                 class_weight="balanced", random_state=SEMILLA, n_jobs=-1)
                          for d in (4, 6, 8, None)],
    }  # fmt: skip


def metricas(y: Sequence[int], prob: Sequence[float], umbral: float) -> dict[str, float]:
    from sklearn.metrics import (
        accuracy_score,
        balanced_accuracy_score,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    pred = [int(p >= umbral) for p in prob]
    r = {
        "n": float(len(y)),
        "exactitud": accuracy_score(y, pred),
        "exactitud_balanceada": balanced_accuracy_score(y, pred),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred, zero_division=0),
    }
    if len(set(y)) == 2:
        r["roc_auc"] = roc_auc_score(y, prob)
    return {k: round(float(v), 4) for k, v in r.items()}


def _matriz(filas: Sequence[Fila], variables: Sequence[str]):
    import pandas as pd

    return pd.DataFrame(
        [{v: f.variables[v] for v in variables} for f in filas], columns=list(variables)
    )


def entrenar(
    filas: Sequence[Fila],
    variables: Sequence[str],
    version: str,
    modelos_dir: Path,
    activo: Any | None = None,
    umbral_activo: float | None = None,
    familia: str | None = None,
) -> dict[str, Any]:
    """Entrena, guarda `{version}.pkl` + `{version}.json` y compara con el modelo activo en prueba.

    `familia` fija el algoritmo (p. ej. "random_forest" para la ranura de pago); sin ella se
    elige la familia con mejor F1 en validación, como en el notebook.
    """
    import joblib
    import numpy as np
    import sklearn
    from sklearn.base import clone
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import f1_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if familia is not None and familia not in NOMBRES:
        raise ValueError(f"familia desconocida: {familia!r}")
    if not PATRON_VERSION.fullmatch(version):
        raise ValueError(f"versión inválida: {version!r}")
    if (modelos_dir / f"{version}.pkl").exists() or (modelos_dir / f"{version}.json").exists():
        raise ValueError(f"la versión {version} ya existe: no se sobrescribe un modelo")
    partes = {
        c: [f for f in filas if conjunto(f.anio) == c]
        for c in ("entrenamiento", "validacion", "prueba")
    }
    for nombre, filas_c in partes.items():
        if len({f.sequia_t1 for f in filas_c}) < 2:
            raise ValueError(f"el conjunto de {nombre} necesita casos con y sin sequía")
    X = {c: _matriz(fs, variables) for c, fs in partes.items()}  # noqa: N806
    y = {c: [f.sequia_t1 for f in fs] for c, fs in partes.items()}

    preprocesador = ColumnTransformer([("num", Pipeline([
        ("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), list(variables))])  # fmt: skip
    umbrales = np.round(np.arange(0.10, 0.90, 0.05), 2)
    elegidos: dict[str, dict[str, Any]] = {}
    candidatos = _candidatos()
    if familia is not None:
        candidatos = {familia: candidatos[familia]}
    for nombre_familia, modelos in candidatos.items():
        mejor: dict[str, Any] | None = None
        for modelo in modelos:
            pipe = Pipeline([("preprocessor", clone(preprocesador)), ("model", clone(modelo))])
            pipe.fit(X["entrenamiento"], y["entrenamiento"])
            p_val = pipe.predict_proba(X["validacion"])[:, 1]
            for u in umbrales:
                f1 = f1_score(y["validacion"], (p_val >= u).astype(int))
                if mejor is None or f1 > mejor["f1_validacion"]:
                    mejor = {"pipe": pipe, "umbral": float(u), "f1_validacion": float(f1)}
        elegidos[nombre_familia] = mejor  # type: ignore[assignment]
    final = max(elegidos, key=lambda k: elegidos[k]["f1_validacion"])
    pipe, umbral = elegidos[final]["pipe"], elegidos[final]["umbral"]

    resultado_conjuntos = {
        c: metricas(y[c], pipe.predict_proba(X[c])[:, 1].tolist(), umbral) for c in partes
    }
    comparacion = None
    if activo is not None and umbral_activo is not None:
        p_activo = activo.predict_proba(X["prueba"])[:, 1].tolist()
        comparacion = metricas(y["prueba"], p_activo, umbral_activo)

    modelos_dir.mkdir(parents=True, exist_ok=True)
    ruta_pkl, ruta_json = modelos_dir / f"{version}.pkl", modelos_dir / f"{version}.json"
    joblib.dump(pipe, ruta_pkl)
    metadatos = {
        "version": version,
        "algoritmo": NOMBRES[final],
        "sklearn_version": sklearn.__version__,
        "umbral": umbral,
        "features": list(variables),
        "mes_ciclico": "t",
        "metricas": {f"{k}_{c}": v for c, m in resultado_conjuntos.items() for k, v in m.items() if k != "n"},
        "entrenado_en": datetime.now(UTC).isoformat(timespec="seconds"),
        "division": {"entrenamiento": f"1993-{FIN_ENTRENAMIENTO} + {INICIO_NUEVOS} en adelante",
                     "validacion": f"{FIN_ENTRENAMIENTO + 1}-{FIN_VALIDACION}",
                     "prueba": f"{FIN_VALIDACION + 1}-{INICIO_NUEVOS - 1}"},
        "seleccion": {NOMBRES[k]: {"umbral": v["umbral"], "f1_validacion": round(v["f1_validacion"], 4)}
                      for k, v in elegidos.items()},
        "filas": {c: len(fs) for c, fs in partes.items()},
    }  # fmt: skip
    ruta_json.write_text(json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "version": version,
        "algoritmo": NOMBRES[final],
        "umbral": umbral,
        "metricas": resultado_conjuntos,
        "metricas_activo_prueba": comparacion,
        "sha256_artefacto": sha256_archivo(ruta_pkl),
        "sha256_metadatos": sha256_archivo(ruta_json),
        "filas": metadatos["filas"],
    }
