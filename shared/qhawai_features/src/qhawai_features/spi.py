"""Índice de Precipitación Estandarizado (SPI) — interfaz `CalculadorSPI` e implementación por defecto.

Implementación por defecto (supuesto S-7, pendiente de confirmar con el notebook):
- Suma móvil de `escala` meses (nula si algún mes de la ventana es nulo).
- Por mes calendario: gamma por máxima verosimilitud con `floc=0` sobre las sumas > 0 del periodo
  de calibración (1993-01…2014-12) + probabilidad de ceros `q`.
- SPI = Φ⁻¹(q + (1 − q)·G(x; α, β)), acotado a ±3,5.

Para cambiar de método basta con otra clase que cumpla `CalculadorSPI`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from .mes import Mes

LIMITE_SPI = 3.5


@dataclass(frozen=True, slots=True)
class ParametrosSPI:
    """Parámetros calibrados para una estación, una escala y un mes calendario."""

    escala: int
    mes_calendario: int
    alfa: float
    beta: float
    prob_cero: float
    n_muestras: int


@dataclass(frozen=True, slots=True)
class PeriodoCalibracion:
    desde: Mes
    hasta: Mes

    def contiene(self, mes: Mes) -> bool:
        return self.desde <= mes <= self.hasta


class CalculadorSPI(Protocol):
    """Puerto: cualquier método de cálculo de SPI que el sistema pueda usar."""

    def calibrar(
        self, serie: Mapping[Mes, float | None], escala: int, periodo: PeriodoCalibracion
    ) -> dict[int, ParametrosSPI]:
        """Devuelve parámetros por mes calendario (1..12). Los meses sin datos suficientes se omiten."""
        ...

    def calcular(
        self,
        serie: Mapping[Mes, float | None],
        escala: int,
        parametros: Mapping[int, ParametrosSPI],
    ) -> dict[Mes, float]:
        """SPI por mes para toda la serie, usando parámetros ya calibrados."""
        ...


def sumas_moviles(serie: Mapping[Mes, float | None], escala: int) -> dict[Mes, float | None]:
    """Suma de los `escala` meses que terminan en cada mes. Nula si falta algún mes."""
    if escala < 1:
        raise ValueError("la escala debe ser ≥ 1")
    resultado: dict[Mes, float | None] = {}
    for mes in sorted(serie):
        ventana = [serie.get(mes.anterior(k)) for k in range(escala)]
        resultado[mes] = None if any(v is None for v in ventana) else float(sum(ventana))  # type: ignore[arg-type]
    return resultado


def categoria_spi(valor: float) -> str:
    """Categoría de McKee (ver specs/README.md)."""
    if valor >= 2.0:
        return "extremadamente_humedo"
    if valor >= 1.5:
        return "muy_humedo"
    if valor >= 1.0:
        return "moderadamente_humedo"
    if valor > -1.0:
        return "normal"
    if valor > -1.5:
        return "sequia_moderada"
    if valor > -2.0:
        return "sequia_severa"
    return "sequia_extrema"


class CalculadorSPIGammaMLE:
    """Gamma (MLE, floc=0) + probabilidad de ceros. Usa scipy."""

    def __init__(self, min_muestras: int = 15, min_positivos: int = 3) -> None:
        self.min_muestras = min_muestras
        self.min_positivos = min_positivos

    def calibrar(
        self, serie: Mapping[Mes, float | None], escala: int, periodo: PeriodoCalibracion
    ) -> dict[int, ParametrosSPI]:
        from scipy import stats

        sumas = sumas_moviles(serie, escala)
        parametros: dict[int, ParametrosSPI] = {}
        for mes_calendario in range(1, 13):
            muestras = [
                valor
                for mes, valor in sumas.items()
                if valor is not None and mes.mes == mes_calendario and periodo.contiene(mes)
            ]
            positivos = [v for v in muestras if v > 0]
            if len(muestras) < self.min_muestras or len(positivos) < self.min_positivos:
                continue
            alfa, _loc, beta = stats.gamma.fit(positivos, floc=0)
            parametros[mes_calendario] = ParametrosSPI(
                escala=escala,
                mes_calendario=mes_calendario,
                alfa=float(alfa),
                beta=float(beta),
                prob_cero=(len(muestras) - len(positivos)) / len(muestras),
                n_muestras=len(muestras),
            )
        return parametros

    def calcular(
        self,
        serie: Mapping[Mes, float | None],
        escala: int,
        parametros: Mapping[int, ParametrosSPI],
    ) -> dict[Mes, float]:
        sumas = sumas_moviles(serie, escala)
        resultado: dict[Mes, float] = {}
        for mes, valor in sumas.items():
            p = parametros.get(mes.mes)
            if valor is None or p is None:
                continue
            resultado[mes] = spi_desde_parametros(valor, p)
        return resultado


def spi_desde_parametros(valor: float, p: ParametrosSPI) -> float:
    """Transforma una suma de precipitación en SPI con parámetros ya calibrados."""
    from scipy import stats

    acumulada = p.prob_cero + (1 - p.prob_cero) * float(
        stats.gamma.cdf(valor, p.alfa, scale=p.beta)
    )
    # Evita ±infinito en los extremos de la normal.
    acumulada = min(max(acumulada, 1e-12), 1 - 1e-12)
    spi = float(stats.norm.ppf(acumulada))
    if math.isnan(spi):  # pragma: no cover - defensivo
        raise ValueError("SPI no definido")
    return round(max(-LIMITE_SPI, min(LIMITE_SPI, spi)), 3)
