"""Pipeline completo con adaptadores en memoria: carga → SPI → predicciones → mapa → ENSO."""

import json

import pytest
from qhawai.dominio.errores import Conflicto, ErrorValidacion
from qhawai_features.mes import Mes

from tests.fabricas import cargar, contenedor_prueba, csv_sintetico, preparar_modelos


@pytest.fixture(scope="module")
def cargado():
    c = contenedor_prueba()
    preparar_modelos(c)
    resumen = cargar(c, csv_sintetico(c))
    return c, resumen


def test_resumen_de_carga(cargado):
    _, r = cargado
    assert r["filas_insertadas"] > 140_000 and r["filas_actualizadas"] == 0
    assert r["valores_nulos"] > 0 and r["estaciones_afectadas"] == list(range(1, 13))
    assert r["estaciones_recalibradas"] == list(range(1, 13))
    assert r["predicciones"] == "generadas" and len(r["sha256"]) == 64


def test_spi_calculado_y_parametros_guardados(cargado):
    c, _ = cargado
    spi3 = c.repos.mediciones.spi_serie(1, 3)
    assert Mes(2000, 6) in spi3 and Mes(2026, 3) in spi3
    assert set(c.repos.mediciones.parametros(1)) == {3, 6}


def test_predicciones_de_ambas_ranuras(cargado):
    c, _ = cargado
    asignadas = c.repos.modelos.asignaciones()
    for ranura in ("estandar", "mejor"):
        preds = c.repos.predicciones.por_fecha(Mes(2026, 4), asignadas[ranura].id)
        assert len(preds) == 12
        assert all(p.fecha_base == Mes(2026, 3) for p in preds)
        assert all(p.riesgo_ajustado == p.probabilidad_modelo for p in preds)  # sin ENSO


def test_sequia_final_eleva_el_riesgo(cargado):
    c, _ = cargado
    preds = c.repos.predicciones.por_fecha(
        Mes(2026, 4), c.repos.modelos.asignaciones()["estandar"].id
    )
    secas = [p.riesgo_ajustado for p in preds if p.estacion_id > 6]
    humedas = [p.riesgo_ajustado for p in preds if p.estacion_id <= 6]
    assert sum(secas) / 6 > sum(humedas) / 6


def test_mapa_precalculado(cargado):
    c, _ = cargado
    capa = json.loads(c.consultas.capa("grilla_geojson", None))
    assert capa["metadatos"]["estado"] == "ok" and capa["metadatos"]["fecha_objetivo"] == "2026-04"
    props = capa["features"][0]["properties"]
    assert {"riesgo_ajustado", "nivel_riesgo", "confianza", "distancia_km"} <= set(props)
    provincias = json.loads(c.consultas.capa("provincias", None))
    assert len(provincias["features"]) == 11
    matriz = json.loads(c.consultas.capa("grilla_matriz", None))
    assert len(matriz["riesgo"]) == matriz["filas"] * matriz["columnas"]


def test_carga_duplicada_409(cargado):
    c, _ = cargado
    with pytest.raises(Conflicto) as error:
        cargar(c, csv_sintetico(c))
    assert error.value.extra["carga_id_previa"] == 1


def test_carga_parcial_posterior_no_recalibra(cargado):
    c, _ = cargado
    params = c.repos.mediciones.parametros(1)
    contenido = b"estacion_codigo,fecha,precipitacion_mm\n000660,2026-03-31,12.5\nDESCONOCIDA,2026-03-01,1\n"
    r = cargar(c, contenido, "parcial.csv")
    assert (
        r["filas_actualizadas"] == 1
        and r["estaciones_recalibradas"] == []
        and r["filas_rechazadas"] == 1
    )
    assert c.repos.mediciones.parametros(1) == params


def test_enso_recalcula_riesgo_sin_llamar_al_modelo(cargado):
    c, _ = cargado
    predictor = c.repos.predictores["estandar"]
    llamadas = predictor.llamadas
    r = c.registrar_enso.guardar(Mes(2026, 4), {"condicion": "nino_moderado"}, None)
    assert r["predicciones_actualizadas"] >= 12 and "2026-04" in r["fechas_recalculadas"]
    assert predictor.llamadas == llamadas
    preds = c.repos.predicciones.por_fecha(
        Mes(2026, 4), c.repos.modelos.asignaciones()["estandar"].id
    )
    assert all(p.ajuste_enso_aplicado and p.factor_enso == 1.15 for p in preds)
    assert all(p.riesgo_ajustado == min(1, round(p.probabilidad_modelo * 1.15, 4)) for p in preds)
    capa = json.loads(c.consultas.capa("provincias", None))
    assert capa["features"][0]["properties"]["ajuste_enso_aplicado"] is True
    c.registrar_enso.eliminar(Mes(2026, 4))
    preds = c.repos.predicciones.por_fecha(
        Mes(2026, 4), c.repos.modelos.asignaciones()["estandar"].id
    )
    assert not any(p.ajuste_enso_aplicado for p in preds)


def test_ml_caido_deja_predicciones_pendientes():
    c = contenedor_prueba()
    preparar_modelos(c)
    for p in c.repos.predictores.values():
        p.disponible = False
    r = cargar(c, csv_sintetico(c, semilla=99), "otro.csv")
    assert r["predicciones"] == "pendientes" and r["filas_insertadas"] > 0


def test_sin_modelo_asignado():
    c = contenedor_prueba()
    with pytest.raises(Conflicto):
        c.generar_predicciones()


def test_csv_sin_filas_validas():
    c = contenedor_prueba()
    with pytest.raises(ErrorValidacion):
        cargar(c, b"estacion_codigo,fecha,precipitacion_mm\nNO-EXISTE,2024-01-01,1\n")
