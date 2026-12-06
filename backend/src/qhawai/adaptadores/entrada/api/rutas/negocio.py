"""Rutas de planes, suscripciones, pagos, webhooks y métricas de negocio (M2, M3)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from qhawai_features.mes import Mes

from qhawai.adaptadores.entrada.api.cache_http import PUBLICO_CATALOGO, respuesta_json
from qhawai.adaptadores.entrada.api.dependencias import (
    contenedor,
    publica,
    publica_webhook,
    requiere,
)
from qhawai.contenedor import Contenedor
from qhawai.dominio.errores import NoEncontrado
from qhawai.dominio.permisos import Principal, Scope
from qhawai.dominio.suscripcion import Pago, Plan, Suscripcion

router = APIRouter()
UBIGEO = r"^05[0-9]{4}$"
MesQuery = Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


class SolicitudSuscripcion(BaseModel):
    plan: Literal["agri_basico", "agri_pro", "empresa"]
    zonas: list[Annotated[str, Field(pattern=UBIGEO)]] = Field(default_factory=list, max_length=200)


class CambioZonas(BaseModel):
    zonas: list[Annotated[str, Field(pattern=UBIGEO)]] = Field(min_length=1, max_length=200)


def _plan(p: Plan) -> dict:
    return {
        "codigo": p.codigo, "nombre": p.nombre, "precio_centimos": p.precio_centimos, "moneda": p.moneda,
        "periodo_dias": p.periodo_dias, "roles_permitidos": sorted(p.roles_permitidos),
        "max_zonas": p.max_zonas, "capacidades": sorted(p.capacidades), "limite_rpm": p.limite_rpm,
        "limite_diario_api": p.limite_diario_api,
    }  # fmt: skip


def _suscripcion(s: Suscripcion, plan: Plan | None) -> dict:
    return {
        "id": s.id, "plan": plan.codigo if plan else None, "estado": s.estado.value, "inicio_en": s.inicio_en,
        "fin_en": s.fin_en, "zonas": sorted(s.zonas), "creada_en": s.creada_en,
        "puede_cambiar_zonas": bool(plan) and s.puede_cambiar_zonas(plan.periodo_dias),
    }  # fmt: skip


def _pago(p: Pago) -> dict:
    return {
        "id": p.id, "suscripcion_id": p.suscripcion_id, "proveedor": p.proveedor, "monto_centimos": p.monto_centimos,
        "moneda": p.moneda, "estado": p.estado.value, "detalle_estado": p.detalle_estado,
        "creado_en": p.creado_en, "actualizado_en": p.actualizado_en,
    }  # fmt: skip


def _checkout(c: Contenedor, checkout) -> dict:
    plan = c.planes.por_id(checkout.suscripcion.plan_id)
    return {"suscripcion": _suscripcion(checkout.suscripcion, plan), "pago_id": checkout.pago.id,
            "checkout_url": checkout.checkout_url}  # fmt: skip


def _avisar_permisos(respuesta: Response) -> None:
    # El cliente debe refrescar el token para ver los nuevos permisos (ADR-12).
    respuesta.headers["X-Permisos-Cambiaron"] = "1"


# ── Planes ──
@router.get("/planes", tags=["planes"], dependencies=[Depends(publica)])
def listar_planes(request: Request, c: Contenedor = Depends(contenedor)) -> Response:
    return respuesta_json(
        request, [_plan(p) for p in c.suscripciones.listar_planes()], PUBLICO_CATALOGO
    )


# ── Suscripciones ──
@router.post("/suscripciones", status_code=201, tags=["suscripciones"])
def crear_suscripcion(
    datos: SolicitudSuscripcion,
    principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    return _checkout(c, c.suscripciones.crear(principal.usuario_id, datos.plan, datos.zonas))


@router.get("/cuenta/suscripcion", tags=["cuenta"])
def mi_suscripcion(
    principal: Principal = Depends(requiere(Scope.CUENTA)), c: Contenedor = Depends(contenedor)
) -> dict | None:
    actual = c.suscripciones.actual(principal.usuario_id)
    return _suscripcion(*actual) if actual else None


@router.post("/suscripciones/{suscripcion_id}/renovar", status_code=201, tags=["suscripciones"])
def renovar(
    suscripcion_id: uuid.UUID,
    principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    return _checkout(c, c.suscripciones.renovar(principal.usuario_id, suscripcion_id))


@router.put("/suscripciones/{suscripcion_id}/zonas", tags=["suscripciones"])
def cambiar_zonas(
    suscripcion_id: uuid.UUID,
    datos: CambioZonas,
    respuesta: Response,
    principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    s = c.suscripciones.cambiar_zonas(principal.usuario_id, suscripcion_id, datos.zonas)
    _avisar_permisos(respuesta)
    return _suscripcion(s, c.planes.por_id(s.plan_id))


@router.post("/suscripciones/{suscripcion_id}/cancelar", tags=["suscripciones"])
def cancelar(
    suscripcion_id: uuid.UUID,
    principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    s = c.suscripciones.cancelar(principal.usuario_id, suscripcion_id)
    return _suscripcion(s, c.planes.por_id(s.plan_id))


# ── Pagos y notificaciones del usuario ──
@router.get("/cuenta/pagos", tags=["pagos"])
def mis_pagos(
    principal: Principal = Depends(requiere(Scope.CUENTA)), c: Contenedor = Depends(contenedor)
) -> list[dict]:
    return [_pago(p) for p in c.repo_pagos.listar(usuario_id=principal.usuario_id)]


@router.get("/cuenta/pagos/{pago_id}", tags=["pagos"])
def mi_pago(
    pago_id: uuid.UUID, respuesta: Response, principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> dict:  # fmt: skip
    pago = c.repo_pagos.por_id(pago_id)
    if pago is None or pago.usuario_id != principal.usuario_id:
        raise NoEncontrado("pago inexistente")
    if pago.aplicado_en:
        _avisar_permisos(respuesta)
    return _pago(pago)


@router.get("/cuenta/notificaciones", tags=["cuenta"])
def mis_notificaciones(
    pagina: Annotated[int, Query(ge=1)] = 1,
    principal: Principal = Depends(requiere(Scope.ALERTAS)),
    c: Contenedor = Depends(contenedor),
) -> list[dict]:
    return c.notificaciones.listar(principal.usuario_id, 50, (pagina - 1) * 50)


# ── Webhooks (firma HMAC-SHA256, M3) ──
@router.post("/webhooks/{proveedor}", tags=["pagos"], dependencies=[Depends(publica_webhook)])
async def webhook(
    request: Request,
    proveedor: Annotated[str, Path(pattern=r"^(mercadopago|fake)$")],
    c: Contenedor = Depends(contenedor),
) -> JSONResponse:
    if proveedor == "fake" and not c.config.es_dev:
        raise NoEncontrado("no disponible")
    cuerpo = await request.body()
    data_id = request.query_params.get("data.id") or request.query_params.get("id") or ""
    tipo = request.query_params.get("type") or request.query_params.get("topic")
    cabeceras = {k.lower(): v for k, v in request.headers.items()}
    resultado = c.pagos.procesar_webhook(proveedor, cabeceras, data_id, tipo, cuerpo)
    return JSONResponse({"resultado": resultado}, headers={"Cache-Control": "private, no-store"})


# ── Simulación (solo ENTORNO dev/test, M3 §4) ──
@router.post(
    "/dev/pagos/{pago_id}/{resultado}",
    status_code=202,
    tags=["dev"],
    dependencies=[Depends(publica)],
)
def simular_pago(
    pago_id: uuid.UUID,
    resultado: Literal["aprobar", "rechazar", "reembolsar"],
    c: Contenedor = Depends(contenedor),
) -> dict:
    if not c.config.es_dev or "fake" not in c.proveedores_pago:
        raise NoEncontrado("no disponible")
    pago = c.repo_pagos.por_id(pago_id)
    if pago is None or pago.proveedor != "fake":
        raise NoEncontrado("pago inexistente")
    cabeceras, data_id, cuerpo = c.proveedores_pago["fake"].simular(
        pago, resultado, c.reloj.ahora()
    )
    return {"webhook": c.pagos.procesar_webhook("fake", cabeceras, data_id, "payment", cuerpo)}


# ── Owner ──
@router.get("/admin/suscripciones", tags=["admin"])
def listar_suscripciones(
    estado: Literal["pendiente", "activa", "vencida", "cancelada"] | None = None,
    _: Principal = Depends(requiere(Scope.NEGOCIO)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    items = []
    for s in c.suscripciones.suscripciones.listar(estado):
        usuario = c.auth.usuarios.por_id(s.usuario_id)
        from qhawai.adaptadores.salida.transversales import enmascarar

        items.append({**_suscripcion(s, c.planes.por_id(s.plan_id)),
                      "usuario_email_enmascarado": enmascarar(usuario.email) if usuario else None})  # fmt: skip
    return {"items": items, "total": len(items), "pagina": 1}


@router.get("/admin/pagos", tags=["admin"])
def listar_pagos(
    estado: Literal["pendiente", "aprobado", "rechazado", "cancelado", "reembolsado"] | None = None,
    _: Principal = Depends(requiere(Scope.NEGOCIO)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    items = [_pago(p) for p in c.repo_pagos.listar(estado=estado)]
    return {"items": items, "total": len(items), "pagina": 1}


@router.get("/admin/negocio/metricas", tags=["admin"])
def metricas_negocio(
    desde: MesQuery = None,
    hasta: MesQuery = None,
    _: Principal = Depends(requiere(Scope.NEGOCIO)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    fin = Mes.parse(hasta) if hasta else Mes.de_fecha(c.reloj.ahora().date())
    inicio = Mes.parse(desde) if desde else fin.anterior(5)
    return c.suscripciones.metricas_negocio(inicio, fin, c.repo_pagos.listar())


__all__ = ["date", "router"]
