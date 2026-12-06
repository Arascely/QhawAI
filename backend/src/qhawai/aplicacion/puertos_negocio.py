"""Puertos de planes, suscripciones, pagos y notificaciones (M2, M3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from qhawai.dominio.suscripcion import Pago, Plan, Suscripcion


class PlanRepository(Protocol):
    def listar(self) -> list[Plan]: ...
    def por_codigo(self, codigo: str) -> Plan | None: ...
    def por_id(self, plan_id: int) -> Plan | None: ...


class SuscripcionRepository(Protocol):
    def crear(self, suscripcion: Suscripcion) -> None:
        """Lanza Conflicto si el usuario ya tiene una pendiente."""
        ...

    def por_id(self, suscripcion_id: uuid.UUID) -> Suscripcion | None: ...
    def actual(self, usuario_id: uuid.UUID) -> Suscripcion | None:
        """La activa o, si no hay, la pendiente."""
        ...

    def guardar(self, suscripcion: Suscripcion) -> None: ...
    def listar(self, estado: str | None = None) -> list[Suscripcion]: ...


@dataclass(frozen=True, slots=True)
class Preferencia:
    id: str
    checkout_url: str


@dataclass(frozen=True, slots=True)
class EstadoPagoProveedor:
    id: str
    estado: str  # approved | rejected | cancelled | refunded | charged_back | pending | …
    referencia_externa: str
    monto_centimos: int
    moneda: str
    detalle: str | None = None


class PagoPort(Protocol):
    """Proveedor de pagos (Mercado Pago sandbox o FakePago)."""

    nombre: str

    def crear_preferencia(self, pago: Pago, plan: Plan) -> Preferencia: ...
    def verificar_firma(
        self, cabeceras: Mapping[str, str], data_id: str, ahora: datetime
    ) -> bool: ...
    def consultar_pago(self, id_pago_proveedor: str) -> EstadoPagoProveedor: ...


@dataclass(frozen=True, slots=True)
class EventoWebhook:
    proveedor: str
    id_solicitud: str
    tipo: str | None
    id_recurso: str | None
    firma_valida: bool
    sha256_cuerpo: str
    cuerpo: Mapping[str, Any] | None


TransicionPago = Callable[[Pago, Suscripcion, Plan], list[Suscripcion]]


class PagoRepository(Protocol):
    def crear(self, pago: Pago) -> None: ...
    def por_id(self, pago_id: uuid.UUID) -> Pago | None: ...
    def por_referencia(self, referencia: str) -> Pago | None: ...
    def listar(
        self, usuario_id: uuid.UUID | None = None, estado: str | None = None
    ) -> list[Pago]: ...
    def actualizar(self, pago: Pago) -> None: ...
    def pendientes_antes_de(self, limite: datetime) -> list[Pago]: ...
    def transicionar(self, pago_id: uuid.UUID, funcion: TransicionPago) -> Pago:
        """Bloquea pago y suscripción (FOR UPDATE), aplica `funcion` y guarda todo en una
        transacción. `funcion` modifica pago y suscripción en sitio y devuelve otras
        suscripciones a guardar (p. ej. la anterior cancelada por cambio de plan)."""
        ...

    def registrar_evento(self, evento: EventoWebhook) -> bool:
        """False si el evento (proveedor, id_solicitud) ya existía (idempotencia)."""
        ...

    def cerrar_evento(
        self, proveedor: str, id_solicitud: str, resultado: str, error: str | None = None
    ) -> None: ...


class NotificacionRepository(Protocol):
    def registrar(
        self,
        usuario_id: uuid.UUID,
        canal: str,
        plantilla: str,
        clave: str,
        referencia: Mapping[str, Any],
        estado: str,
        error: str | None,
    ) -> bool:
        """False si la clave de idempotencia ya existía."""
        ...

    def existe(self, clave: str) -> bool: ...
    def listar(
        self, usuario_id: uuid.UUID, limite: int, desplazamiento: int
    ) -> list[dict[str, Any]]: ...


class BloqueoPort(Protocol):
    def intentar(self, nombre: str) -> AbstractContextManager[bool]:
        """Context manager que devuelve True si obtuvo el bloqueo exclusivo (job)."""
        ...
