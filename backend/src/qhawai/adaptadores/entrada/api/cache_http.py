"""Respuestas cacheables: Cache-Control público, ETag (SHA-256 del cuerpo) y 304."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

PUBLICO_DATOS = "public, max-age=60, s-maxage=300, stale-while-revalidate=600"
PUBLICO_MAPA = "public, max-age=300, s-maxage=3600, stale-while-revalidate=600"
PUBLICO_CATALOGO = "public, max-age=3600, s-maxage=86400"
PRIVADO = "private, no-store"


def serializar(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str)


def respuesta_json(
    request: Request,
    cuerpo: str | Any,
    cache_control: str = PRIVADO,
    media_type: str = "application/json",
) -> Response:
    texto = cuerpo if isinstance(cuerpo, str) else serializar(cuerpo)
    cabeceras = {"Cache-Control": cache_control}
    if cache_control != PRIVADO:
        etag = f'W/"{hashlib.sha256(texto.encode()).hexdigest()}"'
        cabeceras["ETag"] = etag
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=cabeceras)
    return Response(texto, media_type=media_type, headers=cabeceras)
