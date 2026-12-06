"""Pipeline completo diario → features + objetivo, para usar en el notebook de entrenamiento.

Ejemplo (notebook):

    from qhawai_features.dataset import construir_dataset_estacion
    filas = construir_dataset_estacion(diarios, atributos)   # diarios: {date: float | None}
    df = pandas.DataFrame(filas)

Cada fila tiene las features canónicas en el mes t, el objetivo `sequia_t1` (SPI-3 en t+1 ≤ −1)
y las columnas auxiliares `fecha_base`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from .agregacion import ConfigAgregacion, agregar_serie
from .features import (
    FEATURES_CANONICAS,
    AtributosEstacion,
    ConfigFeatures,
    FeatureFaltante,
    construir_features,
)
from .mes import Mes
from .spi import CalculadorSPI, CalculadorSPIGammaMLE, ParametrosSPI, PeriodoCalibracion

UMBRAL_SEQUIA = -1.0
PERIODO_CALIBRACION_POR_DEFECTO = PeriodoCalibracion(Mes(1993, 1), Mes(2014, 12))


@dataclass(slots=True)
class SeriesEstacion:
    """Resultado intermedio: útil para inspeccionar cada etapa en el notebook."""

    mensual: dict[Mes, float | None]
    parametros: dict[int, dict[int, ParametrosSPI]] = field(
        default_factory=dict
    )  # escala → mes → p
    spi: dict[int, dict[Mes, float]] = field(default_factory=dict)  # escala → mes → valor


def procesar_estacion(
    diarios: Mapping[date, float | None],
    agregacion: ConfigAgregacion | None = None,
    calculador: CalculadorSPI | None = None,
    periodo: PeriodoCalibracion = PERIODO_CALIBRACION_POR_DEFECTO,
    escalas: tuple[int, ...] = (3, 6),
) -> SeriesEstacion:
    agregacion = agregacion or ConfigAgregacion()
    calculador = calculador or CalculadorSPIGammaMLE()
    mensual = {m: v.precipitacion_mm for m, v in agregar_serie(diarios, agregacion).items()}
    series = SeriesEstacion(mensual=mensual)
    for escala in escalas:
        params = calculador.calibrar(mensual, escala, periodo)
        series.parametros[escala] = params
        series.spi[escala] = calculador.calcular(mensual, escala, params)
    return series


def construir_dataset_estacion(
    diarios: Mapping[date, float | None],
    atributos: AtributosEstacion,
    config_features: ConfigFeatures | None = None,
    **kwargs: object,
) -> list[dict[str, object]]:
    series = procesar_estacion(diarios, **kwargs)  # type: ignore[arg-type]
    filas: list[dict[str, object]] = []
    for fecha_base in sorted(series.mensual):
        objetivo = series.spi[3].get(fecha_base.siguiente())
        if objetivo is None:
            continue
        try:
            feats = construir_features(
                fecha_base,
                series.mensual,
                series.spi[3],
                series.spi[6],
                atributos,
                FEATURES_CANONICAS,
                config_features,
            )
        except FeatureFaltante:
            continue
        filas.append(
            {"fecha_base": str(fecha_base), **feats, "sequia_t1": int(objetivo <= UMBRAL_SEQUIA)}
        )
    return filas
