import pytest
from qhawai_ml.api import crear_app
from qhawai_ml.config import ConfiguracionML

from tests.conftest import TOKEN, crear_modelo, instancia


def test_health_e_info(cliente):
    assert cliente.get("/health").json() == {"estado": "ok", "modelo_cargado": "v1"}
    info = cliente.get("/model/info").json()
    assert (
        info["features"][0] == {"columna": "spi3", "canonico": "spi3_t"}
        and len(info["sha256_artefacto"]) == 64
    )


def test_predice_en_orden(cliente):
    cuerpo = {"instancias": [instancia(spi3_t=-2.5), {**instancia(spi3_t=1.5), "estacion_id": 2}]}
    r = cliente.post("/predict", json=cuerpo).json()
    assert [p["estacion_id"] for p in r["predicciones"]] == [1, 2]
    seca, humeda = r["predicciones"]
    assert seca["probabilidad"] > humeda["probabilidad"]
    assert seca["fecha_objetivo"] == "2026-04" and r["umbral"] == 0.4
    assert seca["es_sequia"] == (seca["probabilidad"] >= 0.4)


def test_fecha_objetivo_cruza_anio(cliente):
    cuerpo = {"instancias": [{**instancia(), "fecha_base": "2025-12"}]}
    assert (
        cliente.post("/predict", json=cuerpo).json()["predicciones"][0]["fecha_objetivo"]
        == "2026-01"
    )


@pytest.mark.parametrize(
    "inst",
    [
        {"estacion_id": 1, "fecha_base": "2026-03", "features": {"spi3_t": 1, "precip_t": 2}},
        instancia(extra=1.0),
    ],
)
def test_features_faltantes_o_sobrantes(cliente, inst):
    r = cliente.post("/predict", json={"instancias": [inst]})
    assert r.status_code == 422 and r.json()["type"] == "/errores/features-invalidas"
    assert r.json()["errores"]


def test_valor_no_finito(cliente):
    r = cliente.post(
        "/predict",
        content='{"instancias":[{"estacion_id":1,"fecha_base":"2026-03","features":{"spi3_t":NaN,"precip_t":1,"altitud_m":1}}]}',
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 422


@pytest.mark.parametrize("n", [0, 101])
def test_tamano_de_lote(cliente, n):
    assert cliente.post("/predict", json={"instancias": [instancia()] * n}).status_code == 422


def test_reload_requiere_token_antes_que_nada(cliente):
    assert cliente.post("/model/reload", json={}).status_code == 401
    r = cliente.post("/model/reload", json={"version": "v1"}, headers={"X-Token-Interno": "malo"})
    assert r.status_code == 401


def test_reload_cambia_de_modelo(cliente, modelos):
    hashes = crear_modelo(modelos, "v2", tipo="arbol")
    cuerpo = {"version": "v2", "sha256_artefacto": hashes[0], "sha256_metadatos": hashes[1]}
    r = cliente.post("/model/reload", json=cuerpo, headers={"X-Token-Interno": TOKEN})
    assert r.status_code == 200 and r.json()["algoritmo"] == "DecisionTreeClassifier"
    assert cliente.get("/health").json()["modelo_cargado"] == "v2"


def test_reload_hash_incorrecto_mantiene_anterior(cliente, modelos):
    hashes = crear_modelo(modelos, "v2")
    cuerpo = {"version": "v2", "sha256_artefacto": "0" * 64, "sha256_metadatos": hashes[1]}
    r = cliente.post("/model/reload", json=cuerpo, headers={"X-Token-Interno": TOKEN})
    assert r.status_code == 422 and r.json()["type"] == "/errores/hash-no-coincide"
    assert cliente.get("/health").json()["modelo_cargado"] == "v1"


def test_reload_inexistente_404(cliente):
    cuerpo = {"version": "nada", "sha256_artefacto": "0" * 64, "sha256_metadatos": "0" * 64}
    assert (
        cliente.post("/model/reload", json=cuerpo, headers={"X-Token-Interno": TOKEN}).status_code
        == 404
    )


def test_arranque_con_hash_incorrecto_queda_sin_modelo(modelos):
    from fastapi.testclient import TestClient

    crear_modelo(modelos, "v1")
    config = ConfiguracionML(
        modelos_dir=modelos,
        modelo_version="v1",
        modelo_sha256="0" * 64,
        modelo_metadatos_sha256="0" * 64,
    )
    cliente = TestClient(crear_app(config=config))
    assert cliente.get("/health").json()["estado"] == "sin_modelo"
    assert cliente.post("/predict", json={"instancias": [instancia()]}).status_code == 503
    assert cliente.get("/model/info").status_code == 503


def test_arranque_con_hash_correcto(modelos):
    from fastapi.testclient import TestClient

    pkl, js = crear_modelo(modelos, "v1")
    config = ConfiguracionML(
        modelos_dir=modelos, modelo_version="v1", modelo_sha256=pkl, modelo_metadatos_sha256=js
    )
    assert TestClient(crear_app(config=config)).get("/health").json()["estado"] == "ok"
