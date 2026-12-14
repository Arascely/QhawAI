"""Variables del modelo oficial (notebook final `Prediccion_Sequia_Ayacucho_final.ipynb`).

Réplica exacta, sin pandas, de la sección 5 del notebook. Para cada estación y mes t:

| Variable  | Definición |
|-----------|------------|
| pp        | lluvia del mes t (mm) |
| pp_l1..3  | lluvia de t−1, t−2, t−3 |
| spi3, spi6| SPI-3 y SPI-6 de t (gamma con los parámetros FIJOS del ajuste 1993-2014) |
| spi3_l1   | SPI-3 de t−1 |
| dspi3     | spi3 − spi3_l1 |
| anom2     | (pp + pp_l1) − (clim_t + clim_l1) |
| clim_t1   | lluvia media del mes calendario t+1 (años ≤ 2014) |
| peso_t1   | clim_t1 / (clim_l1 + clim_t + clim_t1) |
| spi3_reg  | media del SPI-3 de t de todas las estaciones con dato |
| mes_sin/cos | sin/cos(2π·mes/12), mes de t |
| alt, lat, lon | atributos de la estación |

Objetivo: `sequia_t1` = SPI-3 de t+1 ≤ −1. Los parámetros gamma y la climatología **nunca se
reajustan** con datos nuevos: se calcularon solo con 1993-2014 (sin fuga de información).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .mes import Mes, rango_meses
from .spi import ParametrosSPI, sumas_moviles

VARIABLES_MODELO: tuple[str, ...] = (
    "pp", "pp_l1", "pp_l2", "pp_l3", "spi3", "spi6", "spi3_l1", "dspi3", "anom2",
    "clim_t1", "peso_t1", "spi3_reg", "mes_sin", "mes_cos", "alt", "lat", "lon",
)  # fmt: skip
FIN_ENTRENAMIENTO = 2014  # último año usado para gamma y climatología
UMBRAL_SEQUIA = -1.0
LIMITE_PROBABILIDAD = 1e-6  # el notebook acota la probabilidad acumulada a [1e-6, 1 − 1e-6]

# Parámetros por estación → escala → mes calendario. None = el notebook no ajustó ese mes.
ParametrosEstaciones = Mapping[str, Mapping[int, Mapping[int, ParametrosSPI | None]]]


@dataclass(frozen=True, slots=True)
class Ubicacion:
    alt: float
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class FilaVariables:
    codigo: str
    mes: Mes
    valores: dict[str, float | None]  # las 17 variables; None = falta el dato
    spi3_t1: float | None  # SPI-3 real del mes siguiente (None si aún no se conoce)

    @property
    def completa(self) -> bool:
        return all(v is not None for v in self.valores.values())

    @property
    def faltantes(self) -> list[str]:
        return [k for k, v in self.valores.items() if v is None]

    @property
    def sequia_t1(self) -> bool | None:
        return None if self.spi3_t1 is None else self.spi3_t1 <= UMBRAL_SEQUIA


# ───────────────────────────── Parámetros y SPI ─────────────────────────────


def leer_parametros_spi(datos: Mapping) -> dict[str, dict[int, dict[int, ParametrosSPI | None]]]:
    """Convierte el contenido de `spi_params.json` (exportado del notebook) en ParametrosSPI."""
    resultado: dict[str, dict[int, dict[int, ParametrosSPI | None]]] = {}
    for codigo, estacion in datos["estaciones"].items():
        por_escala: dict[int, dict[int, ParametrosSPI | None]] = {}
        for escala in datos.get("escalas", (3, 6)):
            meses = estacion.get(f"spi{escala}", {})
            por_escala[int(escala)] = {
                int(m): None if p is None else ParametrosSPI(
                    escala=int(escala), mes_calendario=int(m), alfa=float(p["alfa"]),
                    beta=float(p["beta"]), prob_cero=float(p["q"]), n_muestras=0,
                )
                for m, p in meses.items()
            }  # fmt: skip
        resultado[str(codigo).zfill(6)] = por_escala
    return resultado


def spi_gamma(acumulado: float, p: ParametrosSPI) -> float:
    """SPI exacto del notebook: Φ⁻¹(q + (1 − q)·G(x)), acotando la probabilidad a 1e-6."""
    from scipy import stats

    acumulada = p.prob_cero + (1 - p.prob_cero) * float(
        stats.gamma.cdf(acumulado, p.alfa, scale=p.beta)
    )
    acumulada = min(max(acumulada, LIMITE_PROBABILIDAD), 1 - LIMITE_PROBABILIDAD)
    return float(stats.norm.ppf(acumulada))


def serie_spi(
    mensual: Mapping[Mes, float | None],
    escala: int,
    parametros: Mapping[int, ParametrosSPI | None],
) -> dict[Mes, float | None]:
    """SPI-k de cada mes de la serie (None si falta un mes de la ventana o el parámetro)."""
    resultado: dict[Mes, float | None] = {}
    for mes, suma in sumas_moviles(mensual, escala).items():
        p = parametros.get(mes.mes)
        resultado[mes] = None if suma is None or p is None else spi_gamma(suma, p)
    return resultado


def climatologia(
    mensual: Mapping[Mes, float | None], hasta_anio: int = FIN_ENTRENAMIENTO
) -> dict[int, float | None]:
    """Lluvia media por mes calendario con los años ≤ `hasta_anio` (meses nulos excluidos)."""
    suma: dict[int, float] = dict.fromkeys(range(1, 13), 0.0)
    n: dict[int, int] = dict.fromkeys(range(1, 13), 0)
    for mes, valor in mensual.items():
        if valor is not None and mes.anio <= hasta_anio:
            suma[mes.mes] += valor
            n[mes.mes] += 1
    return {m: (suma[m] / n[m] if n[m] else None) for m in range(1, 13)}


# ───────────────────────────── Tabla de variables ─────────────────────────────


def _resta(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def construir_variables(
    mensual: Mapping[str, Mapping[Mes, float | None]],
    ubicaciones: Mapping[str, Ubicacion],
    parametros: ParametrosEstaciones,
    climatologias: Mapping[str, Mapping[int, float | None]],
    meses: Iterable[Mes],
) -> list[FilaVariables]:
    """Las 17 variables para cada estación de `mensual` y cada mes de `meses`.

    `mensual` debe traer TODAS las estaciones disponibles: `spi3_reg` es la media de todas ellas.
    """
    meses = sorted(set(meses))
    if not meses:
        return []
    spi: dict[str, dict[int, dict[Mes, float | None]]] = {
        codigo: {k: serie_spi(serie, k, parametros.get(codigo, {}).get(k, {})) for k in (3, 6)}
        for codigo, serie in mensual.items()
    }
    regional: dict[Mes, float | None] = {}
    for mes in meses:
        valores = [v for c in mensual if (v := spi[c][3].get(mes)) is not None]
        regional[mes] = sum(valores) / len(valores) if valores else None

    filas: list[FilaVariables] = []
    for codigo in sorted(mensual):
        serie, s3, s6 = mensual[codigo], spi[codigo][3], spi[codigo][6]
        clim = climatologias.get(codigo, {})
        ubic = ubicaciones[codigo]
        for t in meses:
            pp = [serie.get(t.anterior(r)) for r in range(4)]
            clim_t, clim_l1, clim_t1 = (
                clim.get(t.mes),
                clim.get(t.anterior().mes),
                clim.get(t.siguiente().mes),
            )
            spi3, spi3_l1 = s3.get(t), s3.get(t.anterior())
            anom2 = (
                None if None in (pp[0], pp[1], clim_t, clim_l1)
                else (pp[0] + pp[1]) - (clim_t + clim_l1)  # type: ignore[operator]
            )  # fmt: skip
            peso_t1 = (
                None if None in (clim_t, clim_l1, clim_t1)
                else clim_t1 / (clim_l1 + clim_t + clim_t1)  # type: ignore[operator]
            )  # fmt: skip
            angulo = 2 * math.pi * t.mes / 12
            valores: dict[str, float | None] = {
                "pp": pp[0], "pp_l1": pp[1], "pp_l2": pp[2], "pp_l3": pp[3],
                "spi3": spi3, "spi6": s6.get(t), "spi3_l1": spi3_l1, "dspi3": _resta(spi3, spi3_l1),
                "anom2": anom2, "clim_t1": clim_t1, "peso_t1": peso_t1, "spi3_reg": regional[t],
                "mes_sin": math.sin(angulo), "mes_cos": math.cos(angulo),
                "alt": ubic.alt, "lat": ubic.lat, "lon": ubic.lon,
            }  # fmt: skip
            filas.append(FilaVariables(codigo, t, valores, s3.get(t.siguiente())))
    return filas


def rango_series(mensual: Mapping[str, Mapping[Mes, float | None]]) -> list[Mes]:
    """Todos los meses desde el primero hasta el último con dato en alguna estación."""
    todos = [m for serie in mensual.values() for m in serie]
    return rango_meses(min(todos), max(todos)) if todos else []


def con_escenario(
    mensual: Mapping[Mes, float | None],
    clima: Mapping[int, float | None],
    desde: Mes,
    hasta: Mes,
) -> dict[Mes, float | None]:
    """Copia de la serie rellenando los meses `desde`…`hasta` con la climatología.

    Sirve para los escenarios t+2 y t+3: la lluvia futura no se conoce y se supone «normal».
    """
    extendida = dict(mensual)
    for mes in rango_meses(desde, hasta):
        extendida[mes] = clima.get(mes.mes)
    return extendida
