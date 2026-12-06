"""Construcción del vector de features canónicas (specs/03-modelo-de-datos.md §5).

Este módulo es la **única** definición de cómo se calcula cada feature: lo usa el backend en
producción y debe usarlo el notebook al entrenar, para que ambos calculen exactamente lo mismo.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .mes import Mes

FEATURES_CANONICAS: tuple[str, ...] = (
    "precip_t",
    "precip_t1",
    "precip_t2",
    "precip_t3",
    "spi3_t",
    "spi6_t",
    "mes_sin",
    "mes_cos",
    "altitud_m",
    "latitud",
    "longitud",
)


class MesCiclico(StrEnum):
    """Qué mes se codifica con seno/coseno (supuesto S-8; se define en el JSON del modelo)."""

    BASE = "t"  # último mes observado
    OBJETIVO = "t+1"  # mes que se predice


@dataclass(frozen=True, slots=True)
class ConfigFeatures:
    mes_ciclico: MesCiclico = MesCiclico.BASE
    periodo_ciclico: int = 12


@dataclass(frozen=True, slots=True)
class AtributosEstacion:
    altitud_m: float
    latitud: float
    longitud: float


class FeatureFaltante(ValueError):
    """No se puede construir el vector porque falta un dato (mes nulo, SPI no calculable…)."""

    def __init__(self, feature: str, mes: Mes | None = None) -> None:
        self.feature = feature
        self.mes = mes
        detalle = f" en {mes}" if mes else ""
        super().__init__(f"falta {feature}{detalle}")


class FeatureDesconocida(ValueError):
    """El modelo pide una feature que este catálogo no sabe calcular."""


def codificacion_ciclica(mes: int, periodo: int = 12) -> tuple[float, float]:
    """(sin, cos) de 2π·mes/periodo, redondeados para estabilidad."""
    angulo = 2 * math.pi * mes / periodo
    return round(math.sin(angulo), 6), round(math.cos(angulo), 6)


def construir_features(
    fecha_base: Mes,
    precipitacion: Mapping[Mes, float | None],
    spi3: Mapping[Mes, float],
    spi6: Mapping[Mes, float],
    estacion: AtributosEstacion,
    requeridas: tuple[str, ...] | list[str] = FEATURES_CANONICAS,
    config: ConfigFeatures | None = None,
) -> dict[str, float]:
    """Devuelve {nombre_canónico: valor} para las features `requeridas` en `fecha_base` (mes t)."""
    config = config or ConfigFeatures()
    desconocidas = [f for f in requeridas if f not in FEATURES_CANONICAS]
    if desconocidas:
        raise FeatureDesconocida(f"features no soportadas: {', '.join(desconocidas)}")

    mes_ciclo = fecha_base if config.mes_ciclico is MesCiclico.BASE else fecha_base.siguiente()
    seno, coseno = codificacion_ciclica(mes_ciclo.mes, config.periodo_ciclico)

    def precip(rezago: int) -> float:
        mes = fecha_base.anterior(rezago)
        valor = precipitacion.get(mes)
        if valor is None:
            raise FeatureFaltante(f"precip_t{rezago or ''}", mes)
        return float(valor)

    def spi(serie: Mapping[Mes, float], nombre: str) -> float:
        if fecha_base not in serie:
            raise FeatureFaltante(nombre, fecha_base)
        return float(serie[fecha_base])

    calculadores = {
        "precip_t": lambda: precip(0),
        "precip_t1": lambda: precip(1),
        "precip_t2": lambda: precip(2),
        "precip_t3": lambda: precip(3),
        "spi3_t": lambda: spi(spi3, "spi3_t"),
        "spi6_t": lambda: spi(spi6, "spi6_t"),
        "mes_sin": lambda: seno,
        "mes_cos": lambda: coseno,
        "altitud_m": lambda: float(estacion.altitud_m),
        "latitud": lambda: float(estacion.latitud),
        "longitud": lambda: float(estacion.longitud),
    }
    return {nombre: calculadores[nombre]() for nombre in requeridas}
