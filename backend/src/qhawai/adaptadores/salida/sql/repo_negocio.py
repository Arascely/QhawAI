"""Repositorios SQL de planes, suscripciones, pagos, webhooks, notificaciones y bloqueos (M2, M3)."""

from __future__ import annotations

import uuid
import zlib
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from functools import cached_property
from typing import Any

from sqlalchemy import Connection, Engine, and_, delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from qhawai.adaptadores.salida.memoria_negocio import plan_desde_dict
from qhawai.adaptadores.salida.sql import tablas as t
from qhawai.aplicacion.puertos_negocio import EventoWebhook, TransicionPago
from qhawai.dominio.errores import Conflicto
from qhawai.dominio.suscripcion import EstadoPago, EstadoSuscripcion, Pago, Plan, Suscripcion


class PlanesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    @cached_property
    def _planes(self) -> list[Plan]:
        with self.motor.connect() as c:
            filas = c.execute(
                select(t.plan).where(t.plan.c.activo).order_by(t.plan.c.precio_centimos)
            ).all()
        return [plan_desde_dict(f.id, f._mapping) for f in filas]

    def listar(self) -> list[Plan]:
        return list(self._planes)

    def por_codigo(self, codigo: str) -> Plan | None:
        return next((p for p in self._planes if p.codigo == codigo), None)

    def por_id(self, plan_id: int) -> Plan | None:
        return next((p for p in self._planes if p.id == plan_id), None)


def _suscripcion(f, zonas: frozenset[str]) -> Suscripcion:
    return Suscripcion(
        f.id, f.usuario_id, f.plan_id, EstadoSuscripcion(f.estado), f.creada_en, zonas, f.inicio_en,
        f.fin_en, f.zonas_cambiadas_en, f.aviso_vencimiento_en, f.cancelada_en, f.motivo_cancelacion,
    )  # fmt: skip


def _valores_suscripcion(s: Suscripcion) -> dict[str, Any]:
    return {
        "usuario_id": s.usuario_id, "plan_id": s.plan_id, "estado": s.estado.value, "inicio_en": s.inicio_en,
        "fin_en": s.fin_en, "zonas_cambiadas_en": s.zonas_cambiadas_en,
        "aviso_vencimiento_en": s.aviso_vencimiento_en, "cancelada_en": s.cancelada_en,
        "motivo_cancelacion": s.motivo_cancelacion,
    }  # fmt: skip


class SuscripcionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def _zonas(self, c: Connection, ids: list[uuid.UUID]) -> dict[uuid.UUID, frozenset[str]]:
        if not ids:
            return {}
        z = t.zona_suscrita
        filas = c.execute(
            select(z.c.suscripcion_id, z.c.distrito_ubigeo).where(z.c.suscripcion_id.in_(ids))
        ).all()
        resultado: dict[uuid.UUID, set[str]] = {}
        for f in filas:
            resultado.setdefault(f.suscripcion_id, set()).add(f.distrito_ubigeo)
        return {k: frozenset(v) for k, v in resultado.items()}

    def _leer(self, c: Connection, condicion) -> list[Suscripcion]:
        filas = c.execute(select(t.suscripcion).where(condicion)).all()
        zonas = self._zonas(c, [f.id for f in filas])
        return [_suscripcion(f, zonas.get(f.id, frozenset())) for f in filas]

    def guardar_en(self, c: Connection, s: Suscripcion) -> None:
        try:
            c.execute(
                update(t.suscripcion).where(t.suscripcion.c.id == s.id)
                .values(**_valores_suscripcion(s), actualizada_en=func.now())
            )  # fmt: skip
        except IntegrityError as error:  # índice parcial: una sola activa por usuario
            raise Conflicto("el usuario ya tiene una suscripción activa") from error
        c.execute(delete(t.zona_suscrita).where(t.zona_suscrita.c.suscripcion_id == s.id))
        if s.zonas:
            c.execute(
                t.zona_suscrita.insert(),
                [{"suscripcion_id": s.id, "distrito_ubigeo": u} for u in s.zonas],
            )

    def crear(self, suscripcion: Suscripcion) -> None:
        try:
            with self.motor.begin() as c:
                c.execute(t.suscripcion.insert().values(id=suscripcion.id, creada_en=suscripcion.creada_en,
                                                         **_valores_suscripcion(suscripcion)))  # fmt: skip
                if suscripcion.zonas:
                    c.execute(t.zona_suscrita.insert(),
                              [{"suscripcion_id": suscripcion.id, "distrito_ubigeo": u} for u in suscripcion.zonas])  # fmt: skip
        except IntegrityError as error:
            raise Conflicto(
                "ya tienes una suscripción pendiente de pago", tipo="pendiente-existente"
            ) from error

    def por_id(self, suscripcion_id: uuid.UUID) -> Suscripcion | None:
        with self.motor.connect() as c:
            encontradas = self._leer(c, t.suscripcion.c.id == suscripcion_id)
        return encontradas[0] if encontradas else None

    def actual(self, usuario_id: uuid.UUID) -> Suscripcion | None:
        s = t.suscripcion
        with self.motor.connect() as c:
            propias = self._leer(
                c, and_(s.c.usuario_id == usuario_id, s.c.estado.in_(("activa", "pendiente")))
            )
        return next((x for x in propias if x.estado is EstadoSuscripcion.ACTIVA), None) or (
            propias[0] if propias else None
        )

    def guardar(self, suscripcion: Suscripcion) -> None:
        with self.motor.begin() as c:
            self.guardar_en(c, suscripcion)

    def listar(self, estado: str | None = None) -> list[Suscripcion]:
        with self.motor.connect() as c:
            return self._leer(c, t.suscripcion.c.estado == estado if estado else text("true"))


