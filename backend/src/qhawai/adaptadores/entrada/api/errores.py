"""Traducción de errores a `application/problem+json` (RFC 9457)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from qhawai.dominio.errores import DemasiadasSolicitudes, ErrorDominio, NoAutenticado

log = logging.getLogger("qhawai.api")

TIPO_CONTENIDO = "application/problem+json"
SIN_CACHE = {"Cache-Control": "private, no-store"}


def problema(
    estado: int, titulo: str, tipo: str, detalle: str = "", **extra: object
) -> JSONResponse:
    cuerpo = {"type": f"/errores/{tipo}", "title": titulo, "status": estado}
    if detalle:
        cuerpo["detail"] = detalle
    cuerpo.update({k: v for k, v in extra.items() if v is not None})
    return JSONResponse(
        cuerpo, status_code=estado, media_type=TIPO_CONTENIDO, headers=dict(SIN_CACHE)
    )


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(ErrorDominio)
    async def _dominio(_: Request, error: ErrorDominio) -> JSONResponse:
        respuesta = problema(
            error.estado_http,
            error.mensaje,
            error.extra.get("tipo") or error.codigo,
            error.mensaje,
            **{k: v for k, v in error.extra.items() if k not in ("tipo", "reintentar_en")},
        )
        if isinstance(error, DemasiadasSolicitudes):
            respuesta.headers["Retry-After"] = str(error.reintentar_en)
        if isinstance(error, NoAutenticado):
            respuesta.headers["WWW-Authenticate"] = "Bearer"
        return respuesta

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        errores = [
            {"campo": ".".join(str(p) for p in e["loc"][1:]), "mensaje": e["msg"]}
            for e in error.errors()
        ]
        return problema(422, "Datos inválidos", "validacion", errores=errores)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        return problema(error.status_code, str(error.detail), f"http-{error.status_code}")

    @app.exception_handler(Exception)
    async def _inesperado(request: Request, error: Exception) -> JSONResponse:
        log.exception("error no controlado en %s", request.url.path)
        return problema(500, "Error interno", "interno")
