from datetime import date

import pytest
from qhawai_features.agregacion import (
    ConfigAgregacion,
    ModoAgregacion,
    agregar_mes,
    agregar_serie,
    normalizar_valor,
)
from qhawai_features.mes import Mes


@pytest.mark.parametrize("texto", ["S/D", "s/d", "-888", "-888.0", "", "  ", None])
def test_marcas_de_nulo(texto):
    assert normalizar_valor(texto) is None


def test_valor_numerico_y_coma_decimal():
    assert normalizar_valor("4.5") == 4.5
    assert normalizar_valor("4,5") == 4.5


def test_texto_invalido_lanza_error():
    with pytest.raises(ValueError):
        normalizar_valor("lluvia")


def _dias(mes: Mes, valor: float, faltantes: set[int] = frozenset()) -> dict:
    return {
        date(mes.anio, mes.mes, d): (None if d in faltantes else valor)
        for d in range(1, mes.dias() + 1)
    }


def test_mes_completo_suma():
    r = agregar_mes(Mes(2023, 4), _dias(Mes(2023, 4), 2.0), ConfigAgregacion())
    assert r.precipitacion_mm == 60.0 and r.dias_validos == 30 and r.dias_en_mes == 30


def test_cuenta_dias_del_calendario_no_filas():
    """Filas ausentes cuentan como faltantes: 26 de 30 días (< 90 %) → mes nulo."""
    dias = {date(2023, 4, d): 1.0 for d in range(1, 27)}
    r = agregar_mes(Mes(2023, 4), dias, ConfigAgregacion())
    assert r.es_nulo and r.dias_validos == 26


def test_modo_escalar():
    """28 de 30 días válidos (93 %) con 1 mm → 28 × 30/28 = 30 mm."""
    dias = _dias(Mes(2023, 4), 1.0, faltantes={29, 30})
    config = ConfigAgregacion(modo=ModoAgregacion.ESCALAR)
    assert agregar_mes(Mes(2023, 4), dias, config).precipitacion_mm == 30.0


def test_modo_sumar_por_defecto():
    """Regla del notebook (S-9): se suman los días válidos, sin imputar los faltantes."""
    dias = _dias(Mes(2023, 4), 1.0, faltantes={29, 30})
    assert agregar_mes(Mes(2023, 4), dias, ConfigAgregacion()).precipitacion_mm == 28.0


def test_umbral_configurable():
    dias = _dias(Mes(2023, 4), 1.0, faltantes=set(range(1, 11)))  # 20/30 = 66 %
    assert agregar_mes(Mes(2023, 4), dias, ConfigAgregacion()).es_nulo
    assert not agregar_mes(
        Mes(2023, 4), dias, ConfigAgregacion(min_fraccion_dias_validos=0.6)
    ).es_nulo


def test_bisiesto():
    dias = _dias(Mes(2024, 2), 1.0)
    r = agregar_mes(Mes(2024, 2), dias, ConfigAgregacion())
    assert r.dias_en_mes == 29 and r.precipitacion_mm == 29.0


def test_agregar_serie_agrupa_por_mes():
    dias = {**_dias(Mes(2023, 1), 1.0), **_dias(Mes(2023, 2), 2.0)}
    serie = agregar_serie(dias, ConfigAgregacion())
    assert [str(m) for m in serie] == ["2023-01", "2023-02"]
    assert serie[Mes(2023, 2)].precipitacion_mm == 56.0


def test_config_invalida():
    with pytest.raises(ValueError):
        ConfigAgregacion(min_fraccion_dias_validos=0)
