"""Entorno de Alembic: usa el metadata de backend/src/qhawai/adaptadores/salida/sql/tablas.py."""

import os

from alembic import context
from qhawai.adaptadores.salida.sql.tablas import metadata
from sqlalchemy import create_engine, pool

objetivo = metadata


def _url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Falta la variable DATABASE_URL")
    return url


def _incluir(obj, nombre, tipo, reflejado, comparado):
    # Tablas internas de PostGIS que no son nuestras.
    return not (tipo == "table" and nombre in {"spatial_ref_sys"})


def ejecutar_offline() -> None:
    context.configure(
        url=_url(), target_metadata=objetivo, literal_binds=True, include_object=_incluir
    )
    with context.begin_transaction():
        context.run_migrations()


def ejecutar_online() -> None:
    motor = create_engine(_url(), poolclass=pool.NullPool)
    with motor.connect() as conexion:
        context.configure(connection=conexion, target_metadata=objetivo, include_object=_incluir)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    ejecutar_offline()
else:
    ejecutar_online()
