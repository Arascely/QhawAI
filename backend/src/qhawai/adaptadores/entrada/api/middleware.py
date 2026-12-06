"""Middleware: request id, logs JSON, cabeceras de seguridad y Cache-Control por defecto."""

from __future__ import annotations

import json
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

log = logging.getLogger("qhawai.acceso")

CABECERAS_SEGURIDAD = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-site",
}


class MiddlewareBase(BaseHTTPMiddleware):
    def __init__(self, app, hsts: bool = False) -> None:
        super().__init__(app)
        self.hsts = hsts

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        inicio = time.perf_counter()
        respuesta = await call_next(request)
        duracion_ms = round((time.perf_counter() - inicio) * 1000, 1)
        respuesta.headers["X-Request-Id"] = request_id
        for nombre, valor in CABECERAS_SEGURIDAD.items():
            respuesta.headers.setdefault(nombre, valor)
        if self.hsts:
            respuesta.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        # Por defecto nada se cachea; las rutas públicas lo indican explícitamente (RNF-08).
        respuesta.headers.setdefault("Cache-Control", "private, no-store")
        # Nunca se registran cabeceras sensibles (Authorization, cookies, API keys) (SEG-13).
        log.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "metodo": request.method,
                    "ruta": request.url.path,
                    "estado": respuesta.status_code,
                    "duracion_ms": duracion_ms,
                }
            )
        )
        return respuesta
