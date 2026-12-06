"""Resolución de la IP real del cliente detrás de proxies de confianza (SEG-36)."""

from __future__ import annotations

import ipaddress

from starlette.requests import Request


def _redes(texto: str) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    return [ipaddress.ip_network(p.strip(), strict=False) for p in texto.split(",") if p.strip()]


def ip_cliente(request: Request, proxies_confiables: str) -> str:
    directa = request.client.host if request.client else "0.0.0.0"  # noqa: S104
    redes = _redes(proxies_confiables)
    try:
        confiable = any(ipaddress.ip_address(directa) in red for red in redes)
    except ValueError:
        confiable = False
    if not confiable:
        return directa
    cabecera = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "")
    return cabecera.split(",")[0].strip() or directa
