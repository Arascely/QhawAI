"""Ciclo mensual completo contra PostgreSQL/PostGIS real (repositorios SQL, predictores falsos).

Mismo recorrido que `tests/unit/test_ciclo_mensual.py`, pero comprobando lo que guarda la BD:
histórico hasta enero 2026 → t+1 (febrero) + escenarios → carga SENAMHI de WAYLLAPAMPA 2026-02 →
verificación → t+1 de marzo → desempeño → reentrenamiento con versionado.
Las pruebas usan el mismo fixture de módulo y se ejecutan en orden.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from qhawai.adaptadores.entrada.lector_senamhi import leer_csv_senamhi
from qhawai.adaptadores.salida.memoria_datos import PredictorFalso
from qhawai.adaptadores.salida.sql import tablas as t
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
from sqlalchemy import func, select

from tests.fabricas import cargar, contenedor_prueba, csv_sintetico, preparar_modelos

pytestmark = pytest.mark.integracion

CSV_WAYLLAPAMPA = (
    Path(__file__).parents[1] / "fixtures" / "senamhi_wayllapampa_2026-02.csv"
).read_bytes()
FEBRERO, MARZO = Mes(2026, 2), Mes(2026, 3)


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
    preparar_modelos(c)
    # cargar() importa antes los parámetros SPI fijos (como spi_params.json) y luego el CSV.
    c.contenido = csv_sintetico(c, hasta=date(2026, 1, 31))
    c.resumen = cargar(c, c.contenido, "sintetico.csv")
    return c


def _estandar(c):
    return c.repos.modelos.asignaciones()["estandar"]


def _wayllapampa(c) -> int:
    return next(e.id for e in c.repos.estaciones.listar_activas() if e.codigo == "000664")


def test_carga_persistida_con_parametros_fijos(c):
    assert c.resumen["predicciones"] == "generadas"
    assert "estaciones_recalibradas" not in c.resumen
    assert len(c.repos.mediciones.diarios(1)) > 11_000
    assert set(c.repos.mediciones.parametros(1)) == {3, 6}
    assert Mes(2026, 1) in c.repos.mediciones.spi_serie(1, 3)
    assert c.repos.mediciones.meses_cargados(1)[Mes(2026, 1)] == "carga"


def test_duplicado_por_sha256(c):
    with pytest.raises(Conflicto):
        cargar(c, c.contenido, "x.csv")


def test_predicciones_t1_y_alertas(c, bd_migrada):
    asignadas = c.repos.modelos.asignaciones()
    assert {"estandar", "mejor"} <= set(asignadas)
    preds = c.repos.predicciones.por_fecha(FEBRERO, asignadas["mejor"].id)
    assert len(preds) == 12 and preds[0].modelo_version == "int-logistica"
    assert all(p.horizonte == 1 and not p.es_escenario for p in preds)
    con_alerta = sum(1 for p in preds if p.nivel_riesgo != "bajo")
    with bd_migrada.connect() as conn:
        alertas = conn.execute(
            select(func.count())
            .select_from(t.alerta)
            .join(t.prediccion)
            .where(t.prediccion.c.modelo_version_id == asignadas["mejor"].id)
        ).scalar_one()
    assert alertas == con_alerta  # los escenarios (t+2, t+3) nunca generan alertas


def test_escenarios_guardados_con_horizonte(c, bd_migrada):
    modelo = _estandar(c)
    escenarios = c.repos.predicciones.escenarios(modelo.id)
    assert {(p.horizonte, p.fecha_objetivo) for p in escenarios} == {(2, MARZO), (3, Mes(2026, 4))}
    assert all(p.es_escenario and p.fecha_base == Mes(2026, 1) for p in escenarios)
    # La restricción única incluye el horizonte: t+1 y escenarios conviven sin pisarse.
    with bd_migrada.connect() as conn:
        por_horizonte = dict(
            conn.execute(
                select(t.prediccion.c.horizonte, func.count())
                .where(t.prediccion.c.modelo_version_id == modelo.id)
                .group_by(t.prediccion.c.horizonte)
            ).all()
        )
    assert por_horizonte == {1: 12, 2: 12, 3: 12}


def test_mapa_en_postgis(c):
    capa = json.loads(c.consultas.capa("provincias", None))
    assert capa["metadatos"]["estado"] == "ok" and len(capa["features"]) == 11
    assert capa["features"][0]["geometry"]["type"] == "MultiPolygon"
    assert c.repos.mapa.riesgo_zona("050101", FEBRERO, _estandar(c).id) is not None


def test_enso_en_postgres(c):
    r = c.registrar_enso.guardar(FEBRERO, {"condicion": "nino_debil", "valor_icen": 0.8}, None)
    assert r["predicciones_actualizadas"] >= 12
    assert c.repos.enso.todos()[FEBRERO].value == "nino_debil"


def test_carga_senamhi_verifica_y_predice_marzo(c):
    estacion = _wayllapampa(c)
    params_antes = c.repos.mediciones.parametros(estacion)
    lectura = leer_csv_senamhi(CSV_WAYLLAPAMPA)
    r = c.cargar_datos(
        CSV_WAYLLAPAMPA, "wayllapampa.csv", lectura.lectura, None, periodo=lectura.periodo
    )
    assert r["meses_nulos"] == 0 and r["predicciones"] == "generadas"
    assert c.repos.mediciones.meses_cargados(estacion)[FEBRERO] == "carga"
    assert c.repos.mediciones.parametros(estacion) == params_antes  # SPI sin reajustar

    spi3 = r["spi3"]["2026-02"]
    verificadas = [
        p for p in c.repos.predicciones.verificadas(FEBRERO, FEBRERO) if p.estacion_id == estacion
    ]
    assert verificadas and r["predicciones_verificadas"] >= 1
    for p in verificadas:
        assert p.sequia_real == (spi3 <= -1) and p.acierto == (p.es_sequia == p.sequia_real)

    marzo = c.repos.predicciones.por_fecha(MARZO, _estandar(c).id)
    assert [p.estacion_id for p in marzo] == [estacion] and marzo[0].fecha_base == FEBRERO

    with pytest.raises(Conflicto):
        c.cargar_datos(CSV_WAYLLAPAMPA, "otra.csv", lectura.lectura, None, periodo=lectura.periodo)


def test_desempeno_desde_la_bd(c):
    d = c.modelos_servicio.desempeno()
    assert d["metricas"]["n"] >= 1
    assert {"f1", "recall", "exactitud_balanceada"} <= set(d["metricas"])
    assert any(f["estacion"] == "Wayllapampa" and f["mes"] == "2026-02" for f in d["filas"])


def test_reentrenar_versiona_y_respeta_la_regla_de_f1(c):
    predictor = c.repos.predictores["estandar"]
    anterior = _estandar(c).version

    predictor.f1_candidato, predictor.f1_activo = 0.60, 0.636
    r = c.modelos_servicio.reentrenar(None)
    assert not r["activado"] and _estandar(c).version == anterior
    guardada = c.repos.modelos.por_version(r["version"])
    assert guardada is not None and guardada.metricas["prueba"]["f1"] == 0.60

    predictor.f1_candidato = 0.636  # empate: «no menor» → se activa
    r2 = c.modelos_servicio.reentrenar(None)
    assert r2["activado"] and r2["version"] != r["version"]
    assert _estandar(c).version == r2["version"]
