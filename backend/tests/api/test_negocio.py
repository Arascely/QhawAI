"""Flujo HTTP completo: registro → suscripción → pago simulado → acceso por plan (M1+M2+M3)."""

from fastapi.testclient import TestClient
from qhawai.adaptadores.entrada.api.app import crear_app
from qhawai.dominio.permisos import Rol

from tests.fabricas import (
    CONTRASENA,
    cabecera,
    cargar,
    contenedor_prueba,
    crear_usuario,
    csv_sintetico,
    preparar_modelos,
)


def test_flujo_completo_agricultor():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c))
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)

    planes = cliente.get("/planes")
    assert planes.status_code == 200 and [p["codigo"] for p in planes.json()] == [
        "gratis",
        "agri_basico",
        "agri_pro",
        "empresa",
    ]
    assert planes.headers["cache-control"].startswith("public")

    cliente.post(
        "/auth/registro",
        json={"email": "ana@q.pe", "password": CONTRASENA, "nombre": "Ana", "rol": "agricultor"},
    )
    token = c.notificador.ultimo("verificar_email").variables["token"]
    cliente.post("/auth/verificar-email", json={"token": token})
    h = {
        "Authorization": "Bearer "
        + cliente.post("/auth/token", data={"username": "ana@q.pe", "password": CONTRASENA}).json()[
            "access_token"
        ]
    }

    assert cliente.get("/mapa/distritos", headers=h).status_code == 403  # plan gratis
    r = cliente.post("/suscripciones", json={"plan": "agri_basico", "zonas": ["050101"]}, headers=h)
    assert r.status_code == 201
    pago_id = r.json()["pago_id"]
    assert r.json()["checkout_url"].endswith(f"/dev/pagos/{pago_id}")
    assert (
        cliente.post(
            "/suscripciones", json={"plan": "agri_pro", "zonas": ["050101"]}, headers=h
        ).status_code
        == 409
    )

    assert cliente.post(f"/dev/pagos/{pago_id}/aprobar").json() == {"webhook": "procesado"}
    pago = cliente.get(f"/cuenta/pagos/{pago_id}", headers=h)
    assert pago.json()["estado"] == "aprobado" and pago.headers["x-permisos-cambiaron"] == "1"

    nuevo = cliente.post("/auth/refresh", headers={"X-Requested-With": "qhawai"}).json()
    h = {"Authorization": f"Bearer {nuevo['access_token']}"}
    assert "zonas:propias" in nuevo["scope"]
    distritos = cliente.get("/mapa/distritos", headers=h).json()["features"]
    assert [f["properties"]["ubigeo"] for f in distritos] == ["050101"]
    assert cliente.get("/cuenta/suscripcion", headers=h).json()["estado"] == "activa"
    assert cliente.get("/cuenta/notificaciones", headers=h).status_code == 200


def test_webhook_http_firma_invalida_y_valida():
    c = contenedor_prueba()
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    r = cliente.post(
        "/webhooks/fake?data.id=1&type=payment",
        json={},
        headers={"x-request-id": "r", "x-signature": "ts=1,v1=00"},
    )
    assert r.status_code == 401 and r.json()["type"] == "/errores/firma-invalida"
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    pago = c.repo_pagos.por_id(checkout.pago.id)
    cabeceras, data_id, cuerpo = c.proveedores_pago["fake"].simular(
        pago, "aprobar", c.reloj.ahora()
    )
    r = cliente.post(
        f"/webhooks/fake?data.id={data_id}&type=payment", content=cuerpo, headers=cabeceras
    )
    assert r.status_code == 200 and r.json() == {"resultado": "procesado"}
    assert cliente.post("/webhooks/otro").status_code in (404, 422)


def test_dev_y_fake_no_existen_en_produccion():
    c = contenedor_prueba(entorno="prod")
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    assert (
        cliente.post("/dev/pagos/00000000-0000-0000-0000-000000000000/aprobar").status_code == 404
    )
    assert cliente.post("/webhooks/fake?data.id=1", json={}).status_code == 404


def test_owner_negocio():
    c = contenedor_prueba()
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    owner = cabecera(c, crear_usuario(c, "o@q.pe", rol=Rol.OWNER))
    agricultor = cabecera(c, crear_usuario(c, "a@q.pe", plan="agri_pro"))
    assert cliente.get("/admin/negocio/metricas", headers=agricultor).status_code == 403
    m = cliente.get("/admin/negocio/metricas", headers=owner)
    assert m.status_code == 200 and "mrr_centimos" in m.json()
    assert cliente.get("/admin/suscripciones", headers=owner).json()["total"] == 0
    assert cliente.get("/admin/pagos", headers=owner).status_code == 200


def test_rate_limit_por_plan():
    c = contenedor_prueba()
    c.limitador._reloj = lambda: 1000.0  # reloj congelado: la prueba no depende de la velocidad
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    basico = cabecera(c, crear_usuario(c, "b@q.pe", plan="agri_basico"))
    codigos = [cliente.get("/cuenta", headers=basico).status_code for _ in range(121)]
    assert codigos.count(200) == 120 and codigos[-1] == 429
    r = cliente.get("/cuenta", headers=basico)
    assert r.headers["retry-after"] and r.json()["type"] == "/errores/demasiadas-solicitudes"
