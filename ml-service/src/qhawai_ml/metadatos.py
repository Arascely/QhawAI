"""Metadatos del modelo (`{version}.json`, specs/03-modelo-de-datos.md §5)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from qhawai_ml.errores import MetadatosInvalidos


@dataclass(frozen=True, slots=True)
class Feature:
    columna: str
    canonico: str


@dataclass(frozen=True, slots=True)
class Metadatos:
    version: str
    algoritmo: str
    sklearn_version: str
    umbral: float
    features: tuple[Feature, ...]
    mes_ciclico: str = "t"
    metricas: dict[str, float] = field(default_factory=dict)
    entrenado_en: str | None = None
    clase_positiva: int = 1

    @property
    def canonicas(self) -> tuple[str, ...]:
        return tuple(f.canonico for f in self.features)


def leer_metadatos(ruta: Path, version_esperada: str) -> Metadatos:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise MetadatosInvalidos(f"JSON ilegible: {error}") from error
    errores = []
    for campo in ("umbral", "features", "sklearn_version"):
        if campo not in datos:
            errores.append({"campo": campo, "mensaje": "obligatorio"})
    if errores:
        raise MetadatosInvalidos("faltan campos obligatorios en el JSON del modelo", errores)
    if datos.get("version", version_esperada) != version_esperada:
        raise MetadatosInvalidos("la versión del JSON no coincide con el nombre del archivo")
    umbral = datos["umbral"]
    if not isinstance(umbral, int | float) or not 0 < umbral < 1:
        raise MetadatosInvalidos("umbral debe estar en (0, 1)")
    features = []
    for f in datos["features"]:
        if isinstance(f, str):
            f = {"columna": f}
        if not isinstance(f, dict) or not f.get("columna"):
            raise MetadatosInvalidos("cada feature necesita 'columna'")
        features.append(Feature(f["columna"], f.get("canonico") or f["columna"]))
    if not features or len({f.canonico for f in features}) != len(features):
        raise MetadatosInvalidos("lista de features vacía o con nombres repetidos")
    if datos.get("mes_ciclico", "t") not in ("t", "t+1"):
        raise MetadatosInvalidos("mes_ciclico debe ser 't' o 't+1'")
    return Metadatos(
        version=version_esperada,
        algoritmo=str(datos.get("algoritmo", "desconocido")),
        sklearn_version=str(datos["sklearn_version"]),
        umbral=float(umbral),
        features=tuple(features),
        mes_ciclico=datos.get("mes_ciclico", "t"),
        metricas={k: float(v) for k, v in (datos.get("metricas") or {}).items()},
        entrenado_en=datos.get("entrenado_en"),
        clase_positiva=int(datos.get("clase_positiva", 1)),
    )
