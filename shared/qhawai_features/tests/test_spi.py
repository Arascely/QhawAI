import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from qhawai_features.agregacion import ConfigAgregacion, agregar_serie
from qhawai_features.mes import Mes
from qhawai_features.spi import (
    CalculadorSPIGammaMLE,
    ParametrosSPI,
    PeriodoCalibracion,
    categoria_spi,
    spi_desde_parametros,
    sumas_moviles,
)

PERIODO = PeriodoCalibracion(Mes(1993, 1), Mes(2014, 12))


def test_sumas_moviles_nulas_si_falta_un_mes():
    serie = {
        Mes(2020, 1): 1.0,
        Mes(2020, 2): 2.0,
        Mes(2020, 3): 3.0,
        Mes(2020, 4): None,
        Mes(2020, 5): 5.0,
    }
    s = sumas_moviles(serie, 3)
    assert s[Mes(2020, 3)] == 6.0
    assert s[Mes(2020, 1)] is None  # faltan meses previos
    assert s[Mes(2020, 4)] is None and s[Mes(2020, 5)] is None


@pytest.mark.parametrize(
    ("valor", "categoria"),
    [
        (2.1, "extremadamente_humedo"),
        (1.7, "muy_humedo"),
        (1.2, "moderadamente_humedo"),
        (0.0, "normal"),
        (-0.99, "normal"),
        (-1.0, "sequia_moderada"),
        (-1.6, "sequia_severa"),
        (-2.0, "sequia_extrema"),
    ],
)
def test_categorias_mckee(valor, categoria):
    assert categoria_spi(valor) == categoria


@pytest.fixture
def mensual(serie_diaria_sintetica):
    return {
        m: v.precipitacion_mm
        for m, v in agregar_serie(serie_diaria_sintetica, ConfigAgregacion()).items()
    }


def test_calibra_solo_con_periodo(mensual):
    calc = CalculadorSPIGammaMLE()
    params = calc.calibrar(mensual, 3, PERIODO)
    assert set(params) == set(range(1, 13))
    # 22 años de calibración → como máximo 22 muestras por mes calendario
    assert all(p.n_muestras <= 22 for p in params.values())


def test_datos_fuera_del_periodo_no_cambian_la_calibracion(mensual):
    calc = CalculadorSPIGammaMLE()
    base = calc.calibrar(mensual, 3, PERIODO)
    alterada = {
        m: (v * 10 if v is not None and m > Mes(2015, 6) else v) for m, v in mensual.items()
    }
    assert calc.calibrar(alterada, 3, PERIODO) == base


def test_spi_en_calibracion_tiene_media_cero_y_desvio_uno(mensual):
    calc = CalculadorSPIGammaMLE()
    params = calc.calibrar(mensual, 3, PERIODO)
    valores = [v for m, v in calc.calcular(mensual, 3, params).items() if PERIODO.contiene(m)]
    media = sum(valores) / len(valores)
    desvio = math.sqrt(sum((v - media) ** 2 for v in valores) / len(valores))
    assert abs(media) < 0.1
    assert 0.85 < desvio < 1.15


def test_mes_sin_muestras_suficientes_se_omite():
    serie = {Mes(1993, 1).desplazar(i): 10.0 for i in range(24)}  # solo 2 años
    assert CalculadorSPIGammaMLE().calibrar(serie, 3, PERIODO) == {}


def test_prob_cero():
    p = ParametrosSPI(3, 7, alfa=2.0, beta=5.0, prob_cero=0.5, n_muestras=22)
    assert spi_desde_parametros(0.0, p) == 0.0  # H(0) = q = 0.5 → Φ⁻¹(0.5) = 0


@given(st.floats(min_value=0, max_value=5000, allow_nan=False))
def test_spi_acotado(valor):
    p = ParametrosSPI(3, 1, alfa=1.5, beta=40.0, prob_cero=0.1, n_muestras=22)
    assert -3.5 <= spi_desde_parametros(valor, p) <= 3.5


# ── Referencia del notebook (S-7, RNF-13) ──
# Reemplazar por valores exportados del notebook: (estación, mes, escala, spi_esperado).
VALORES_REFERENCIA_NOTEBOOK: list[tuple[str, str, int, float]] = []


@pytest.mark.skipif(not VALORES_REFERENCIA_NOTEBOOK, reason="pendiente S-7: valores del notebook")
def test_coincide_con_notebook():  # pragma: no cover - se activa al cargar los valores
    pytest.fail("Cargar la serie de la estación y comparar con tolerancia ± 0.01")
