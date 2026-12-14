"""Migración + seed contra PostGIS real (testcontainers)."""

import pytest
from qhawai.adaptadores.entrada.seed import ejecutar_seed
from qhawai.adaptadores.salida.sql import tablas as t
from sqlalchemy import func, select, text

pytestmark = pytest.mark.integracion


def test_seed_carga_datos_base(bd_migrada):
    with bd_migrada.connect() as conn:
        assert conn.execute(select(func.count()).select_from(t.plan)).scalar_one() == 4
        assert conn.execute(select(func.count()).select_from(t.estacion)).scalar_one() == 12
        assert conn.execute(select(func.count()).select_from(t.provincia)).scalar_one() == 11
        assert conn.execute(select(func.count()).select_from(t.celda_grilla)).scalar_one() > 100
        sin_distrito = conn.execute(
            select(func.count())
            .select_from(t.estacion)
            .where(t.estacion.c.distrito_ubigeo.is_(None))
        ).scalar_one()
        assert sin_distrito == 0


def test_seed_es_idempotente(bd_migrada):
    with bd_migrada.begin() as conn:
        ejecutar_seed(conn, resolucion=0.1)
        assert conn.execute(select(func.count()).select_from(t.estacion)).scalar_one() == 12


def test_ubicacion_generada_por_postgis(bd_migrada):
    with bd_migrada.connect() as conn:
        lat = conn.execute(
            text("SELECT ST_Y(ubicacion::geometry) FROM estacion WHERE codigo = '000660'")
        ).scalar_one()
        assert lat == pytest.approx(-12.91133)  # metadatos SENAMHI (S-10)


def test_check_riesgo_ajustado(bd_migrada):
    """La BD rechaza riesgo_ajustado < probabilidad_modelo (M4)."""
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), bd_migrada.begin() as conn:
        mv = conn.execute(
            t.modelo_version.insert()
            .values(version="x", sha256_artefacto="a" * 64, sha256_metadatos="b" * 64)
            .returning(t.modelo_version.c.id)
        ).scalar_one()
        conn.execute(
            t.prediccion.insert().values(
                estacion_id=1,
                modelo_version_id=mv,
                fecha_base="2024-01-01",
                fecha_objetivo="2024-02-01",
                probabilidad_modelo=0.5,
                riesgo_ajustado=0.4,
                ajuste_enso_aplicado=False,
                condicion_enso="neutral",
                factor_enso=1,
                es_sequia=True,
                nivel_riesgo="vigilancia",
                umbral=0.4,
            )
        )


def _prediccion(mv: int, **cambios) -> dict:
    fila = {
        "estacion_id": 1,
        "modelo_version_id": mv,
        "fecha_base": "2024-01-01",
        "fecha_objetivo": "2024-02-01",
        "probabilidad_modelo": 0.5,
        "riesgo_ajustado": 0.5,
        "ajuste_enso_aplicado": False,
        "condicion_enso": "neutral",
        "factor_enso": 1,
        "es_sequia": False,
        "nivel_riesgo": "bajo",
        "umbral": 0.55,
    }
    return fila | cambios


@pytest.mark.parametrize(
    "cambios",
    [
        {"horizonte": 2, "es_escenario": False, "fecha_objetivo": "2024-03-01"},  # t+2 sin marcar
        {"horizonte": 1, "es_escenario": True},  # t+1 marcado como escenario
        {"horizonte": 2, "es_escenario": True},  # fecha_objetivo distinta de fecha_base + 2 meses
        {"horizonte": 4, "es_escenario": True, "fecha_objetivo": "2024-05-01"},
    ],
)
def test_0002_checks_de_horizonte(bd_migrada, cambios):
    """Migración 0002: fecha_objetivo = fecha_base + h; solo h > 1 es escenario; h en 1..3."""
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), bd_migrada.begin() as conn:
        mv = conn.execute(
            t.modelo_version.insert()
            .values(version="h", sha256_artefacto="a" * 64, sha256_metadatos="b" * 64)
            .returning(t.modelo_version.c.id)
        ).scalar_one()
        conn.execute(t.prediccion.insert().values(**_prediccion(mv, **cambios)))


def test_0002_mismo_objetivo_en_varios_horizontes(bd_migrada):
    """La unicidad incluye el horizonte: un t+1 y un t+2 pueden apuntar al mismo mes."""
    with bd_migrada.connect() as conn:
        tx = conn.begin()
        try:
            mv = conn.execute(
                t.modelo_version.insert()
                .values(version="h2", sha256_artefacto="a" * 64, sha256_metadatos="b" * 64)
                .returning(t.modelo_version.c.id)
            ).scalar_one()
            t1 = _prediccion(mv, fecha_base="2024-02-01", fecha_objetivo="2024-03-01")
            t2 = _prediccion(mv, horizonte=2, es_escenario=True, fecha_objetivo="2024-03-01")
            conn.execute(t.prediccion.insert().values(**t1))
            conn.execute(t.prediccion.insert().values(**t2))
            n = conn.execute(
                select(func.count())
                .select_from(t.prediccion)
                .where(t.prediccion.c.modelo_version_id == mv)
            ).scalar_one()
            assert n == 2
        finally:
            tx.rollback()  # no deja filas para las demás pruebas


@pytest.mark.parametrize(
    ("tabla", "valores"),
    [
        (
            "medicion_mensual",
            {"fecha": "2030-01-01", "dias_validos": 31, "dias_en_mes": 31, "origen": "otro"},
        ),
        ("medicion_diaria", {"fecha": "2030-06-15", "humedad_rel": 120}),
    ],
)
def test_0002_origen_y_humedad(bd_migrada, tabla, valores):
    """Columnas nuevas de la migración 0002: origen en {historico, carga}; humedad en 0..100."""
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), bd_migrada.begin() as conn:
        conn.execute(getattr(t, tabla).insert().values(estacion_id=1, **valores))
