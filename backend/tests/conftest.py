"""Fixtures comunes. Las pruebas de integración usan testcontainers y se omiten sin Docker."""

from __future__ import annotations

import os
import shutil

import pytest

IMAGEN_POSTGIS = (
    "postgis/postgis:16-3.5@sha256:94146ac37bc61e2322f88016056c5920729cb8c64c8542ed590af8fc2abdac07"
)
IMAGEN_REDIS = (
    "redis:7.4-alpine@sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe"
)


def _docker_disponible() -> bool:
    if os.environ.get("QHAWAI_SIN_DOCKER"):
        return False
    return shutil.which("docker") is not None


requiere_docker = pytest.mark.skipif(not _docker_disponible(), reason="requiere Docker")


@pytest.fixture(scope="session")
def postgis_url():
    if not _docker_disponible():
        pytest.skip("requiere Docker")
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer(IMAGEN_POSTGIS, driver="psycopg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def bd_migrada(postgis_url):
    """Base de datos con `alembic upgrade head` + seed aplicados una vez por sesión."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from qhawai.adaptadores.entrada.seed import ejecutar_seed
    from qhawai.adaptadores.salida.sql.conexion import crear_motor

    os.environ["DATABASE_URL"] = postgis_url
    raiz = Path(__file__).resolve().parents[2]
    command.upgrade(Config(str(raiz / "db" / "alembic.ini")), "head")
    motor = crear_motor(postgis_url)
    with motor.begin() as conn:
        ejecutar_seed(conn, resolucion=0.1)
    yield motor
    motor.dispose()


@pytest.fixture(scope="session")
def redis_url():
    if not _docker_disponible():
        pytest.skip("requiere Docker")
    from testcontainers.redis import RedisContainer

    with RedisContainer(IMAGEN_REDIS) as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/0"
