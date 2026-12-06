from datetime import date

import pytest
from qhawai_features.mes import Mes, rango_meses


def test_parse_y_str():
    assert str(Mes.parse("2024-03")) == "2024-03"


@pytest.mark.parametrize("texto", ["2024-13", "2024-3", "24-03", "abc", "2024-00"])
def test_parse_invalido(texto):
    with pytest.raises(ValueError):
        Mes.parse(texto)


def test_aritmetica_cruza_anios():
    assert Mes(2024, 12).siguiente() == Mes(2025, 1)
    assert Mes(2024, 1).anterior(2) == Mes(2023, 11)
    assert Mes(2023, 11).meses_hasta(Mes(2024, 2)) == 3


def test_dias_bisiesto():
    assert Mes(2024, 2).dias() == 29
    assert Mes(2023, 2).dias() == 28
    assert Mes(2023, 4).dias() == 30


def test_conversiones():
    assert Mes.de_fecha(date(2024, 5, 17)).primer_dia() == date(2024, 5, 1)


def test_rango():
    assert rango_meses(Mes(2024, 11), Mes(2025, 2)) == [
        Mes(2024, 11),
        Mes(2024, 12),
        Mes(2025, 1),
        Mes(2025, 2),
    ]
    assert rango_meses(Mes(2025, 2), Mes(2024, 11)) == []


def test_mes_invalido():
    with pytest.raises(ValueError):
        Mes(2024, 0)
