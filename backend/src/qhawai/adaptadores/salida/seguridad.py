"""Adaptadores de seguridad: Argon2id (contraseñas), JWT HS256, secretos aleatorios y SHA-256."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from qhawai.dominio.permisos import Principal, Rol


def sha256_hex(datos: str | bytes) -> str:
    if isinstance(datos, str):
        datos = datos.encode()
    return hashlib.sha256(datos).hexdigest()


def comparar_constante(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class Argon2Hasher:
    """Argon2id con los parámetros por defecto de argon2-cffi (perfil RFC 9106 bajo en memoria)."""

    def __init__(self) -> None:
        self._ph = PasswordHasher()
        # Hash ficticio para igualar tiempos cuando el usuario no existe (SEG-17).
        self._ficticio = self._ph.hash(secrets.token_urlsafe(16))

    def hash(self, contrasena: str) -> str:
        return self._ph.hash(contrasena)

    def verificar(self, hash_guardado: str | None, contrasena: str) -> bool:
        try:
            return self._ph.verify(hash_guardado or self._ficticio, contrasena) and bool(
                hash_guardado
            )
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def necesita_rehash(self, hash_guardado: str) -> bool:
        return self._ph.check_needs_rehash(hash_guardado)


class SecretosOS:
    """Genera secretos aleatorios de 256 bits."""

    def token(self) -> str:
        return secrets.token_urlsafe(32)

    def api_key(self) -> str:
        return "qk_" + secrets.token_urlsafe(32)


class TokenInvalido(Exception):
    pass


@dataclass(frozen=True, slots=True)
class JwtHs256:
    secreto: str
    emisor: str
    audiencia: str
    expira_min: int

    def emitir(self, principal: Principal, ahora: datetime | None = None) -> tuple[str, int]:
        ahora = ahora or datetime.now(UTC)
        segundos = self.expira_min * 60
        claims = {
            "iss": self.emisor,
            "aud": self.audiencia,
            "sub": str(principal.usuario_id),
            "rol": principal.rol.value,
            "scope": " ".join(sorted(principal.scopes)),
            "plan": principal.plan,
            "zonas": sorted(principal.zonas),
            "iat": int(ahora.timestamp()),
            "exp": int((ahora + timedelta(seconds=segundos)).timestamp()),
            "jti": uuid.uuid4().hex,
        }
        return jwt.encode(claims, self.secreto, algorithm="HS256"), segundos

    def validar(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self.secreto,
                algorithms=["HS256"],  # fija el algoritmo: rechaza "none" y RS/HS confusion
                audience=self.audiencia,
                issuer=self.emisor,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
        except jwt.PyJWTError as error:
            raise TokenInvalido(str(error)) from error
        return Principal(
            usuario_id=uuid.UUID(claims["sub"]),
            rol=Rol(claims["rol"]),
            scopes=frozenset(claims.get("scope", "").split()),
            plan=claims.get("plan", "gratis"),
            zonas=frozenset(claims.get("zonas", [])),
        )
