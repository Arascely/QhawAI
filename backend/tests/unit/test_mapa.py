import pytest
from qhawai.dominio.mapa import (
    Confianza,
    DatosInsuficientes,
    InterpoladorIDW,
    PuntoRiesgo,
    clasificar_confianza,
    haversine_km,
    promedio_ponderado,
)

A = PuntoRiesgo(1, "A", -13.0, -74.0, 0.9, 0.8)
B = PuntoRiesgo(2, "B", -13.0, -73.0, 0.1, 0.1)
C = PuntoRiesgo(3, "C", -14.0, -74.5, 0.5, 0.5)
IDW = InterpoladorIDW()


def test_haversine_un_grado_de_latitud():
    assert haversine_km(-13, -74, -14, -74) == pytest.approx(111.2, abs=0.2)


def test_en_la_estacion_devuelve_su_valor():
    v = IDW.interpolar([A, B, C], -13.0, -74.0)
    assert v.riesgo_ajustado == 0.9 and v.estacion_cercana == A and v.distancia_km < 0.1


def test_equidistante_promedia():
    a = PuntoRiesgo(1, "A", 0.0, -1.0, 1.0, 1.0)
    b = PuntoRiesgo(2, "B", 0.0, 1.0, 0.0, 0.0)
    c = PuntoRiesgo(3, "C", 0.0, 50.0, 0.5, 0.5)  # muy lejos: peso casi nulo
    assert IDW.interpolar([a, b, c], 0.0, 0.0).riesgo_ajustado == pytest.approx(0.5, abs=0.01)


def test_mas_rojo_cerca_de_la_estacion_en_riesgo():
    cerca = IDW.interpolar([A, B, C], -13.0, -73.9).riesgo_ajustado
    lejos = IDW.interpolar([A, B, C], -13.0, -73.3).riesgo_ajustado
    assert cerca > lejos


def test_menos_de_tres_estaciones():
    with pytest.raises(DatosInsuficientes):
        IDW.interpolar([A, B], -13, -74)


@pytest.mark.parametrize(
    ("d", "esperada"),
    [
        (0, Confianza.ALTA),
        (15, Confianza.ALTA),
        (15.01, Confianza.MEDIA),
        (35, Confianza.MEDIA),
        (35.1, Confianza.BAJA),
    ],
)
def test_confianza_bordes(d, esperada):
    assert clasificar_confianza(d, 15, 35) is esperada


def test_promedio_ponderado_por_area():
    assert promedio_ponderado([(1.0, 3.0), (0.0, 1.0)]) == 0.75
