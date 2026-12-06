"""Adaptadores Redis: caché (cache-aside) y limitador GCRA atómico (script Lua).

Si Redis falla, la caché se comporta como vacía y el limitador deja pasar (fail-open), salvo
que se pida `fallar_cerrado` (login, SEG-35). Siempre se registra una advertencia.
"""

from __future__ import annotations

import logging
import math

import redis

from qhawai.aplicacion.puertos import ResultadoLimite

log = logging.getLogger("qhawai.redis")

# GCRA: KEYS[1]=clave, ARGV = limite, periodo_ms. Usa el reloj del servidor Redis.
_LUA_GCRA = """
local t = redis.call('TIME')
local ahora = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local limite = tonumber(ARGV[1])
local periodo = tonumber(ARGV[2])
local intervalo = periodo / limite
local tat = tonumber(redis.call('GET', KEYS[1]) or ahora)
if tat < ahora then tat = ahora end
local nuevo = tat + intervalo
local desde = nuevo - periodo
if ahora < desde then
  return {0, 0, math.ceil(desde - ahora)}
end
redis.call('SET', KEYS[1], nuevo, 'PX', math.ceil(periodo))
local restante = math.floor((periodo - (nuevo - ahora)) / intervalo)
return {1, restante, math.ceil(nuevo - ahora)}
"""


def crear_cliente(url: str) -> redis.Redis:
    return redis.Redis.from_url(
        url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True
    )


class CacheRedis:
    def __init__(self, cliente: redis.Redis) -> None:
        self.cliente = cliente

    def obtener(self, clave: str) -> str | None:
        try:
            return self.cliente.get(clave)  # type: ignore[return-value]
        except redis.RedisError as error:
            log.warning("cache.obtener falló: %s", error)
            return None

    def guardar(self, clave: str, valor: str, ttl_s: int) -> None:
        try:
            self.cliente.set(clave, valor, ex=ttl_s)
        except redis.RedisError as error:
            log.warning("cache.guardar falló: %s", error)

    def invalidar_prefijo(self, prefijo: str) -> int:
        try:
            claves = list(self.cliente.scan_iter(match=f"{prefijo}*", count=500))
            if claves:
                self.cliente.unlink(*claves)
            return len(claves)
        except redis.RedisError as error:
            log.warning("cache.invalidar falló: %s", error)
            return 0


class LimitadorRedis:
    def __init__(
        self, cliente: redis.Redis, fallar_cerrado_prefijos: tuple[str, ...] = ("login:",)
    ) -> None:
        self.cliente = cliente
        self._script = cliente.register_script(_LUA_GCRA)
        self.fallar_cerrado_prefijos = fallar_cerrado_prefijos

    def consumir(self, clave: str, limite: int, periodo_s: int) -> ResultadoLimite:
        try:
            permitido, restante, espera_ms = self._script(
                keys=[f"rl:{clave}"], args=[limite, periodo_s * 1000]
            )
        except redis.RedisError as error:
            cerrado = clave.startswith(self.fallar_cerrado_prefijos)
            log.warning(
                "limitador sin Redis (%s); %s", error, "se bloquea" if cerrado else "se permite"
            )
            return ResultadoLimite(not cerrado, limite, 0 if cerrado else limite, 60)
        return ResultadoLimite(
            bool(permitido), limite, int(restante), max(1, math.ceil(int(espera_ms) / 1000))
        )
