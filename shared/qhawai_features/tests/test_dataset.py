from qhawai_features.dataset import construir_dataset_estacion, procesar_estacion
from qhawai_features.features import FEATURES_CANONICAS, AtributosEstacion
from qhawai_features.mes import Mes


def test_pipeline_completo(serie_diaria_sintetica):
    filas = construir_dataset_estacion(
        serie_diaria_sintetica, AtributosEstacion(2761, -13.16, -74.22)
    )
    assert len(filas) > 300
    primera = filas[0]
    assert set(FEATURES_CANONICAS) <= set(primera)
    assert primera["sequia_t1"] in (0, 1)
    # Prevalencia de sequía razonable para SPI ≤ −1 (~16 % en una normal estándar)
    prevalencia = sum(f["sequia_t1"] for f in filas) / len(filas)
    assert 0.05 < prevalencia < 0.3


def test_procesar_estacion_expone_parametros(serie_diaria_sintetica):
    s = procesar_estacion(serie_diaria_sintetica)
    assert set(s.parametros) == {3, 6}
    assert Mes(2000, 6) in s.spi[6]
