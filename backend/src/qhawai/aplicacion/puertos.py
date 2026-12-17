"""Puertos (interfaces) que los casos de uso necesitan. Los adaptadores los implementan.

Solo se usan tipos del dominio y de la biblioteca estándar: nada de FastAPI, SQLAlchemy ni Redis.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Protocol

from qhawai.dominio.entidades import ApiKey, PlanActivo, RefreshToken, Usuario
from qhawai.dominio.permisos import Principal

# ───────────────────────────── Transversales ─────────────────────────────


class RelojPort(Protocol):
    def ahora(self) -> datetime: ...


class HasherPort(Protocol):
    def hash(self, contrasena: str) -> str: ...
    def verificar(self, hash_guardado: str | None, contrasena: str) -> bool: ...
    def necesita_rehash(self, hash_guardado: str) -> bool: ...


class ServicioTokens(Protocol):
    def emitir(self, principal: Principal) -> tuple[str, int]: ...
    def validar(self, token: str) -> Principal: ...


class GeneradorSecretos(Protocol):
    def token(self) -> str: ...
    def api_key(self) -> str: ...


@dataclass(frozen=True, slots=True)
class Mensaje:
    canal: str  # email | sms | whatsapp
    destino: str
    plantilla: str
    variables: Mapping[str, Any] = field(default_factory=dict)


class NotificacionPort(Protocol):
    def enviar(self, mensaje: Mensaje) -> bool: ...


@dataclass(frozen=True, slots=True)
class ResultadoLimite:
    permitido: bool
    limite: int
    restante: int
    reinicio_s: int


class LimitadorPort(Protocol):
    def consumir(self, clave: str, limite: int, periodo_s: int) -> ResultadoLimite: ...


class CachePort(Protocol):
    def obtener(self, clave: str) -> str | None: ...
    def guardar(self, clave: str, valor: str, ttl_s: int) -> None: ...
    def invalidar_prefijo(self, prefijo: str) -> int: ...


class CdnPort(Protocol):
    def purgar(self, urls: Sequence[str]) -> None: ...


class VerificadorHumanoPort(Protocol):
    """Comprueba el token de un desafío anti-bots (Cloudflare Turnstile, SEG-40)."""

    def verificar(self, token: str, ip: str) -> bool: ...


# ───────────────────────────── Usuarios (M1) ─────────────────────────────


class UsuarioRepository(Protocol):
    def por_email(self, email: str) -> Usuario | None: ...
    def por_id(self, usuario_id: uuid.UUID) -> Usuario | None: ...
    def crear(self, usuario: Usuario) -> Usuario: ...
    def actualizar(self, usuario: Usuario) -> None: ...
    def registrar_login(self, usuario_id: uuid.UUID, ahora: datetime) -> None: ...


class VerificacionRepository(Protocol):
    def crear(self, usuario_id: uuid.UUID, sha256_token: str, expira_en: datetime) -> None: ...
    def consumir(self, sha256_token: str, ahora: datetime) -> uuid.UUID | None: ...


class RefreshTokenRepository(Protocol):
    def crear(self, token: RefreshToken) -> None: ...
    def por_hash(self, sha256_token: str) -> RefreshToken | None: ...
    def marcar_usado(self, token_id: int, ahora: datetime) -> bool:
        """Marca el token como usado solo si no lo estaba. Devuelve False si ya estaba usado."""
        ...

    def revocar_familia(self, familia_id: uuid.UUID, ahora: datetime) -> None: ...
    def revocar_usuario(self, usuario_id: uuid.UUID, ahora: datetime) -> None: ...


class ApiKeyRepository(Protocol):
    def crear(self, clave: ApiKey) -> None: ...
    def listar(self, usuario_id: uuid.UUID) -> list[ApiKey]: ...
    def por_hash(self, sha256_clave: str) -> ApiKey | None: ...
    def revocar(self, clave_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool: ...
    def marcar_uso(self, clave_id: uuid.UUID, ahora: datetime) -> None: ...


class PlanActivoRepository(Protocol):
    """Lectura mínima del plan vigente (M2) que necesita la autenticación."""

    def plan_activo(self, usuario_id: uuid.UUID, ahora: datetime) -> PlanActivo | None: ...


# ───────────────────────────── Estaciones, series y predicciones ─────────────────────────────


@dataclass(frozen=True, slots=True)
class EstacionDTO:
    id: int
    codigo: str
    nombre: str
    provincia: str
    distrito: str
    distrito_ubigeo: str | None
    latitud: float
    longitud: float
    altitud_m: float


class EstacionRepository(Protocol):
    def listar_activas(self) -> list[EstacionDTO]: ...
    def por_id(self, estacion_id: int) -> EstacionDTO | None: ...
    def por_codigos(self, codigos: Iterable[str]) -> dict[str, EstacionDTO]: ...


@dataclass(frozen=True, slots=True)
class PuntoSPI:
    fecha: date
    valor: float
    categoria: str


class SerieRepository(Protocol):
    def obtener_spi(
        self, estacion_id: int, escala: int, desde: date, hasta: date
    ) -> list[PuntoSPI]: ...
    def ultimo_spi(self, escala: int) -> dict[int, PuntoSPI]: ...
    def ultima_fecha_spi(self, estacion_id: int, escala: int) -> date | None: ...