def _pago(f) -> Pago:
    return Pago(
        f.id, f.suscripcion_id, f.usuario_id, f.proveedor, f.referencia_externa, f.monto_centimos, f.creado_en,
        f.moneda, EstadoPago(f.estado), f.id_preferencia, f.id_pago_proveedor, f.detalle_estado,
        f.aplicado_en, f.actualizado_en,
    )  # fmt: skip


class PagosSQL:
    def __init__(self, motor: Engine, suscripciones: SuscripcionesSQL, planes: PlanesSQL) -> None:
        self.motor = motor
        self.suscripciones = suscripciones
        self.planes = planes

    def crear(self, pago: Pago) -> None:
        with self.motor.begin() as c:
            c.execute(t.pago.insert().values(
                id=pago.id, suscripcion_id=pago.suscripcion_id, usuario_id=pago.usuario_id,
                proveedor=pago.proveedor, referencia_externa=pago.referencia_externa,
                id_preferencia=pago.id_preferencia, monto_centimos=pago.monto_centimos, moneda=pago.moneda,
                estado=pago.estado.value, creado_en=pago.creado_en,
            ))  # fmt: skip

    def _uno(self, condicion) -> Pago | None:
        with self.motor.connect() as c:
            f = c.execute(select(t.pago).where(condicion)).first()
        return _pago(f) if f else None

    def por_id(self, pago_id: uuid.UUID) -> Pago | None:
        return self._uno(t.pago.c.id == pago_id)

    def por_referencia(self, referencia: str) -> Pago | None:
        try:
            ref = uuid.UUID(referencia)
        except ValueError:
            return None
        return self._uno(t.pago.c.referencia_externa == ref)

    def listar(self, usuario_id: uuid.UUID | None = None, estado: str | None = None) -> list[Pago]:
        p = t.pago
        consulta = select(p).order_by(p.c.creado_en.desc())
        if usuario_id:
            consulta = consulta.where(p.c.usuario_id == usuario_id)
        if estado:
            consulta = consulta.where(p.c.estado == estado)
        with self.motor.connect() as c:
            return [_pago(f) for f in c.execute(consulta).all()]

    def _guardar_en(self, c: Connection, pago: Pago) -> None:
        c.execute(update(t.pago).where(t.pago.c.id == pago.id).values(
            estado=pago.estado.value, detalle_estado=pago.detalle_estado, id_pago_proveedor=pago.id_pago_proveedor,
            aplicado_en=pago.aplicado_en, actualizado_en=func.now(),
        ))  # fmt: skip

    def actualizar(self, pago: Pago) -> None:
        with self.motor.begin() as c:
            self._guardar_en(c, pago)

    def pendientes_antes_de(self, limite: datetime) -> list[Pago]:
        p = t.pago
        with self.motor.connect() as c:
            filas = c.execute(
                select(p).where(and_(p.c.estado == "pendiente", p.c.creado_en < limite))
            ).all()
        return [_pago(f) for f in filas]

    def transicionar(self, pago_id: uuid.UUID, funcion: TransicionPago) -> Pago:
        with self.motor.begin() as c:
            # Bloqueo de filas: dos webhooks simultáneos del mismo pago se serializan (M3 §3).
            pago = _pago(
                c.execute(select(t.pago).where(t.pago.c.id == pago_id).with_for_update()).one()
            )
            fila = c.execute(
                select(t.suscripcion)
                .where(t.suscripcion.c.id == pago.suscripcion_id)
                .with_for_update()
            ).one()
            suscripcion = _suscripcion(
                fila, self.suscripciones._zonas(c, [fila.id]).get(fila.id, frozenset())
            )
            plan = self.planes.por_id(suscripcion.plan_id)
            otras = funcion(pago, suscripcion, plan)  # type: ignore[arg-type]
            for s in otras:  # primero las que se cancelan (índice único de activas)
                self.suscripciones.guardar_en(c, s)
            self.suscripciones.guardar_en(c, suscripcion)
            self._guardar_en(c, pago)
        return pago

    def registrar_evento(self, evento: EventoWebhook) -> bool:
        stmt = insert(t.evento_webhook).values(
            proveedor=evento.proveedor, id_solicitud=evento.id_solicitud, tipo=evento.tipo,
            id_recurso=evento.id_recurso, firma_valida=evento.firma_valida, sha256_cuerpo=evento.sha256_cuerpo,
            cuerpo=dict(evento.cuerpo) if isinstance(evento.cuerpo, Mapping) else None,
        ).on_conflict_do_nothing(index_elements=["proveedor", "id_solicitud"]).returning(t.evento_webhook.c.id)  # fmt: skip
        # RETURNING y no rowcount: con RETURNING implícito psycopg informa rowcount = -1.
        with self.motor.begin() as c:
            return c.execute(stmt).first() is not None

    def cerrar_evento(
        self, proveedor: str, id_solicitud: str, resultado: str, error: str | None = None
    ) -> None:
        e = t.evento_webhook
        with self.motor.begin() as c:
            c.execute(update(e).where(and_(e.c.proveedor == proveedor, e.c.id_solicitud == id_solicitud))
                      .values(resultado=resultado, error=(error or "")[:200] or None, procesado_en=func.now()))  # fmt: skip


class NotificacionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def registrar(self, usuario_id, canal, plantilla, clave, referencia, estado, error) -> bool:
        stmt = insert(t.notificacion).values(
            usuario_id=usuario_id, canal=canal, plantilla=plantilla, clave_idempotencia=clave,
            referencia=dict(referencia), estado=estado, error=error,
        ).on_conflict_do_nothing(index_elements=["clave_idempotencia"]).returning(t.notificacion.c.id)  # fmt: skip
        with self.motor.begin() as c:
            return c.execute(stmt).first() is not None

    def existe(self, clave: str) -> bool:
        with self.motor.connect() as c:
            return (
                c.execute(
                    select(t.notificacion.c.id).where(t.notificacion.c.clave_idempotencia == clave)
                ).first()
                is not None
            )

    def listar(
        self, usuario_id: uuid.UUID, limite: int, desplazamiento: int
    ) -> list[dict[str, Any]]:
        n = t.notificacion
        with self.motor.connect() as c:
            filas = c.execute(
                select(n.c.id, n.c.canal, n.c.plantilla, n.c.referencia, n.c.estado, n.c.error, n.c.creada_en)
                .where(n.c.usuario_id == usuario_id).order_by(n.c.creada_en.desc()).limit(limite).offset(desplazamiento)
            ).all()  # fmt: skip
        return [dict(f._mapping) for f in filas]


class BloqueoPostgres:
    """Advisory lock de sesión: evita que dos réplicas del worker ejecuten el mismo job."""

    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    @contextmanager
    def intentar(self, nombre: str) -> Iterator[bool]:
        clave = zlib.crc32(f"qhawai:{nombre}".encode())
        with self.motor.connect() as c:
            obtenido = bool(
                c.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": clave}).scalar()
            )
            try:
                yield obtenido
            finally:
                if obtenido:
                    c.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": clave})
                c.commit()
