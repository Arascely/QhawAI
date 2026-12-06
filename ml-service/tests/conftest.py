"""Modelos diminutos entrenados al vuelo en un directorio temporal."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import sklearn
from fastapi.testclient import TestClient
from qhawai_ml.api import crear_app
from qhawai_ml.config import ConfiguracionML
from qhawai_ml.servicio import ServicioModelo
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

COLUMNAS = {"spi3": "spi3_t", "pp_t": "precip_t", "altitud": "altitud_m"}
TOKEN = "token-de-pruebas"


def sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _datos():
    rng = np.random.default_rng(0)
    X = pd.DataFrame(
        {
            "spi3": rng.normal(size=200),
            "pp_t": rng.gamma(2, 30, 200),
            "altitud": rng.uniform(2500, 3500, 200),
        }
    )
    y = (X["spi3"] + rng.normal(scale=0.5, size=200) < -0.8).astype(int)
    return X, y


ESTIMADORES = {
    "lr": LogisticRegression(max_iter=500),
    "arbol": DecisionTreeClassifier(max_depth=3, random_state=0),
    "mlp": MLPClassifier(hidden_layer_sizes=(5,), max_iter=500, random_state=0),
}


def crear_modelo(directorio: Path, nombre: str, tipo: str = "lr", **extra_json) -> tuple[str, str]:
    X, y = _datos()
    pipeline = Pipeline([("escalador", StandardScaler()), ("modelo", ESTIMADORES[tipo])]).fit(X, y)
    joblib.dump(pipeline, directorio / f"{nombre}.pkl")
    metadatos = {
        "version": nombre,
        "algoritmo": type(ESTIMADORES[tipo]).__name__,
        "sklearn_version": sklearn.__version__,
        "umbral": 0.4,
        "features": [{"columna": c, "canonico": k} for c, k in COLUMNAS.items()],
        "metricas": {"f1": 0.6},
        **extra_json,
    }
    (directorio / f"{nombre}.json").write_text(json.dumps(metadatos), encoding="utf-8")
    return sha(directorio / f"{nombre}.pkl"), sha(directorio / f"{nombre}.json")


@pytest.fixture
def modelos(tmp_path):
    return tmp_path


@pytest.fixture
def servicio(modelos):
    return ServicioModelo(modelos)


@pytest.fixture
def cliente(modelos, servicio):
    hashes = crear_modelo(modelos, "v1")
    servicio.cargar("v1", *hashes)
    config = ConfiguracionML(modelos_dir=modelos, ml_token_interno=TOKEN)
    return TestClient(crear_app(servicio, config))


def instancia(**features):
    base = {"spi3_t": -1.2, "precip_t": 20.0, "altitud_m": 3000.0}
    base.update(features)
    return {"estacion_id": 1, "fecha_base": "2026-03", "features": base}
