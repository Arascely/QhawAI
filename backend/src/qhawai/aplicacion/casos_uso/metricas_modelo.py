"""Lectura de las métricas guardadas de una versión de modelo."""

from __future__ import annotations

from collections.abc import Mapping

from qhawai.aplicacion.puertos_datos import VersionModelo


def f1_prueba(version: VersionModelo | None) -> float | None:
    """F1 en prueba (2020-2025) guardado al registrar (plano) o al reentrenar (prueba.f1)."""
    metricas = (version.metricas if version else None) or {}
    anidado = metricas.get("prueba")
    if isinstance(anidado, Mapping):
        valor = anidado.get("f1")
    else:  # metadatos del notebook (f1_prueba) o de los modelos de ejemplo (f1)
        valor = metricas.get("f1_prueba", metricas.get("f1"))
    return float(valor) if valor is not None else None
