"""Adaptadores transversales: reloj, GCRA (en memoria), caché en memoria y notificaciones."""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from qhawai.aplicacion.puertos import Mensaje, ResultadoLimite

log = logging.getLogger("qhawai.notificaciones")


class RelojSistema:
    def ahora(self) -> datetime:
        return datetime.now(UTC)


class RelojFijo:
    """Reloj controlable para pruebas."""

    def __init__(self, inicio: datetime | None = None) -> None:
        self._ahora = inicio or datetime(2026, 4, 15, 12, 0, tzinfo=UTC)

    def ahora(self) -> datetime:
        return self._ahora

    def avanzar(self, **delta: float) -> None:
        self._ahora += timedelta(**delta)


def gcra(
    tat_previo: float | None, ahora: float, limite: int, periodo_s: float
) -> tuple[ResultadoLimite, float | None]:
    """Generic Cell Rate Algorithm. Devuelve (resultado, nuevo_tat o None si se rechaza)."""
    intervalo = periodo_s / limite
    tat = max(tat_previo or ahora, ahora)
    nuevo_tat = tat + intervalo
    permitido_desde = nuevo_tat - periodo_s
    if ahora < permitido_desde:
        espera = math.ceil(permitido_desde - ahora)
        restante = 0
        return ResultadoLimite(False, limite, restante, max(espera, 1)), None
    restante = max(0, math.floor((periodo_s - (nuevo_tat - ahora)) / intervalo))
    reinicio = math.ceil(nuevo_tat - ahora)
    return ResultadoLimite(True, limite, restante, reinicio), nuevo_tat


class LimitadorMemoria:
    def __init__(self, reloj_monotonico=time.monotonic) -> None:
        self._tats: dict[str, float] = {}
        self._lock = threading.Lock()
        self._reloj = reloj_monotonico

    def consumir(self, clave: str, limite: int, periodo_s: int) -> ResultadoLimite:
        with self._lock:
            resultado, nuevo = gcra(self._tats.get(clave), self._reloj(), limite, periodo_s)
            if nuevo is not None:
                self._tats[clave] = nuevo
            return resultado


class CacheMemoria:
    def __init__(self) -> None:
        self._datos: dict[str, tuple[str, float]] = {}

    def obtener(self, clave: str) -> str | None:
        valor = self._datos.get(clave)
        if valor is None or valor[1] < time.monotonic():
            return None
        return valor[0]

    def guardar(self, clave: str, valor: str, ttl_s: int) -> None:
        self._datos[clave] = (valor, time.monotonic() + ttl_s)

    def invalidar_prefijo(self, prefijo: str) -> int:
        claves = [c for c in self._datos if c.startswith(prefijo)]
        for c in claves:
            del self._datos[c]
        return len(claves)


class CacheNula:
    """Caché deshabilitada (usada cuando Redis no está configurado)."""

    def obtener(self, clave: str) -> str | None:
        return None

    def guardar(self, clave: str, valor: str, ttl_s: int) -> None:
        return None

    def invalidar_prefijo(self, prefijo: str) -> int:
        return 0


def enmascarar(destino: str) -> str:
    """+51987654321 → +51******321 ; ana@dominio.pe → a***@dominio.pe"""
    if "@" in destino:
        usuario, dominio = destino.split("@", 1)
        return f"{usuario[:1]}***@{dominio}"
    return re.sub(r"(?<=^\+\d{2})\d+(?=\d{3}$)", lambda m: "*" * len(m.group()), destino)


class NotificacionConsola:
    """Simula el envío: escribe un log JSON con el destino enmascarado (M2 §4).

    En entorno dev se incluyen las variables (p. ej. el enlace de verificación) para poder
    probar el flujo sin un servidor de correo.
    """

    def __init__(self, incluir_variables: bool = False) -> None:
        self.incluir_variables = incluir_variables

    def enviar(self, mensaje: Mensaje) -> bool:
        registro = {
            "evento": "notificacion_simulada",
            "canal": mensaje.canal,
            "destino": enmascarar(mensaje.destino),
            "plantilla": mensaje.plantilla,
        }
        if self.incluir_variables:
            registro["variables"] = dict(mensaje.variables)
        log.info(json.dumps(registro, ensure_ascii=False, default=str))
        return True


class NotificacionMemoria:
    """Guarda los mensajes para que las pruebas los inspeccionen."""

    def __init__(self) -> None:
        self.enviados: list[Mensaje] = []

    def enviar(self, mensaje: Mensaje) -> bool:
        self.enviados.append(mensaje)
        return True

    def ultimo(self, plantilla: str) -> Mensaje:
        return next(m for m in reversed(self.enviados) if m.plantilla == plantilla)


class CdnNulo:
    def __init__(self) -> None:
        self.purgadas: list[str] = []

    def purgar(self, urls: Sequence[str]) -> None:
        self.purgadas.extend(urls)
