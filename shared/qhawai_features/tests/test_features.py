import pytest
from qhawai_features.features import (
    FEATURES_CANONICAS,
    AtributosEstacion,
    ConfigFeatures,
    FeatureDesconocida,
    FeatureFaltante,
    MesCiclico,
    codificacion_ciclica,
    construir_features,
)
from qhawai_features.mes import Mes

EST = AtributosEstacion(altitud_m=2761, latitud=-13.16, longitud=-74.22)
T = Mes(2024, 3)
PRECIP = {T: 40.0, T.anterior(1): 80.0, T.anterior(2): 120.0, T.anterior(3): 100.0}
SPI3 = {T: -0.8}
SPI6 = {T: -0.3}


def test_vector_completo():
    f = construir_features(T, PRECIP, SPI3, SPI6, EST)
    assert tuple(f) == FEATURES_CANONICAS
    assert f["precip_t"] == 40.0 and f["precip_t3"] == 100.0
    assert f["spi3_t"] == -0.8 and f["spi6_t"] == -0.3
    assert f["altitud_m"] == 2761


def test_mes_ciclico_t_y_t_mas_1():
    base = construir_features(T, PRECIP, SPI3, SPI6, EST)
    objetivo = construir_features(
        T, PRECIP, SPI3, SPI6, EST, config=ConfigFeatures(MesCiclico.OBJETIVO)
    )
    assert (base["mes_sin"], base["mes_cos"]) == codificacion_ciclica(3)
    assert (objetivo["mes_sin"], objetivo["mes_cos"]) == codificacion_ciclica(4)


def test_codificacion_ciclica():
    assert codificacion_ciclica(12) == (pytest.approx(0, abs=1e-6), 1.0)
    assert codificacion_ciclica(3) == (1.0, pytest.approx(0, abs=1e-6))


def test_solo_las_requeridas_en_su_orden():
    f = construir_features(T, PRECIP, SPI3, SPI6, EST, requeridas=["spi3_t", "precip_t"])
    assert list(f) == ["spi3_t", "precip_t"]


def test_falta_precipitacion():
    with pytest.raises(FeatureFaltante) as e:
        construir_features(T, {**PRECIP, T.anterior(2): None}, SPI3, SPI6, EST)
    assert e.value.feature == "precip_t2"


def test_falta_spi():
    with pytest.raises(FeatureFaltante):
        construir_features(T, PRECIP, {}, SPI6, EST)


def test_feature_desconocida():
    with pytest.raises(FeatureDesconocida):
        construir_features(T, PRECIP, SPI3, SPI6, EST, requeridas=["temperatura"])
