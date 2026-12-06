from datetime import UTC, datetime, timedelta

import pytest
from qhawai.adaptadores.salida.pagos import firmar, verificar_firma_mp

AHORA = datetime(2026, 4, 1, 12, tzinfo=UTC)
TS = str(int(AHORA.timestamp()))
SECRETO = "secreto-webhook"


def _cabeceras(firma: str, request_id: str = "req-1", ts: str = TS) -> dict:
    return {"x-signature": f"ts={ts},v1={firma}", "x-request-id": request_id}


def test_manifiesto_de_mercado_pago():
    """Vector calculado a mano con el manifiesto documentado por Mercado Pago."""
    import hashlib
    import hmac

    esperado = hmac.new(
        b"secreto-webhook", f"id:123456;request-id:req-1;ts:{TS};".encode(), hashlib.sha256
    ).hexdigest()
    assert firmar(SECRETO, "123456", "req-1", TS) == esperado


def test_firma_valida():
    assert verificar_firma_mp(
        SECRETO, _cabeceras(firmar(SECRETO, "123", "req-1", TS)), "123", AHORA
    )


def test_data_id_alfanumerico_en_minusculas():
    firma = firmar(SECRETO, "ABC123", "req-1", TS)
    assert verificar_firma_mp(SECRETO, _cabeceras(firma), "ABC123", AHORA)
    assert firma == firmar(SECRETO, "abc123", "req-1", TS)


@pytest.mark.parametrize(
    "mutacion",
    [
        lambda f: f[:-1] + ("0" if f[-1] != "0" else "1"),  # un carácter distinto
        lambda f: f.upper(),
    ],
)
def test_firma_alterada(mutacion):
    firma = mutacion(firmar(SECRETO, "123", "req-1", TS))
    assert not verificar_firma_mp(SECRETO, _cabeceras(firma), "123", AHORA)


def test_otro_request_id_o_secreto():
    firma = firmar(SECRETO, "123", "req-1", TS)
    assert not verificar_firma_mp(SECRETO, _cabeceras(firma, request_id="req-2"), "123", AHORA)
    assert not verificar_firma_mp("otro", _cabeceras(firma), "123", AHORA)
    assert not verificar_firma_mp("", _cabeceras(firma), "123", AHORA)


def test_ventana_de_tiempo_y_milisegundos():
    firma = firmar(SECRETO, "123", "req-1", TS)
    assert not verificar_firma_mp(SECRETO, _cabeceras(firma), "123", AHORA + timedelta(minutes=6))
    ts_ms = TS + "000"
    assert verificar_firma_mp(
        SECRETO, _cabeceras(firmar(SECRETO, "123", "req-1", ts_ms), ts=ts_ms), "123", AHORA
    )


@pytest.mark.parametrize(
    "cabeceras",
    [
        {},
        {"x-signature": "basura", "x-request-id": "r"},
        {"x-signature": "ts=abc,v1=x", "x-request-id": "r"},
    ],
)
def test_cabeceras_mal_formadas(cabeceras):
    assert not verificar_firma_mp(SECRETO, cabeceras, "123", AHORA)
