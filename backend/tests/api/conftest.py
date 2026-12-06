import pytest
from fastapi.testclient import TestClient
from qhawai.adaptadores.entrada.api.app import crear_app

from tests.fabricas import contenedor_prueba


@pytest.fixture
def c():
    return contenedor_prueba()


@pytest.fixture
def cliente(c):
    return TestClient(crear_app(c), raise_server_exceptions=False)
