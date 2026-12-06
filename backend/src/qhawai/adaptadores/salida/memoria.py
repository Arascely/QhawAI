"""Repositorios en memoria: implementan los mismos puertos que los SQL.

Se usan en las pruebas unitarias y de API (sin base de datos). Las pruebas de integración
verifican que los repositorios SQL se comportan igual.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import replace
from datetime import datetime

from qhawai.dominio.entidades import ApiKey, PlanActivo, RefreshToken, Usuario


class UsuariosMemoria:
    def __init__(self) -> None:
        self.datos: dict[uuid.UUID, Usuario] = {}

    def por_email(self, email: str) -> Usuario | None:
        return next(
            (copy.copy(u) for u in self.datos.values() if u.email.lower() == email.lower()), None
        )

    def por_id(self, usuario_id: uuid.UUID) -> Usuario | None:
        u = self.datos.get(usuario_id)
        return copy.copy(u) if u else None

    def crear(self, usuario: Usuario) -> Usuario:
        if self.por_email(usuario.email):
            raise ValueError("email duplicado")
        self.datos[usuario.id] = copy.copy(usuario)
        return usuario

    def actualizar(self, usuario: Usuario) -> None:
        self.datos[usuario.id] = copy.copy(usuario)

    def registrar_login(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        return None


class VerificacionesMemoria:
    def __init__(self) -> None:
        self.datos: dict[str, tuple[uuid.UUID, datetime, datetime | None]] = {}

    def crear(self, usuario_id: uuid.UUID, sha256_token: str, expira_en: datetime) -> None:
        self.datos[sha256_token] = (usuario_id, expira_en, None)

    def consumir(self, sha256_token: str, ahora: datetime) -> uuid.UUID | None:
        registro = self.datos.get(sha256_token)
        if registro is None or registro[2] is not None or ahora >= registro[1]:
            return None
        self.datos[sha256_token] = (registro[0], registro[1], ahora)
        return registro[0]


class RefreshMemoria:
    def __init__(self) -> None:
        self.datos: dict[int, RefreshToken] = {}
        self._siguiente = 1

    def crear(self, token: RefreshToken) -> None:
        token = replace(token, id=self._siguiente)
        self.datos[self._siguiente] = token
        self._siguiente += 1

    def por_hash(self, sha256_token: str) -> RefreshToken | None:
        return next(
            (replace(t) for t in self.datos.values() if t.sha256_token == sha256_token), None
        )

    def marcar_usado(self, token_id: int, ahora: datetime) -> bool:
        token = self.datos[token_id]
        if token.usado_en is not None:
            return False
        token.usado_en = ahora
        return True

    def revocar_familia(self, familia_id: uuid.UUID, ahora: datetime) -> None:
        for t in self.datos.values():
            if t.familia_id == familia_id and t.revocado_en is None:
                t.revocado_en = ahora

    def revocar_usuario(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        for t in self.datos.values():
            if t.usuario_id == usuario_id and t.revocado_en is None:
                t.revocado_en = ahora


class ApiKeysMemoria:
    def __init__(self) -> None:
        self.datos: dict[uuid.UUID, ApiKey] = {}

    def crear(self, clave: ApiKey) -> None:
        self.datos[clave.id] = replace(clave)

    def listar(self, usuario_id: uuid.UUID) -> list[ApiKey]:
        return [replace(k) for k in self.datos.values() if k.usuario_id == usuario_id]

    def por_hash(self, sha256_clave: str) -> ApiKey | None:
        return next(
            (replace(k) for k in self.datos.values() if k.sha256_clave == sha256_clave), None
        )

    def revocar(self, clave_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool:
        clave = self.datos.get(clave_id)
        if clave is None or clave.usuario_id != usuario_id or clave.revocada_en:
            return False
        clave.revocada_en = ahora
        return True

    def marcar_uso(self, clave_id: uuid.UUID, ahora: datetime) -> None:
        if clave_id in self.datos:
            self.datos[clave_id].ultimo_uso_en = ahora


class PlanesActivosMemoria:
    """Implementación mínima de `PlanActivoRepository` (las pruebas asignan planes a mano)."""

    def __init__(self) -> None:
        self.asignados: dict[uuid.UUID, PlanActivo] = {}

    def plan_activo(self, usuario_id: uuid.UUID, ahora: datetime) -> PlanActivo | None:
        return self.asignados.get(usuario_id)
