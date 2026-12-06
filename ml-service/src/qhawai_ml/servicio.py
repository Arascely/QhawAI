"""Servicio de modelo: carga verificada, intercambio atómico e inferencia."""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from qhawai_ml.errores import ArtefactoInvalido, FeaturesInvalidas, SinModelo, SklearnIncompatible
from qhawai_ml.integridad import ruta_segura, verificar_hash
from qhawai_ml.metadatos import Metadatos, leer_metadatos

log = logging.getLogger("qhawai_ml")


@dataclass(frozen=True, slots=True)
class ModeloCargado:
    metadatos: Metadatos
    estimador: Any
    indice_positivo: int
    sha256_artefacto: str
    sha256_metadatos: str
    cargado_en: str


def _mayor_menor(version: str) -> tuple[str, ...]:
    return tuple(version.split(".")[:2])


class ServicioModelo:
    def __init__(self, modelos_dir: Path, sklearn_esperado: str | None = None) -> None:
        self.modelos_dir = modelos_dir
        self.sklearn_esperado = sklearn_esperado
        self._actual: ModeloCargado | None = None
        self._lock = threading.Lock()

    @property
    def actual(self) -> ModeloCargado | None:
        return self._actual

    def cargar(self, version: str, sha256_artefacto: str, sha256_metadatos: str) -> ModeloCargado:
        """Valida TODO antes de reemplazar el modelo activo. Si algo falla, el anterior sigue."""
        ruta_json = ruta_segura(self.modelos_dir, version, ".json")
        ruta_pkl = ruta_segura(self.modelos_dir, version, ".pkl")
        sha_json = verificar_hash(ruta_json, sha256_metadatos)
        sha_pkl = verificar_hash(ruta_pkl, sha256_artefacto)  # antes de deserializar
        metadatos = leer_metadatos(ruta_json, version)

        import sklearn

        instalada = sklearn.__version__
        for requerida, origen in (
            (metadatos.sklearn_version, "el JSON del modelo"),
            (self.sklearn_esperado, "SKLEARN_VERSION"),
        ):
            if requerida and _mayor_menor(requerida) != _mayor_menor(instalada):
                raise SklearnIncompatible(
                    f"{origen} declara scikit-learn {requerida}, pero el servicio tiene {instalada}. "
                    "Reentrena o guarda el modelo con la misma versión (los pickles no son portables)."
                )

        import joblib

        try:
            estimador = joblib.load(ruta_pkl)
        except Exception as error:
            raise ArtefactoInvalido(f"no se pudo deserializar el modelo: {error}") from error
        if not hasattr(estimador, "predict_proba"):
            raise ArtefactoInvalido("el estimador no tiene predict_proba")
        columnas = [f.columna for f in metadatos.features]
        entrenadas = getattr(estimador, "feature_names_in_", None)
        if entrenadas is not None and list(entrenadas) != columnas:
            raise ArtefactoInvalido(
                f"las columnas del JSON {columnas} no coinciden con las del entrenamiento {list(entrenadas)}"
            )
        clases = list(getattr(estimador, "classes_", [0, 1]))
        if metadatos.clase_positiva not in clases:
            raise ArtefactoInvalido(
                f"la clase positiva {metadatos.clase_positiva} no está en {clases}"
            )
        nuevo = ModeloCargado(
            metadatos, estimador, clases.index(metadatos.clase_positiva), sha_pkl, sha_json,
            datetime.now(UTC).isoformat(),
        )  # fmt: skip
        with self._lock:
            self._actual = nuevo  # intercambio atómico
        log.info("modelo %s cargado (%s)", version, metadatos.algoritmo)
        return nuevo

    def predecir(
        self, instancias: Sequence[Mapping[str, Any]]
    ) -> tuple[ModeloCargado, list[float]]:
        modelo = self._actual
        if modelo is None:
            raise SinModelo("no hay modelo cargado")
        requeridas = set(modelo.metadatos.canonicas)
        errores = []
        for i, instancia in enumerate(instancias):
            recibidas = set(instancia["features"])
            for falta in sorted(requeridas - recibidas):
                errores.append({"campo": f"instancias.{i}.features.{falta}", "mensaje": "falta"})
            for sobra in sorted(recibidas - requeridas):
                errores.append(
                    {"campo": f"instancias.{i}.features.{sobra}", "mensaje": "no la usa el modelo"}
                )
            for nombre, valor in instancia["features"].items():
                if not isinstance(valor, int | float) or not math.isfinite(valor):
                    errores.append(
                        {
                            "campo": f"instancias.{i}.features.{nombre}",
                            "mensaje": "no es un número finito",
                        }
                    )
        if errores:
            raise FeaturesInvalidas("features incompatibles con el modelo cargado", errores)

        import pandas as pd

        filas = [
            {f.columna: float(inst["features"][f.canonico]) for f in modelo.metadatos.features}
            for inst in instancias
        ]
        X = pd.DataFrame(filas, columns=[f.columna for f in modelo.metadatos.features])  # noqa: N806
        probabilidades = modelo.estimador.predict_proba(X)[:, modelo.indice_positivo]
        return modelo, [round(float(p), 6) for p in probabilidades]
