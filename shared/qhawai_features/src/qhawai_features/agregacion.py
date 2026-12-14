"""Agregación de precipitación diaria a mensual por días válidos (RF-10, supuesto S-9).

Reglas:
- Los días se cuentan contra el **calendario**, no contra las filas: un día ausente es un faltante.
- Si `dias_validos / dias_en_mes < min_fraccion` el mes es nulo.
- Modo `sumar` (por defecto, regla del notebook y de Power BI; S-9 resuelto): total = suma de los
  días válidos, sin imputación, redondeada a 1 decimal.
  Modo `escalar`: total = suma_validos × dias_en_mes / dias_validos.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from .mes import Mes

MARCAS_NULO_POR_DEFECTO: tuple[str, ...] = ("S/D", "-888", "-888.0", "-888.00")


class ModoAgregacion(StrEnum):
    ESCALAR = "escalar"
    SUMAR = "sumar"


@dataclass(frozen=True, slots=True)
class ConfigAgregacion:
    min_fraccion_dias_validos: float = 0.9
    modo: ModoAgregacion = ModoAgregacion.SUMAR

    def __post_init__(self) -> None:
        if not 0 < self.min_fraccion_dias_validos <= 1:
            raise ValueError("min_fraccion_dias_validos debe estar en (0, 1]")


@dataclass(frozen=True, slots=True)
class ValorMensual:
    mes: Mes
    precipitacion_mm: float | None
    dias_validos: int
    dias_en_mes: int

    @property
    def es_nulo(self) -> bool:
        return self.precipitacion_mm is None


def normalizar_valor(
    texto: str | None, marcas_nulo: Iterable[str] = MARCAS_NULO_POR_DEFECTO
) -> float | None:
    """Convierte el texto de una celda del CSV en número o None.

    `S/D`, `-888` (y cualquier marca configurada) o celdas vacías → None.
    Cualquier otro texto no numérico lanza ValueError (la fila se rechaza).
    """
    if texto is None:
        return None
    limpio = texto.strip()
    if limpio == "" or limpio.upper() in {m.upper() for m in marcas_nulo}:
        return None
    return float(limpio.replace(",", "."))


def agregar_mes(
    mes: Mes, valores_por_dia: Mapping[date, float | None], config: ConfigAgregacion
) -> ValorMensual:
    """Agrega los días de un mes. Ignora fechas que no pertenezcan a `mes`."""
    validos = [
        valor
        for fecha, valor in valores_por_dia.items()
        if valor is not None and fecha.year == mes.anio and fecha.month == mes.mes
    ]
    dias_en_mes = mes.dias()
    dias_validos = len(validos)
    if dias_validos == 0 or dias_validos / dias_en_mes < config.min_fraccion_dias_validos:
        return ValorMensual(mes, None, dias_validos, dias_en_mes)
    total = float(sum(validos))
    if config.modo is ModoAgregacion.ESCALAR:
        total = total * dias_en_mes / dias_validos
    return ValorMensual(mes, round(total, 1), dias_validos, dias_en_mes)


def agregar_serie(
    valores_por_dia: Mapping[date, float | None], config: ConfigAgregacion
) -> dict[Mes, ValorMensual]:
    """Agrega una serie diaria completa (de una estación) a meses."""
    por_mes: dict[Mes, dict[date, float | None]] = defaultdict(dict)
    for fecha, valor in valores_por_dia.items():
        por_mes[Mes.de_fecha(fecha)][fecha] = valor
    return {mes: agregar_mes(mes, dias, config) for mes, dias in sorted(por_mes.items())}
