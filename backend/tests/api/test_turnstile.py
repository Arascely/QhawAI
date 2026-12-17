"""SEG-40: login y registro exigen el token de Turnstile solo si TURNSTILE_SECRETO está configurado."""

import httpx
import pytest
from qhawai.adaptadores.salida.turnstile import VerificadorTurnstile
from qhawai.dominio.errores import ServicioNoDisponible

from tests.fabricas import CONTRASENA, crear_usuario


class VerificadorFalso:
    def __init__(self) -> None:
        self.llamadas: list[tuple[str, str]] = []

    def verificar(self, token: str, ip: str) -> bool:
        self.llamadas.append((token, ip))
        return token == "token-bueno"


def _login(cliente, token=None):
    datos = {"username": "a@ejemplo.pe", "password": CONTRASENA}
    if token is not None:
        datos["cf-turnstile-response"] = token
    return cliente.post("/auth/token", data=datos)


def test_sin_secreto_no_se_pide_token(cliente, c):
    crear_usuario(c, "a@ejemplo.pe")
    assert c.auth.humano is None
    assert _login(cliente).status_code == 200


def test_login_exige_token_valido(cliente, c):
    crear_usuario(c, "a@ejemplo.pe")
    c.auth.humano = falso = VerificadorFalso()
    assert _login(cliente).status_code == 422
    assert _login(cliente, "token-malo").status_code == 422
    assert _login(cliente, "token-bueno").status_code == 200
    assert [t for t, _ in falso.llamadas] == ["token-malo", "token-bueno"]


def test_registro_exige_token_valido(cliente, c):
    c.auth.humano = VerificadorFalso()
    cuerpo = {"email": "b@ejemplo.pe", "password": CONTRASENA, "nombre": "B", "rol": "agricultor"}
    assert cliente.post("/auth/registro", json=cuerpo).status_code == 422
    r = cliente.post("/auth/registro", json={**cuerpo, "turnstile_token": "token-bueno"})
    assert r.status_code == 202


def _verificador(respuesta: httpx.Response | Exception) -> tuple[VerificadorTurnstile, list]:
    enviados: list[dict] = []

    def manejar(solicitud: httpx.Request) -> httpx.Response:
        enviados.append(dict(httpx.QueryParams(solicitud.content.decode())))
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    v = VerificadorTurnstile("secreto-x")
    v._http = httpx.Client(transport=httpx.MockTransport(manejar))
    return v, enviados


def test_adaptador_envia_secreto_token_e_ip():
    v, enviados = _verificador(httpx.Response(200, json={"success": True}))
    assert v.verificar("tok", "203.0.113.5") is True
    assert enviados == [{"secret": "secreto-x", "response": "tok", "remoteip": "203.0.113.5"}]


def test_adaptador_rechaza_si_cloudflare_dice_que_no():
    v, _ = _verificador(
        httpx.Response(200, json={"success": False, "error-codes": ["timeout-or-duplicate"]})
    )
    assert v.verificar("tok", "203.0.113.5") is False


def test_adaptador_falla_cerrado_sin_red():
    v, _ = _verificador(httpx.ConnectError("sin red"))
    with pytest.raises(ServicioNoDisponible):
        v.verificar("tok", "203.0.113.5")
