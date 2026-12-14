"""Las variables calculadas deben coincidir con las del notebook final (mes de referencia 2005-03)."""

import json
from pathlib import Path

import pytest
from qhawai_features.mes import Mes
from qhawai_features.variables_modelo import (
    VARIABLES_MODELO,
    Ubicacion,
    climatologia,
    con_escenario,
    construir_variables,
    leer_parametros_spi,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "notebook_2005_03.json").read_text("utf-8")
)


def _tabla():
    mensual = {
        c: {Mes.parse(m): v for m, v in serie.items()} for c, serie in FIXTURE["mensual"].items()
    }
    esperado = FIXTURE["esperado"]
    ubicaciones = {c: Ubicacion(e["alt"], e["lat"], e["lon"]) for c, e in esperado.items()}
    clima = {c: {int(m): v for m, v in cl.items()} for c, cl in FIXTURE["climatologia"].items()}
    parametros = leer_parametros_spi(FIXTURE["parametros"])
    return construir_variables(mensual, ubicaciones, parametros, clima, [Mes.parse(FIXTURE["mes"])])


def test_las_17_variables_coinciden_con_el_notebook():
    filas = {f.codigo: f for f in _tabla()}
    assert set(filas) == set(FIXTURE["esperado"])
    for codigo, esperado in FIXTURE["esperado"].items():
        fila = filas[codigo]
        assert tuple(fila.valores) == VARIABLES_MODELO
        for nombre in (*VARIABLES_MODELO, "spi3_t1"):
            obtenido = fila.spi3_t1 if nombre == "spi3_t1" else fila.valores[nombre]
            if esperado[nombre] is None:
                assert obtenido is None, f"{codigo}.{nombre}"
            else:
                assert obtenido == pytest.approx(esperado[nombre], abs=1e-9), f"{codigo}.{nombre}"


def test_ejemplo_la_quinua_del_notebook():
    quinua = next(f for f in _tabla() if f.codigo == "000663")
    assert quinua.completa
    assert quinua.valores["spi3"] == pytest.approx(-1.8357, abs=1e-4)  # sequía severa
    assert quinua.sequia_t1 is False  # en abril el SPI-3 se recupera (−0,85)


def test_estacion_incompleta_queda_marcada():
    coracora = next(f for f in _tabla() if f.codigo == "000743")
    assert not coracora.completa
    assert coracora.faltantes


def test_climatologia_solo_usa_anios_de_entrenamiento():
    serie = {Mes(2014, 1): 100.0, Mes(2013, 1): 50.0, Mes(2015, 1): 999.0, Mes(2012, 1): None}
    assert climatologia(serie)[1] == 75.0
    assert climatologia(serie)[2] is None


def test_escenario_rellena_con_climatologia():
    serie = {Mes(2026, 1): 80.0}
    extendida = con_escenario(serie, {2: 70.0, 3: 60.0}, Mes(2026, 2), Mes(2026, 3))
    assert extendida == {Mes(2026, 1): 80.0, Mes(2026, 2): 70.0, Mes(2026, 3): 60.0}
    assert serie == {Mes(2026, 1): 80.0}  # no modifica la original
