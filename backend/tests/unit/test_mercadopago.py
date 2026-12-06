"""Adaptador MercadoPagoSandbox contra un servidor simulado (respx)."""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
import respx
from qhawai.adaptadores.salida.pagos import MercadoPagoSandbox
from qhawai.dominio.errores import ErrorServicioExterno, ServicioNoDisponible
from qhawai.dominio.suscripcion import Pago, Plan

PLAN = Plan(
    2, "agri_basico", "Agricultor Básico", 500, frozenset({"agricultor"}), frozenset(), 120, 1
)
PAGO = Pago(
    uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "mercadopago", uuid.uuid4(), 500, datetime.now(UTC)
)


@pytest.fixture
def mp():
    return MercadoPagoSandbox("TEST-token", "secreto", "https://api.x", "https://x")


@respx.mock
def test_crear_preferencia_sin_datos_personales(mp):
    ruta = respx.post("https://api.mercadopago.com/checkout/preferences").mock(
        return_value=httpx.Response(
            201, json={"id": "pref-1", "sandbox_init_point": "https://sandbox.mp/checkout"}
        )
    )
    preferencia = mp.crear_preferencia(PAGO, PLAN)
    assert preferencia.checkout_url == "https://sandbox.mp/checkout"
    enviado = json.loads(ruta.calls[0].request.content)
    assert "payer" not in enviado
    assert enviado["items"][0]["unit_price"] == 5.0 and enviado["items"][0]["currency_id"] == "PEN"
    assert enviado["external_reference"] == str(PAGO.referencia_externa)
    assert enviado["notification_url"] == "https://api.x/webhooks/mercadopago"
    assert ruta.calls[0].request.headers["X-Idempotency-Key"] == str(PAGO.id)


@respx.mock
def test_consultar_pago(mp):
    respx.get("https://api.mercadopago.com/v1/payments/123").mock(
        return_value=httpx.Response(200, json={
            "id": 123, "status": "approved", "status_detail": "accredited",
            "external_reference": "ref", "transaction_amount": 15.0, "currency_id": "PEN",
        })
    )  # fmt: skip
    estado = mp.consultar_pago("123")
    assert (estado.id, estado.estado, estado.monto_centimos, estado.referencia_externa) == (
        "123",
        "approved",
        1500,
        "ref",
    )


@respx.mock
def test_errores(mp):
    respx.get("https://api.mercadopago.com/v1/payments/1").mock(return_value=httpx.Response(503))
    respx.get("https://api.mercadopago.com/v1/payments/2").mock(return_value=httpx.Response(404))
    with pytest.raises(ServicioNoDisponible):
        mp.consultar_pago("1")
    with pytest.raises(ErrorServicioExterno):
        mp.consultar_pago("2")
    with pytest.raises(ErrorServicioExterno):
        mp.consultar_pago("../otra")
