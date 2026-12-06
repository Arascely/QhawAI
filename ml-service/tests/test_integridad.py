"""SEG-01…SEG-03: nada se deserializa sin verificar su SHA-256; rutas seguras; carga atómica."""

import os

import pytest
from qhawai_ml.errores import (
    ArtefactoInvalido,
    HashNoCoincide,
    MetadatosInvalidos,
    ModeloNoEncontrado,
    SklearnIncompatible,
)
from qhawai_ml.integridad import ruta_segura
from qhawai_ml.servicio import ServicioModelo

from tests.conftest import crear_modelo, sha


def test_carga_con_hashes_correctos(modelos, servicio):
    cargado = servicio.cargar("v1", *crear_modelo(modelos, "v1"))
    assert cargado.metadatos.version == "v1" and cargado.metadatos.canonicas == (
        "spi3_t",
        "precip_t",
        "altitud_m",
    )


def test_un_byte_cambiado_no_se_deserializa(modelos, servicio, monkeypatch):
    pkl, js = crear_modelo(modelos, "v1")
    servicio.cargar("v1", pkl, js)
    pkl2, js2 = crear_modelo(modelos, "v2")
    with (modelos / "v2.pkl").open("ab") as f:
        f.write(b"\x00")  # manipulado después de registrar el hash
    llamado = []
    monkeypatch.setattr("joblib.load", lambda *a, **k: llamado.append(1))
    with pytest.raises(HashNoCoincide):
        servicio.cargar("v2", pkl2, js2)
    assert llamado == []  # joblib.load nunca se ejecutó
    assert servicio.actual.metadatos.version == "v1"  # el anterior sigue activo


def test_json_manipulado(modelos, servicio):
    pkl, js = crear_modelo(modelos, "v1")
    (modelos / "v1.json").write_text((modelos / "v1.json").read_text().replace("0.4", "0.9"))
    with pytest.raises(HashNoCoincide):
        servicio.cargar("v1", pkl, js)


@pytest.mark.parametrize("version", ["../v1", "v1/../../x", "..", "con espacio", "a" * 41])
def test_path_traversal(modelos, version):
    with pytest.raises(ModeloNoEncontrado):
        ruta_segura(modelos, version, ".pkl")


@pytest.mark.skipif(os.name == "nt", reason="crear symlinks requiere privilegios en Windows")
def test_symlink_rechazado(modelos, tmp_path_factory):
    afuera = tmp_path_factory.mktemp("afuera")
    crear_modelo(afuera, "malo")
    (modelos / "malo.pkl").symlink_to(afuera / "malo.pkl")
    with pytest.raises(ModeloNoEncontrado):
        ruta_segura(modelos, "malo", ".pkl")


def test_archivo_inexistente(servicio):
    with pytest.raises(ModeloNoEncontrado):
        servicio.cargar("no-existe", "a" * 64, "b" * 64)


def test_version_de_sklearn_distinta(modelos, servicio):
    hashes = crear_modelo(modelos, "viejo", sklearn_version="0.24.2")
    with pytest.raises(SklearnIncompatible, match=r"0.24.2"):
        servicio.cargar("viejo", *hashes)


def test_sklearn_esperado_por_entorno(modelos):
    hashes = crear_modelo(modelos, "v1")
    with pytest.raises(SklearnIncompatible, match="SKLEARN_VERSION"):
        ServicioModelo(modelos, sklearn_esperado="0.99.0").cargar("v1", *hashes)


@pytest.mark.parametrize(
    "extra", [{"umbral": 1.5}, {"mes_ciclico": "t+2"}, {"features": []}, {"version": "otra"}]
)
def test_metadatos_invalidos(modelos, servicio, extra):
    hashes = crear_modelo(modelos, "v1", **extra)
    with pytest.raises(MetadatosInvalidos):
        servicio.cargar("v1", *hashes)


def test_json_sin_umbral(modelos, servicio):
    import json

    pkl, _ = crear_modelo(modelos, "v1")
    datos = json.loads((modelos / "v1.json").read_text())
    del datos["umbral"]
    (modelos / "v1.json").write_text(json.dumps(datos))
    with pytest.raises(MetadatosInvalidos):
        servicio.cargar("v1", pkl, sha(modelos / "v1.json"))


def test_columnas_distintas_al_entrenamiento(modelos, servicio):
    hashes = crear_modelo(modelos, "v1", features=[{"columna": "otra", "canonico": "spi3_t"}])
    with pytest.raises(ArtefactoInvalido, match="no coinciden"):
        servicio.cargar("v1", *hashes)


def test_hash_mal_formado(modelos, servicio):
    crear_modelo(modelos, "v1")
    with pytest.raises(HashNoCoincide):
        servicio.cargar("v1", "xyz", "abc")
