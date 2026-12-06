"""Repositorios SQL de usuarios, sesiones, API keys y plan activo (M1)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Engine, and_, func, select, update

from qhawai.adaptadores.salida.sql import tablas as t
from qhawai.dominio.entidades import ApiKey, PlanActivo, RefreshToken, Usuario
from qhawai.dominio.permisos import Rol


def _usuario(fila) -> Usuario:
    return Usuario(
        id=fila.id,
        email=fila.email,
        hash_password=fila.hash_password,
        rol=Rol(fila.rol),
        nombre=fila.nombre,
        telefono_e164=fila.telefono_e164,
        canal_alertas=fila.canal_alertas,
        email_verificado_en=fila.email_verificado_en,
        activo=fila.activo,
        creado_en=fila.creado_en,
    )


class UsuariosSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def por_email(self, email: str) -> Usuario | None:
        with self.motor.connect() as c:
            fila = c.execute(select(t.usuario).where(t.usuario.c.email == email)).first()
        return _usuario(fila) if fila else None

    def por_id(self, usuario_id: uuid.UUID) -> Usuario | None:
        with self.motor.connect() as c:
            fila = c.execute(select(t.usuario).where(t.usuario.c.id == usuario_id)).first()
        return _usuario(fila) if fila else None

    def crear(self, usuario: Usuario) -> Usuario:
        with self.motor.begin() as c:
            c.execute(
                t.usuario.insert().values(
                    id=usuario.id,
                    email=usuario.email,
                    hash_password=usuario.hash_password,
                    rol=usuario.rol.value,
                    nombre=usuario.nombre,
                    telefono_e164=usuario.telefono_e164,
                    canal_alertas=usuario.canal_alertas,
                    email_verificado_en=usuario.email_verificado_en,
                )
            )
        return usuario

    def actualizar(self, usuario: Usuario) -> None:
        with self.motor.begin() as c:
            c.execute(
                update(t.usuario)
                .where(t.usuario.c.id == usuario.id)
                .values(
                    hash_password=usuario.hash_password,
                    nombre=usuario.nombre,
                    telefono_e164=usuario.telefono_e164,
                    canal_alertas=usuario.canal_alertas,
                    email_verificado_en=usuario.email_verificado_en,
                    activo=usuario.activo,
                )
            )

    def registrar_login(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        with self.motor.begin() as c:
            c.execute(
                update(t.usuario).where(t.usuario.c.id == usuario_id).values(ultimo_login_en=ahora)
            )


class VerificacionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def crear(self, usuario_id: uuid.UUID, sha256_token: str, expira_en: datetime) -> None:
        with self.motor.begin() as c:
            c.execute(
                t.verificacion_email.insert().values(
                    usuario_id=usuario_id, sha256_token=sha256_token, expira_en=expira_en
                )
            )

    def consumir(self, sha256_token: str, ahora: datetime) -> uuid.UUID | None:
        v = t.verificacion_email
        with self.motor.begin() as c:
            return c.execute(
                update(v)
                .where(
                    and_(
                        v.c.sha256_token == sha256_token,
                        v.c.usado_en.is_(None),
                        v.c.expira_en > ahora,
                    )
                )
                .values(usado_en=ahora)
                .returning(v.c.usuario_id)
            ).scalar_one_or_none()


class RefreshSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def crear(self, token: RefreshToken) -> None:
        with self.motor.begin() as c:
            c.execute(
                t.refresh_token.insert().values(
                    usuario_id=token.usuario_id,
                    familia_id=token.familia_id,
                    sha256_token=token.sha256_token,
                    emitido_en=token.emitido_en,
                    expira_en=token.expira_en,
                )
            )

    def por_hash(self, sha256_token: str) -> RefreshToken | None:
        r = t.refresh_token
        with self.motor.connect() as c:
            f = c.execute(select(r).where(r.c.sha256_token == sha256_token)).first()
        if not f:
            return None
        return RefreshToken(
            f.id,
            f.usuario_id,
            f.familia_id,
            f.sha256_token,
            f.emitido_en,
            f.expira_en,
            f.usado_en,
            f.revocado_en,
        )

    def marcar_usado(self, token_id: int, ahora: datetime) -> bool:
        r = t.refresh_token
        with self.motor.begin() as c:
            # Atómico: si dos solicitudes compiten con el mismo token, solo una gana.
            filas = c.execute(
                update(r)
                .where(and_(r.c.id == token_id, r.c.usado_en.is_(None)))
                .values(usado_en=ahora)
            ).rowcount
        return filas == 1

    def revocar_familia(self, familia_id: uuid.UUID, ahora: datetime) -> None:
        r = t.refresh_token
        with self.motor.begin() as c:
            c.execute(
                update(r)
                .where(and_(r.c.familia_id == familia_id, r.c.revocado_en.is_(None)))
                .values(revocado_en=ahora)
            )

    def revocar_usuario(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        r = t.refresh_token
        with self.motor.begin() as c:
            c.execute(
                update(r)
                .where(and_(r.c.usuario_id == usuario_id, r.c.revocado_en.is_(None)))
                .values(revocado_en=ahora)
            )


def _api_key(f) -> ApiKey:
    return ApiKey(
        f.id,
        f.usuario_id,
        f.nombre,
        f.prefijo,
        f.sha256_clave,
        f.creada_en,
        f.ultimo_uso_en,
        f.expira_en,
        f.revocada_en,
    )


class ApiKeysSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def crear(self, clave: ApiKey) -> None:
        with self.motor.begin() as c:
            c.execute(
                t.api_key.insert().values(
                    id=clave.id,
                    usuario_id=clave.usuario_id,
                    nombre=clave.nombre,
                    prefijo=clave.prefijo,
                    sha256_clave=clave.sha256_clave,
                    creada_en=clave.creada_en,
                    expira_en=clave.expira_en,
                )
            )

    def listar(self, usuario_id: uuid.UUID) -> list[ApiKey]:
        with self.motor.connect() as c:
            filas = c.execute(
                select(t.api_key)
                .where(t.api_key.c.usuario_id == usuario_id)
                .order_by(t.api_key.c.creada_en.desc())
            ).all()
        return [_api_key(f) for f in filas]

    def por_hash(self, sha256_clave: str) -> ApiKey | None:
        with self.motor.connect() as c:
            f = c.execute(select(t.api_key).where(t.api_key.c.sha256_clave == sha256_clave)).first()
        return _api_key(f) if f else None

    def revocar(self, clave_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool:
        k = t.api_key
        with self.motor.begin() as c:
            return (
                c.execute(
                    update(k)
                    .where(
                        and_(
                            k.c.id == clave_id,
                            k.c.usuario_id == usuario_id,
                            k.c.revocada_en.is_(None),
                        )
                    )
                    .values(revocada_en=ahora)
                ).rowcount
                == 1
            )

    def marcar_uso(self, clave_id: uuid.UUID, ahora: datetime) -> None:
        with self.motor.begin() as c:
            c.execute(
                update(t.api_key).where(t.api_key.c.id == clave_id).values(ultimo_uso_en=ahora)
            )


class PlanActivoSQL:
    """Plan vigente = suscripción `activa` con `fin_en > ahora` (M2)."""

    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def plan_activo(self, usuario_id: uuid.UUID, ahora: datetime) -> PlanActivo | None:
        s, p, z = t.suscripcion, t.plan, t.zona_suscrita
        consulta = (
            select(
                p.c.codigo,
                p.c.capacidades,
                p.c.limite_rpm,
                p.c.limite_diario_api,
                func.array_remove(func.array_agg(z.c.distrito_ubigeo), None).label("zonas"),
            )
            .select_from(
                s.join(p, p.c.id == s.c.plan_id).outerjoin(z, z.c.suscripcion_id == s.c.id)
            )
            .where(and_(s.c.usuario_id == usuario_id, s.c.estado == "activa", s.c.fin_en > ahora))
            .group_by(p.c.codigo, p.c.capacidades, p.c.limite_rpm, p.c.limite_diario_api)
        )
        with self.motor.connect() as c:
            f = c.execute(consulta).first()
        if not f:
            return None
        return PlanActivo(
            codigo=f.codigo,
            capacidades=frozenset(f.capacidades),
            zonas=frozenset(f.zonas or []),
            limite_rpm=f.limite_rpm,
            limite_diario_api=f.limite_diario_api,
        )
