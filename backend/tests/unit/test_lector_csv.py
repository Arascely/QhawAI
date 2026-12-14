from datetime import date

import pytest
from qhawai.adaptadores.entrada.lector_csv import leer_csv
from qhawai.dominio.errores import ErrorValidacion

DESDE, HOY = date(1993, 1, 1), date(2026, 6, 1)


def _leer(texto: str, codigo: str | None = None):
    return leer_csv(texto.encode(), codigo, DESDE, HOY)


def test_formato_basico_y_nulos():
    r = _leer(
        "estacion_codigo,fecha,precipitacion_mm,temp_max_c,temp_min_c\n"
        "A,2024-01-01,4.2,19.8,7.1\nA,2024-01-02,S/D,-888,6.9\nA,2024-01-03,-888,,\n"
    )
    assert len(r.filas) == 3 and r.valores_nulos == 2 and not r.rechazos
    assert r.filas[1].dia.temp_max_c is None


def test_punto_y_coma_bom_y_anio_mes_dia():
    contenido = "\ufeffanio;mes;dia;precipitacion_mm\n2024;2;29;1,5\n".encode()
    r = leer_csv(contenido, "A", DESDE, HOY)
    assert r.filas[0].fecha == date(2024, 2, 29) and r.filas[0].dia.precipitacion_mm == 1.5


@pytest.mark.parametrize(
    ("fila", "motivo"),
    [
        ("A,2024-02-30,1", "day"),
        ("A,1990-01-01,1", "periodo útil"),
        ("A,2030-01-01,1", "futura"),
        ("A,2024-01-01,-5", "fuera de rango"),
        ("A,2024-01-01,lluvia", "could not convert"),
        (",2024-01-01,1", "falta estacion_codigo"),
    ],
)
def test_rechazos_con_numero_de_fila(fila, motivo):
    r = _leer(f"estacion_codigo,fecha,precipitacion_mm\n{fila}\n")
    assert r.rechazos[0][0] == 2 and motivo in r.rechazos[0][1]


def test_fecha_repetida():
    r = _leer("estacion_codigo,fecha,precipitacion_mm\nA,2024-01-01,1\nA,2024-01-01,2\n")
    assert len(r.filas) == 1 and "repetida" in r.rechazos[0][1]


@pytest.mark.parametrize(
    "texto", ["", "fecha,lluvia\n2024-01-01,1\n", "fecha,precipitacion_mm\n2024-01-01,1\n"]
)
def test_cabeceras_invalidas(texto):
    with pytest.raises(ErrorValidacion):
        _leer(texto)


def test_no_utf8():
    with pytest.raises(ErrorValidacion):
        leer_csv("fecha,precipitación\n".encode("latin-1"), "A", DESDE, HOY)


def test_formato_del_archivo_senamhi_del_equipo():
    """Columnas CODIGO, NOMBRE, AÑO (mal codificado), MES, DIA, TMAX, TMIN, HR_M, PP."""
    texto = (
        "CODIGO,NOBRE,A\ufffdO,MES,DIA,TMAX,TMIN,HR_M,PP\n"
        "000660,HUANTA,1999,11,1,S/D,S/D,S/D,0\n"
        "000660,HUANTA,1999,11,2,22.1,8.0,S/D,-888\n"
    )
    r = leer_csv(texto.encode(), None, DESDE, HOY)
    assert [f.codigo for f in r.filas] == ["000660", "000660"]
    assert r.filas[1].dia.precipitacion_mm is None and r.filas[1].dia.temp_max_c == 22.1
    como_cero = leer_csv(texto.encode(), None, DESDE, HOY, menos888_como_cero=True)
    assert como_cero.filas[1].dia.precipitacion_mm == 0.0 and como_cero.valores_nulos == 0


def test_menos888_es_cero_solo_en_la_lluvia():
    """En temperatura, -888 sigue siendo nulo (no 0 °C) y la fila no se rechaza."""
    texto = (
        "estacion_codigo,fecha,precipitacion_mm,temp_max_c,temp_min_c\nA,2024-01-02,-888,-888,6.9\n"
    )
    r = leer_csv(texto.encode(), None, DESDE, HOY, menos888_como_cero=True)
    assert not r.rechazos
    assert r.filas[0].dia.precipitacion_mm == 0.0 and r.filas[0].dia.temp_max_c is None
