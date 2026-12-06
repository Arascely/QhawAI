"""Repositorios en memoria de M2/M3 (pruebas y desarrollo sin base de datos)."""

from __future__ import annotations

import copy
import json
import threading
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from typing import Any

from qhawai.aplicacion.puertos_negocio import EventoWebhook, TransicionPago
from qhawai.dominio.errores import Conflicto
from qhawai.dominio.suscripcion import EstadoPago, EstadoSuscripcion, Pago, Plan, Suscripcion


class PlanesMemoria:
    def __init__(self, planes: list[Plan]) -> None:
        self.datos = {p.codigo: p for p in planes}

    @classmethod
    def desde_seed(cls) -> PlanesMemoria:
        from qhawai.adaptadores.entrada.seed import ruta_seed

        crudos = json.loads(ruta_seed("planes.json").read_text(encoding="utf-8"))
        return cls([plan_desde_dict(i, p) for i, p in enumerate(crudos, start=1)])

    def listar(self) -> list[Plan]:
        return sorted(self.datos.values(), key=lambda p: p.precio_centimos)

    def por_codigo(self, codigo: str) -> Plan | None:
        return self.datos.get(codigo)

    def por_id(self, plan_id: int) -> Plan | None:
        return next((p for p in self.datos.values() if p.id == plan_id), None)


def plan_desde_dict(plan_id: int, p: Mapping[str, Any]) -> Plan:
    return Plan(
        plan_id, p["codigo"], p["nombre"], p["precio_centimos"], frozenset(p["roles_permitidos"]),
        frozenset(p["capacidades"]), p["limite_rpm"], p.get("max_zonas"), p.get("limite_diario_api"),
        p.get("moneda", "PEN"), p.get("periodo_dias", 30),
    )  # fmt: skip


class SuscripcionesMemoria:
    def __init__(self) -> None:
        self.datos: dict[uuid.UUID, Suscripcion] = {}

    def crear(self, suscripcion: Suscripcion) -> None:
        if any(
            s.usuario_id == suscripcion.usuario_id and s.estado is EstadoSuscripcion.PENDIENTE
            for s in self.datos.values()
        ):
            raise Conflicto(
                "ya tienes una suscripción pendiente de pago", tipo="pendiente-existente"
            )
        self.datos[suscripcion.id] = copy.copy(suscripcion)

    def por_id(self, suscripcion_id: uuid.UUID) -> Suscripcion | None:
        s = self.datos.get(suscripcion_id)
        return copy.copy(s) if s else None

    def actual(self, usuario_id: uuid.UUID) -> Suscripcion | None:
        propias = [s for s in self.datos.values() if s.usuario_id == usuario_id]
        for estado in (EstadoSuscripcion.ACTIVA, EstadoSuscripcion.PENDIENTE):
            encontrada = next((s for s in propias if s.estado is estado), None)
            if encontrada:
                return copy.copy(encontrada)
        return None

    def guardar(self, suscripcion: Suscripcion) -> None:
        if suscripcion.estado is EstadoSuscripcion.ACTIVA and any(
            s.usuario_id == suscripcion.usuario_id
            and s.id != suscripcion.id
            and s.estado is EstadoSuscripcion.ACTIVA
            for s in self.datos.values()
        ):
            raise Conflicto("el usuario ya tiene una suscripción activa")  # índice parcial único
        self.datos[suscripcion.id] = copy.copy(suscripcion)

    def listar(self, estado: str | None = None) -> list[Suscripcion]:
        return [
            copy.copy(s) for s in self.datos.values() if estado is None or s.estado.value == estado
        ]


