"""RF-24: LR, árbol y MLP como Pipeline funcionan sin cambios de código."""

import pytest

from tests.conftest import crear_modelo, instancia


@pytest.mark.parametrize("tipo", ["lr", "arbol", "mlp"])
def test_cualquier_clasificador(modelos, servicio, tipo):
    servicio.cargar(tipo, *crear_modelo(modelos, tipo, tipo=tipo))
    modelo, probabilidades = servicio.predecir([instancia(spi3_t=-2.0), instancia(spi3_t=2.0)])
    assert modelo.metadatos.version == tipo
    assert all(0 <= p <= 1 for p in probabilidades)


def test_modelos_de_ejemplo_versionados():
    """Los .pkl de ejemplo del repo cargan con los hashes publicados en .env.example."""
    from pathlib import Path

    from qhawai_ml.servicio import ServicioModelo

    raiz = Path(__file__).resolve().parents[2]
    env = dict(
        linea.split("=", 1)[0:2]
        for linea in (raiz / ".env.example").read_text(encoding="utf-8").splitlines()
        if "=" in linea and not linea.startswith("#")
    )
    valor = lambda k: env[k].split("#")[0].strip()  # noqa: E731
    servicio = ServicioModelo(raiz / "ml-service" / "models")
    for prefijo in ("MODELO_ESTANDAR", "MODELO_MEJOR"):
        cargado = servicio.cargar(
            valor(f"{prefijo}_VERSION"),
            valor(f"{prefijo}_SHA256"),
            valor(f"{prefijo}_METADATOS_SHA256"),
        )
        assert len(cargado.metadatos.features) == 11
