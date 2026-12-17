"""Cloudflare Turnstile: valida en el servidor el token que el widget entregó al navegador (SEG-40).

El token es de un solo uso y vence a los 300 s; solo Cloudflare puede comprobarlo (siteverify).
"""

from __future__ import annotations

import logging

import httpx

from qhawai.dominio.errores import ServicioNoDisponible

URL_SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
log = logging.getLogger(__name__)


class VerificadorTurnstile:
    def __init__(self, secreto: str, timeout_s: float = 5.0, url: str = URL_SITEVERIFY) -> None:
        self._secreto = secreto
        self._url = url
        self._http = httpx.Client(timeout=timeout_s)

    def verificar(self, token: str, ip: str) -> bool:
        datos = {"secret": self._secreto, "response": token}
        if ip:
            datos["remoteip"] = ip
        try:
            respuesta = self._http.post(self._url, data=datos)
            respuesta.raise_for_status()
            cuerpo = respuesta.json()
        except (httpx.HTTPError, ValueError) as error:
            # Falla cerrada: sin respuesta de Cloudflare no se deja pasar a nadie.
            raise ServicioNoDisponible("no se pudo validar la verificación anti-bots") from error
        if not cuerpo.get("success"):
            log.info("Turnstile rechazó el token: %s", cuerpo.get("error-codes"))
            return False
        return True
