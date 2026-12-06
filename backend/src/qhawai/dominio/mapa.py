"""Interpolación IDW, confianza por distancia y agregación por zonas (M5 §2). Python puro."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

RADIO_TIERRA_KM = 6371.0


class Confianza(StrEnum):
    ALTA = "alta"
    MEDIA = "media"
    BAJA = "baja"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * RADIO_TIERRA_KM * math.asin(math.sqrt(a))


def clasificar_confianza(distancia_km: float, alta_km: float, media_km: float) -> Confianza:
    if distancia_km <= alta_km:
        return Confianza.ALTA
    if distancia_km <= media_km:
        return Confianza.MEDIA
    return Confianza.BAJA


@dataclass(frozen=True, slots=True)
class PuntoRiesgo:
    """Riesgo conocido en una estación."""

    estacion_id: int
    nombre: str
    lat: float
    lon: float
    riesgo_ajustado: float
    probabilidad_modelo: float


@dataclass(frozen=True, slots=True)
class ValorInterpolado:
    riesgo_ajustado: float
    probabilidad_modelo: float
    distancia_km: float
    estacion_cercana: PuntoRiesgo


class DatosInsuficientes(ValueError):
    """Menos estaciones con predicción que el mínimo para interpolar."""


@dataclass(frozen=True, slots=True)
class InterpoladorIDW:
    potencia: float = 2.0
    minimo_estaciones: int = 3
    distancia_exacta_km: float = 0.1

    def validar(self, puntos: Sequence[PuntoRiesgo]) -> None:
        if len(puntos) < self.minimo_estaciones:
            raise DatosInsuficientes(
                f"se necesitan ≥ {self.minimo_estaciones} estaciones con predicción"
            )

    def interpolar(self, puntos: Sequence[PuntoRiesgo], lat: float, lon: float) -> ValorInterpolado:
        self.validar(puntos)
        distancias = [(haversine_km(lat, lon, p.lat, p.lon), p) for p in puntos]
        d_min, cercana = min(distancias, key=lambda x: x[0])
        if d_min < self.distancia_exacta_km:
            return ValorInterpolado(
                cercana.riesgo_ajustado, cercana.probabilidad_modelo, d_min, cercana
            )
        pesos = [(1 / d**self.potencia, p) for d, p in distancias]
        total = sum(w for w, _ in pesos)
        riesgo = sum(w * p.riesgo_ajustado for w, p in pesos) / total
        prob = sum(w * p.probabilidad_modelo for w, p in pesos) / total
        return ValorInterpolado(round(riesgo, 4), round(prob, 4), round(d_min, 2), cercana)


def promedio(valores: Iterable[float]) -> float:
    lista = list(valores)
    return round(sum(lista) / len(lista), 4)


def promedio_ponderado(pares: Iterable[tuple[float, float]]) -> float:
    """[(valor, peso)] → Σ v·w / Σ w"""
    lista = list(pares)
    total = sum(w for _, w in lista)
    return round(sum(v * w for v, w in lista) / total, 4)
