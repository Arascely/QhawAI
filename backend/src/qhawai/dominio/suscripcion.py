"""Planes, suscripciones y pagos (M2, M3): entidades y máquinas de estado."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from qhawai.dominio.errores import Conflicto


@dataclass(frozen=True, slots=True)
class Plan:
    id: int
    codigo: str
    nombre: str
    precio_centimos: int
    roles_permitidos: frozenset[str]
    capacidades: frozenset[str]
    limite_rpm: int
    max_zonas: int | None = None  # None = todas
    limite_diario_api: int | None = None
    moneda: str = "PEN"
    periodo_dias: int = 30

    @property
    def es_pago(self) -> bool:
        return self.precio_centimos > 0

    @property
    def todas_las_zonas(self) -> bool:
        return self.max_zonas is None

    @property
    def tiene_alertas(self) -> bool:
        return bool({"alertas_sms", "alertas_whatsapp"} & self.capacidades)


class EstadoSuscripcion(StrEnum):
    PENDIENTE = "pendiente"
    ACTIVA = "activa"
    VENCIDA = "vencida"
    CANCELADA = "cancelada"


@dataclass(slots=True)
class Suscripcion:
    id: uuid.UUID
    usuario_id: uuid.UUID
    plan_id: int
    estado: EstadoSuscripcion
    creada_en: datetime
    zonas: frozenset[str] = field(default_factory=frozenset)
    inicio_en: datetime | None = None
    fin_en: datetime | None = None
    zonas_cambiadas_en: datetime | None = None
    aviso_vencimiento_en: datetime | None = None
    cancelada_en: datetime | None = None
    motivo_cancelacion: str | None = None

    # ── Transiciones (M2 §2) ──
    def activar_o_renovar(self, ahora: datetime, periodo_dias: int) -> None:
        """Pago aprobado: pendiente/vencida → activa; activa → extiende fin_en."""
        if self.estado is EstadoSuscripcion.CANCELADA:
            raise Conflicto("la suscripción está cancelada")
        if self.estado is EstadoSuscripcion.ACTIVA and self.fin_en:
            self.fin_en = max(self.fin_en, ahora) + timedelta(days=periodo_dias)
        else:
            self.inicio_en = ahora
            self.fin_en = ahora + timedelta(days=periodo_dias)
        self.estado = EstadoSuscripcion.ACTIVA
        self.aviso_vencimiento_en = None

    def vencer(self, ahora: datetime) -> bool:
        if self.estado is EstadoSuscripcion.ACTIVA and self.fin_en and self.fin_en <= ahora:
            self.estado = EstadoSuscripcion.VENCIDA
            return True
        return False

    def cancelar(self, motivo: str, ahora: datetime) -> None:
        if self.estado is EstadoSuscripcion.CANCELADA:
            return
        self.estado = EstadoSuscripcion.CANCELADA
        self.cancelada_en = ahora
        self.motivo_cancelacion = motivo

    def puede_cambiar_zonas(self, periodo_dias: int) -> bool:
        """Una vez por periodo de 30 días (el periodo vigente empieza en fin_en − periodo)."""
        if self.zonas_cambiadas_en is None:
            return True
        if self.fin_en is None:
            return False
        return self.zonas_cambiadas_en < self.fin_en - timedelta(days=periodo_dias)

    def vigente(self, ahora: datetime) -> bool:
        return (
            self.estado is EstadoSuscripcion.ACTIVA
            and self.fin_en is not None
            and self.fin_en > ahora
        )


class EstadoPago(StrEnum):
    PENDIENTE = "pendiente"
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"
    CANCELADO = "cancelado"
    REEMBOLSADO = "reembolsado"


# Transiciones monótonas permitidas (M3 §3). Un webhook atrasado no puede revertir un aprobado.
TRANSICIONES_PAGO: dict[EstadoPago, frozenset[EstadoPago]] = {
    EstadoPago.PENDIENTE: frozenset(
        {EstadoPago.APROBADO, EstadoPago.RECHAZADO, EstadoPago.CANCELADO}
    ),
    EstadoPago.RECHAZADO: frozenset({EstadoPago.APROBADO}),
    EstadoPago.APROBADO: frozenset({EstadoPago.REEMBOLSADO}),
    EstadoPago.CANCELADO: frozenset(),
    EstadoPago.REEMBOLSADO: frozenset(),
}

# Estados de Mercado Pago (y FakePago) → estados de QhawAI.
ESTADO_PROVEEDOR: dict[str, EstadoPago | None] = {
    "approved": EstadoPago.APROBADO,
    "rejected": EstadoPago.RECHAZADO,
    "cancelled": EstadoPago.CANCELADO,
    "refunded": EstadoPago.REEMBOLSADO,
    "charged_back": EstadoPago.REEMBOLSADO,
    "pending": None,
    "in_process": None,
    "authorized": None,
}


@dataclass(slots=True)
class Pago:
    id: uuid.UUID
    suscripcion_id: uuid.UUID
    usuario_id: uuid.UUID
    proveedor: str
    referencia_externa: uuid.UUID
    monto_centimos: int
    creado_en: datetime
    moneda: str = "PEN"
    estado: EstadoPago = EstadoPago.PENDIENTE
    id_preferencia: str | None = None
    id_pago_proveedor: str | None = None
    detalle_estado: str | None = None
    aplicado_en: datetime | None = None
    actualizado_en: datetime | None = None

    def puede_pasar_a(self, nuevo: EstadoPago) -> bool:
        return nuevo is self.estado or nuevo in TRANSICIONES_PAGO[self.estado]

    def transicionar(self, nuevo: EstadoPago, ahora: datetime, detalle: str | None = None) -> bool:
        """Devuelve True si cambió. Ignora transiciones no permitidas (idempotente)."""
        if nuevo is self.estado or nuevo not in TRANSICIONES_PAGO[self.estado]:
            return False
        self.estado = nuevo
        self.detalle_estado = detalle
        self.actualizado_en = ahora
        return True
