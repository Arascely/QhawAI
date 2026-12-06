"""Pipeline completo contra PostgreSQL/PostGIS real con repositorios SQL y predictores falsos."""

import json
from datetime import date

import pytest
from qhawai.adaptadores.entrada.datos_sinteticos import generar_csv
from qhawai.adaptadores.entrada.lector_csv import leer_csv
from qhawai.adaptadores.salida.memoria_datos import PredictorFalso
from qhawai.adaptadores.salida.sql.repo_datos import (
    EnsoSQL,
    EstacionesSQL,
    GeografiaSQL,
    MapaSQL,
    MedicionesSQL,
    ModelosSQL,
    PrediccionesSQL,
)
from qhawai.adaptadores.salida.transversales import CdnNulo
from qhawai.dominio.errores import Conflicto
from qhawai.modulos import Repos, _registrar_nucleo
from qhawai_features.mes import Mes

from tests.fabricas import contenedor_prueba

pytestmark = pytest.mark.integracion


@pytest.fixture(scope="module")
def c(bd_migrada):
    c = contenedor_prueba()
    m = bd_migrada
    repos = Repos(
        EstacionesSQL(m),
        MedicionesSQL(m),
        ModelosSQL(m),
        PrediccionesSQL(m),
        EnsoSQL(m),
        GeografiaSQL(m),
        MapaSQL(m),
        {
            "estandar": PredictorFalso("int-arbol"),
            "mejor": PredictorFalso("int-logistica", sesgo=0.3),
        },
        CdnNulo(),
    )
    _registrar_nucleo(c, repos)
    for ranura, predictor in repos.predictores.items():
        version = repos.modelos.registrar(predictor.version, "a" * 64, "b" * 64, None)
        repos.modelos.asignar(ranura, version, predictor.info(), None, c.reloj.ahora())
    codigos = [e.codigo for e in repos.estaciones.listar_activas()]
    contenido = generar_csv(codigos, hasta=date(2026, 3, 31))
    c.resumen = c.cargar_datos(
        contenido,
        "sintetico.csv",
        leer_csv(contenido, None, date(1993, 1, 1), date(2026, 12, 31)),
        None,
    )
    return c


def test_carga_persistida(c):
    assert c.resumen["predicciones"] == "generadas"
    assert len(c.repos.mediciones.diarios(1)) > 11_000
    assert set(c.repos.mediciones.parametros(1)) == {3, 6}
    assert Mes(2026, 3) in c.repos.mediciones.spi_serie(1, 3)


def test_duplicado_por_sha256(c):
    codigos = [e.codigo for e in c.repos.estaciones.listar_activas()]
    contenido = generar_csv(codigos, hasta=date(2026, 3, 31))
    with pytest.raises(Conflicto):
        c.cargar_datos(
            contenido,
            "x.csv",
            leer_csv(contenido, None, date(1993, 1, 1), date(2026, 12, 31)),
            None,
        )


def test_predicciones_y_alertas(c, bd_migrada):
    from qhawai.adaptadores.salida.sql import tablas as t
    from sqlalchemy import func, select

    asignadas = c.repos.modelos.asignaciones()
    assert {"estandar", "mejor"} <= set(asignadas)
    preds = c.repos.predicciones.por_fecha(Mes(2026, 4), asignadas["mejor"].id)
    assert len(preds) == 12 and preds[0].modelo_version == "int-logistica"
    con_alerta = sum(1 for p in preds if p.nivel_riesgo != "bajo")
    with bd_migrada.connect() as conn:
        alertas = conn.execute(
            select(func.count())
            .select_from(t.alerta)
            .join(t.prediccion)
            .where(t.prediccion.c.modelo_version_id == asignadas["mejor"].id)
        ).scalar_one()
    assert alertas == con_alerta


def test_mapa_en_postgis(c):
    capa = json.loads(c.consultas.capa("provincias", None))
    assert capa["metadatos"]["estado"] == "ok" and len(capa["features"]) == 11
    assert capa["features"][0]["geometry"]["type"] == "MultiPolygon"
    asignada = c.repos.modelos.asignaciones()["estandar"]
    assert c.repos.mapa.riesgo_zona("050101", Mes(2026, 4), asignada.id) is not None


def test_enso_en_postgres(c):
    r = c.registrar_enso.guardar(Mes(2026, 4), {"condicion": "nino_debil", "valor_icen": 0.8}, None)
    assert r["predicciones_actualizadas"] >= 12
    assert c.repos.enso.todos()[Mes(2026, 4)].value == "nino_debil"
