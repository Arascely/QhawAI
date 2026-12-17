"""RNF-12: contrato real backend ↔ ml-service (sin red: el cliente HTTP usa el TestClient)."""

from pathlib import Path

import pytest
from qhawai_features.mes import Mes

pytest.importorskip("qhawai_ml")

from fastapi.testclient import TestClient
from qhawai.adaptadores.salida.cliente_ml import ClienteMLHttp
from qhawai.aplicacion.puertos_datos import Instancia
from qhawai.dominio.errores import ErrorServicioExterno
from qhawai_ml.api import crear_app
from qhawai_ml.config import ConfiguracionML

RAIZ = Path(__file__).resolve().parents[3]


def _env() -> dict[str, str]:
    datos = {}
    for linea in (RAIZ / ".env.example").read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.startswith("#"):
            clave, valor = linea.split("=", 1)
            datos[clave] = valor.split("#")[0].strip()
    return datos


@pytest.fixture(scope="module")
def cliente():
    config = ConfiguracionML(modelos_dir=RAIZ / "ml-service" / "models", ml_token_interno="t")
    app = crear_app(config=config)
    return ClienteMLHttp("http://ml", "t", cliente=TestClient(app, base_url="http://ml"))


@pytest.mark.parametrize("prefijo", ["MODELO_ESTANDAR", "MODELO_MEJOR"])
def test_recargar_info_y_predecir_con_modelos_de_ejemplo(cliente, prefijo):
    env = _env()
    info = cliente.recargar(
        env[f"{prefijo}_VERSION"], env[f"{prefijo}_SHA256"], env[f"{prefijo}_METADATOS_SHA256"]
    )
    assert info.version == env[f"{prefijo}_VERSION"] and len(info.features) == 11
    assert cliente.info().sha256_artefacto == env[f"{prefijo}_SHA256"]
    features = {f.canonico: 1.0 for f in info.features} | {"spi3_t": -1.5, "spi6_t": -1.0}
    respuesta = cliente.predecir(
        [Instancia(1, Mes(2026, 3), features), Instancia(2, Mes(2026, 3), features)]
    )
    assert respuesta.modelo_version == info.version and len(respuesta.resultados) == 2
    assert 0 <= respuesta.resultados[0].probabilidad <= 1


def test_hash_incorrecto_es_error_externo(cliente):
    with pytest.raises(ErrorServicioExterno) as error:
        cliente.recargar("ejemplo-arbol", "0" * 64, "0" * 64)
    assert error.value.extra["tipo"] == "hash-no-coincide"


def test_features_incompatibles(cliente):
    with pytest.raises(ErrorServicioExterno):
        cliente.predecir([Instancia(1, Mes(2026, 3), {"spi3_t": 0.0})])


def _filas_sinteticas():
    """12 meses × 1993-2025 con las 17 variables; sequía cuando el SPI-3 sintético es bajo."""
    import random

    from qhawai.aplicacion.puertos_datos import FilaEntrenamiento
    from qhawai_features.variables_modelo import VARIABLES_MODELO

    azar = random.Random(7)
    filas = []
    for anio in range(1993, 2026):
        for _mes in range(12):
            valores = {v: azar.gauss(0, 1) for v in VARIABLES_MODELO}
            sequia = int(valores["spi3"] + azar.gauss(0, 0.5) < -1)
            filas.append(FilaEntrenamiento(anio, valores, sequia))
    return filas


def test_entrenar_escribe_version_nueva_y_se_puede_cargar(tmp_path):
    """POST /model/train: escribe {version}.pkl/.json, devuelve sus SHA-256 y nunca sobrescribe."""
    from qhawai_features.variables_modelo import VARIABLES_MODELO

    config = ConfiguracionML(modelos_dir=tmp_path, ml_token_interno="t")
    cliente = ClienteMLHttp(
        "http://ml", "t", cliente=TestClient(crear_app(config=config), base_url="http://ml")
    )
    filas = _filas_sinteticas()
    r = cliente.entrenar("v-prueba", VARIABLES_MODELO, filas)
    assert (tmp_path / "v-prueba.pkl").exists() and (tmp_path / "v-prueba.json").exists()
    assert set(r["metricas"]) >= {"entrenamiento", "validacion", "prueba"}
    assert 0 < r["umbral"] < 1

    info = cliente.recargar("v-prueba", r["sha256_artefacto"], r["sha256_metadatos"])
    assert info.version == "v-prueba" and [f.canonico for f in info.features] == list(
        VARIABLES_MODELO
    )

    with pytest.raises(ErrorServicioExterno):
        cliente.entrenar("v-prueba", VARIABLES_MODELO, filas)


def test_entrenar_con_familia_fija_para_la_ranura_de_pago(tmp_path):
    """familia="random_forest" (ranura «mejor»): solo se prueba esa familia (ADR-37)."""
    import json

    from qhawai_features.variables_modelo import VARIABLES_MODELO

    config = ConfiguracionML(modelos_dir=tmp_path, ml_token_interno="t")
    cliente = ClienteMLHttp(
        "http://ml", "t", cliente=TestClient(crear_app(config=config), base_url="http://ml")
    )
    r = cliente.entrenar("v-rf", VARIABLES_MODELO, _filas_sinteticas(), familia="random_forest")
    assert r["algoritmo"] == "Random Forest"
    metadatos = json.loads((tmp_path / "v-rf.json").read_text(encoding="utf-8"))
    assert list(metadatos["seleccion"]) == ["Random Forest"]
