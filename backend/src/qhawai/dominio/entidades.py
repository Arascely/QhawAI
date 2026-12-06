"""Entidades de dominio (dataclasses sin dependencias de infraestructura)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from qhawai.dominio.permisos import Rol


@dataclass(slots=True)
class Usuario:
    id: uuid.UUID
    email: str
    hash_password: str
    rol: Rol
    nombre: str
    telefono_e164: str | None = None
    canal_alertas: str = "whatsapp"
    email_verificado_en: datetime | None = None
    activo: bool = True
    creado_en: datetime | None = None

    @property
    def email_verificado(self) -> bool:
        return self.email_verificado_en is not None


@dataclass(slots=True)
class RefreshToken:
    id: int | None
    usuario_id: uuid.UUID
    familia_id: uuid.UUID
    sha256_token: str
    emitido_en: datetime
    expira_en: datetime
    usado_en: datetime | None = None
    revocado_en: datetime | None = None

    def vigente(self, ahora: datetime) -> bool:
        return self.usado_en is None and self.revocado_en is None and ahora < self.expira_en


@dataclass(slots=True)
class ApiKey:
    id: uuid.UUID
    usuario_id: uuid.UUID
    nombre: str
    prefijo: str
    sha256_clave: str
    creada_en: datetime
    ultimo_uso_en: datetime | None = None
    expira_en: datetime | None = None
    revocada_en: datetime | None = None

    def activa(self, ahora: datetime) -> bool:
        return self.revocada_en is None and (self.expira_en is None or ahora < self.expira_en)


@dataclass(frozen=True, slots=True)
class PlanActivo:
    """Lo que el sistema necesita saber del plan vigente de un usuario para darle permisos."""

    codigo: str
    capacidades: frozenset[str] = field(default_factory=frozenset)
    zonas: frozenset[str] = field(default_factory=frozenset)
    limite_rpm: int = 60
    limite_diario_api: int | None = None


PLAN_GRATIS = PlanActivo(codigo="gratis", limite_rpm=60)
