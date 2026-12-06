import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from qhawai.adaptadores.salida.seguridad import Argon2Hasher, JwtHs256, TokenInvalido
from qhawai.adaptadores.salida.transversales import enmascarar
from qhawai.dominio.permisos import Principal, Rol

SECRETO = "s" * 40
JWT = JwtHs256(SECRETO, "qhawai", "qhawai-api", 15)
P = Principal(
    uuid.uuid4(),
    Rol.AGRICULTOR,
    frozenset({"cuenta", "alertas"}),
    "agri_basico",
    frozenset({"050101"}),
)


def test_ida_y_vuelta():
    token, segundos = JWT.emitir(P)
    assert segundos == 900
    assert JWT.validar(token) == P


def test_expirado():
    token, _ = JWT.emitir(P, ahora=datetime.now(UTC) - timedelta(hours=1))
    with pytest.raises(TokenInvalido):
        JWT.validar(token)


def test_firma_alterada():
    token, _ = JWT.emitir(P)
    with pytest.raises(TokenInvalido):
        JwtHs256("otro" * 10, "qhawai", "qhawai-api", 15).validar(token)


def test_alg_none_rechazado():
    claims = jwt.decode(JWT.emitir(P)[0], options={"verify_signature": False})
    sin_firma = jwt.encode(claims, key=None, algorithm="none")
    with pytest.raises(TokenInvalido):
        JWT.validar(sin_firma)


def test_audiencia_incorrecta():
    token, _ = JwtHs256(SECRETO, "qhawai", "otra-api", 15).emitir(P)
    with pytest.raises(TokenInvalido):
        JWT.validar(token)


def test_argon2():
    h = Argon2Hasher()
    hash_ = h.hash("una-contraseña-larga")
    assert hash_.startswith("$argon2id$")
    assert h.verificar(hash_, "una-contraseña-larga")
    assert not h.verificar(hash_, "otra")
    assert not h.verificar(None, "una-contraseña-larga")  # usuario inexistente
    assert not h.verificar("basura", "x")


@pytest.mark.parametrize(
    ("entrada", "salida"),
    [("+51987654321", "+51******321"), ("ana@unsch.edu.pe", "a***@unsch.edu.pe")],
)
def test_enmascarar(entrada, salida):
    assert enmascarar(entrada) == salida