class PagosMemoria:
    def __init__(self, suscripciones: SuscripcionesMemoria, planes: PlanesMemoria) -> None:
        self.datos: dict[uuid.UUID, Pago] = {}
        self.eventos: dict[tuple[str, str], dict[str, Any]] = {}
        self.suscripciones = suscripciones
        self.planes = planes
        self._lock = threading.Lock()

    def crear(self, pago: Pago) -> None:
        self.datos[pago.id] = replace(pago)

    def por_id(self, pago_id: uuid.UUID) -> Pago | None:
        p = self.datos.get(pago_id)
        return replace(p) if p else None

    def por_referencia(self, referencia: str) -> Pago | None:
        return next(
            (replace(p) for p in self.datos.values() if str(p.referencia_externa) == referencia),
            None,
        )

    def listar(self, usuario_id: uuid.UUID | None = None, estado: str | None = None) -> list[Pago]:
        return sorted(
            (replace(p) for p in self.datos.values()
             if (usuario_id is None or p.usuario_id == usuario_id) and (estado is None or p.estado.value == estado)),
            key=lambda p: p.creado_en, reverse=True,
        )  # fmt: skip

    def actualizar(self, pago: Pago) -> None:
        self.datos[pago.id] = replace(pago)

    def pendientes_antes_de(self, limite: datetime) -> list[Pago]:
        return [
            replace(p)
            for p in self.datos.values()
            if p.estado is EstadoPago.PENDIENTE and p.creado_en < limite
        ]

    def transicionar(self, pago_id: uuid.UUID, funcion: TransicionPago) -> Pago:
        with self._lock:  # equivalente a SELECT … FOR UPDATE
            pago = replace(self.datos[pago_id])
            suscripcion = self.suscripciones.por_id(pago.suscripcion_id)
            plan = self.planes.por_id(suscripcion.plan_id)  # type: ignore[union-attr]
            otras = funcion(pago, suscripcion, plan)  # type: ignore[arg-type]
            for s in otras:
                self.suscripciones.guardar(s)
            self.suscripciones.guardar(suscripcion)  # type: ignore[arg-type]
            self.datos[pago.id] = pago
            return replace(pago)

    def registrar_evento(self, evento: EventoWebhook) -> bool:
        clave = (evento.proveedor, evento.id_solicitud)
        with self._lock:
            if clave in self.eventos:
                return False
            self.eventos[clave] = {"evento": evento, "resultado": None}
            return True

    def cerrar_evento(
        self, proveedor: str, id_solicitud: str, resultado: str, error: str | None = None
    ) -> None:
        self.eventos[(proveedor, id_solicitud)].update(resultado=resultado, error=error)


class NotificacionesMemoria:
    def __init__(self) -> None:
        self.datos: dict[str, dict[str, Any]] = {}

    def registrar(self, usuario_id, canal, plantilla, clave, referencia, estado, error) -> bool:
        if clave in self.datos:
            return False
        self.datos[clave] = {
            "id": len(self.datos) + 1, "usuario_id": usuario_id, "canal": canal, "plantilla": plantilla,
            "referencia": dict(referencia), "estado": estado, "error": error, "creada_en": datetime.now().isoformat(),
        }  # fmt: skip
        return True

    def existe(self, clave: str) -> bool:
        return clave in self.datos

    def listar(
        self, usuario_id: uuid.UUID, limite: int, desplazamiento: int
    ) -> list[dict[str, Any]]:
        propias = [
            {k: v for k, v in n.items() if k != "usuario_id"}
            for n in self.datos.values()
            if n["usuario_id"] == usuario_id
        ]
        return list(reversed(propias))[desplazamiento : desplazamiento + limite]


class BloqueoMemoria:
    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}

    @contextmanager
    def intentar(self, nombre: str) -> Iterator[bool]:
        lock = self._locks.setdefault(nombre, threading.Lock())
        obtenido = lock.acquire(blocking=False)
        try:
            yield obtenido
        finally:
            if obtenido:
                lock.release()


class PlanesCompuestos:
    """PlanActivoRepository: primero asignaciones manuales (pruebas), luego suscripciones."""

    def __init__(self, *fuentes) -> None:
        self.fuentes = fuentes

    def plan_activo(self, usuario_id, ahora):
        for fuente in self.fuentes:
            plan = fuente.plan_activo(usuario_id, ahora)
            if plan:
                return plan
        return None
