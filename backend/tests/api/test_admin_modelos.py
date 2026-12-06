from fastapi.testclient import TestClient
from qhawai.adaptadores.entrada.api.app import crear_app
from qhawai.dominio.permisos import Rol

from tests.fabricas import cabecera, contenedor_prueba, crear_usuario


def test_flujo_registrar_activar_estado_y_metricas():
    c = contenedor_prueba()
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    owner = cabecera(c, crear_usuario(c, "o@q.pe", rol=Rol.OWNER))
    empresa = cabecera(c, crear_usuario(c, "e@q.pe", rol=Rol.EMPRESA, plan="empresa"))

    cuerpo = {
        "version": "ejemplo-arbol",
        "sha256_artefacto": "a" * 64,
        "sha256_metadatos": "b" * 64,
    }
    assert cliente.post("/admin/modelos", json=cuerpo, headers=empresa).status_code == 403
    r = cliente.post("/admin/modelos", json=cuerpo, headers=owner)
    assert r.status_code == 201 and r.json()["estado"] == "registrado"
    assert cliente.post("/admin/modelos", json=cuerpo, headers=owner).status_code == 409
    assert (
        cliente.post(
            "/admin/modelos", json={**cuerpo, "sha256_artefacto": "x"}, headers=owner
        ).status_code
        == 422
    )

    r = cliente.post(
        "/admin/modelos/ejemplo-arbol/activar?ranura=estandar&regenerar=false", headers=owner
    )
    assert r.status_code == 200 and r.json()["modelo"]["ranuras"] == ["estandar"]
    assert (
        cliente.post("/admin/modelos/ejemplo-arbol/activar?ranura=otra", headers=owner).status_code
        == 422
    )
    assert (
        cliente.post("/admin/modelos/nada/activar?ranura=mejor", headers=owner).status_code == 404
    )

    listado = cliente.get("/admin/modelos", headers=owner).json()
    assert listado[0]["estado"] == "en_uso" and listado[0]["umbral"] is not None
    estado = cliente.get("/admin/modelo", headers=owner).json()
    assert {e["ranura"] for e in estado} == {"estandar", "mejor"}
    assert cliente.get("/admin/modelos/metricas", headers=owner).status_code == 200
    assert cliente.get("/admin/modelos/metricas", headers=empresa).status_code == 403
