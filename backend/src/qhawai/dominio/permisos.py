"""RBAC con scopes (specs/modulos/M1-usuarios-roles.md §1)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class Rol(StrEnum):
    OWNER = "owner"
    AGRICULTOR = "agricultor"
    EMPRESA = "empresa"


class Scope(StrEnum):
    CUENTA = "cuenta"
    ZONAS_PROPIAS = "zonas:propias"
    ZONAS_TODAS = "zonas:todas"
    HISTORICO = "historico:completo"
    MODELO_MEJOR = "modelo:mejor"
    ALERTAS = "alertas"
    API = "api"
    REPORTES = "reportes:pdf"
    DATOS_CARGAR = "datos:cargar"
    MODELOS_GESTIONAR = "modelos:gestionar"
    MODELOS_METRICAS = "modelos:metricas"
    NEGOCIO = "negocio:ver"
    ENSO = "enso:gestionar"


# Capacidad (feature flag del plan) → scope.
CAPACIDAD_A_SCOPE: dict[str, Scope] = {
    "zonas_propias": Scope.ZONAS_PROPIAS,
    "zonas_todas": Scope.ZONAS_TODAS,
    "historico_completo": Scope.HISTORICO,
    "modelo_mejor": Scope.MODELO_MEJOR,
    "alertas_sms": Scope.ALERTAS,
    "alertas_whatsapp": Scope.ALERTAS,
    "api_acceso": Scope.API,
    "reportes_pdf": Scope.REPORTES,
}

SCOPES_OWNER: frozenset[Scope] = frozenset(Scope)

# Qué scopes puede llegar a tener cada rol por plan (defensa contra escalada, SEG-18).
PERMITIDOS_POR_ROL: dict[Rol, frozenset[Scope]] = {
    Rol.OWNER: SCOPES_OWNER,
    Rol.AGRICULTOR: frozenset(
        {Scope.CUENTA, Scope.ZONAS_PROPIAS, Scope.HISTORICO, Scope.MODELO_MEJOR, Scope.ALERTAS}
    ),
    Rol.EMPRESA: frozenset(
        {
            Scope.CUENTA,
            Scope.ZONAS_TODAS,
            Scope.HISTORICO,
            Scope.MODELO_MEJOR,
            Scope.API,
            Scope.REPORTES,
        }
    ),
}

TODAS_LAS_ZONAS = "*"


@dataclass(frozen=True, slots=True)
class Principal:
    """Identidad autenticada de una solicitud (usuario con JWT o API key)."""

    usuario_id: uuid.UUID
    rol: Rol
    scopes: frozenset[str] = field(default_factory=frozenset)
    plan: str = "gratis"
    zonas: frozenset[str] = field(default_factory=frozenset)
    via_api_key: bool = False

    def tiene(self, scope: Scope | str) -> bool:
        return str(scope) in self.scopes

    def puede_ver_zona(self, ubigeo: str) -> bool:
        return TODAS_LAS_ZONAS in self.zonas or ubigeo in self.zonas

    @property
    def ve_modelo_mejor(self) -> bool:
        return self.tiene(Scope.MODELO_MEJOR)


@dataclass(frozen=True, slots=True)
class Permisos:
    scopes: frozenset[str]
    zonas: frozenset[str]


def resolver_permisos(
    rol: Rol,
    email_verificado: bool,
    capacidades_plan: Iterable[str] = (),
    zonas_suscritas: Iterable[str] = (),
) -> Permisos:
    """Función pura: rol + plan activo + zonas + verificación → scopes y zonas del token."""
    if rol is Rol.OWNER:
        return Permisos(frozenset(str(s) for s in SCOPES_OWNER), frozenset({TODAS_LAS_ZONAS}))
    if not email_verificado:
        return Permisos(frozenset({str(Scope.CUENTA)}), frozenset())
    del_plan = {CAPACIDAD_A_SCOPE[c] for c in capacidades_plan if c in CAPACIDAD_A_SCOPE}
    scopes = ({Scope.CUENTA} | del_plan) & PERMITIDOS_POR_ROL[rol]
    if Scope.ZONAS_TODAS in scopes:
        zonas = frozenset({TODAS_LAS_ZONAS})
    elif Scope.ZONAS_PROPIAS in scopes:
        zonas = frozenset(zonas_suscritas)
    else:
        zonas = frozenset()
    return Permisos(frozenset(str(s) for s in scopes), zonas)
