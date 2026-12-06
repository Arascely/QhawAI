"""Aplicación FastAPI de QhawAI."""

from __future__ import annotations

import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from qhawai.adaptadores.entrada.api.dependencias import contenedor as dep_contenedor
from qhawai.adaptadores.entrada.api.dependencias import publica
from qhawai.adaptadores.entrada.api.errores import registrar_manejadores
from qhawai.adaptadores.entrada.api.middleware import MiddlewareBase
from qhawai.config import Configuracion, obtener_configuracion
from qhawai.contenedor import Contenedor, crear_contenedor


def crear_app(contenedor: Contenedor | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config: Configuracion = contenedor.config if contenedor else obtener_configuracion()
    contenedor = contenedor or crear_contenedor(config)

    app = FastAPI(
        title="QhawAI API",
        version="0.3.0",
        summary="Monitoreo y predicción de sequía (SPI-3) para Ayacucho.",
        docs_url="/docs",
        redoc_url=None,
    )
    app.state.contenedor = contenedor

    app.add_middleware(MiddlewareBase, hsts=config.entorno == "prod")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.lista_cors,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-API-Key",
            "X-Requested-With",
            "If-None-Match",
        ],
        expose_headers=[
            "ETag",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
            "X-Request-Id",
        ],
    )

    @app.middleware("http")
    async def cabeceras_limite(request: Request, call_next):
        respuesta = await call_next(request)
        limite = getattr(request.state, "limite", None)
        if limite is not None:
            respuesta.headers["RateLimit-Limit"] = str(limite.limite)
            respuesta.headers["RateLimit-Remaining"] = str(limite.restante)
            respuesta.headers["RateLimit-Reset"] = str(limite.reinicio_s)
        return respuesta

    registrar_manejadores(app)

    from qhawai.adaptadores.entrada.api.rutas import registrar_rutas

    registrar_rutas(app)

    @app.get("/health", tags=["salud"], dependencies=[Depends(publica)])
    def salud() -> dict:
        return {"estado": "ok"}

    @app.get("/health/ready", tags=["salud"], dependencies=[Depends(publica)])
    def listo(c: Contenedor = Depends(dep_contenedor)) -> JSONResponse:
        dependencias = c.verificar_dependencias() if hasattr(c, "verificar_dependencias") else {}
        estado = (
            "caido"
            if dependencias.get("postgres") == "caido"
            else ("degradado" if any(v != "ok" for v in dependencias.values()) else "ok")
        )
        return JSONResponse(
            {"estado": estado, "dependencias": dependencias},
            status_code=503 if estado == "caido" else 200,
        )

    return app
