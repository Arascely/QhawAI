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
            text("SELECT ST_Y(ubicacion::geometry) FROM estacion WHERE codigo = 'PROV-001'")
        ).scalar_one()
        assert lat == pytest.approx(-13.1588)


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
