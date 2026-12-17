"""Composición de dependencias (el único lugar que conoce adaptadores concretos)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from qhawai.adaptadores.salida.seguridad import Argon2Hasher, JwtHs256, SecretosOS
from qhawai.adaptadores.salida.transversales import (
    CacheMemoria,
    LimitadorMemoria,
    NotificacionConsola,
    NotificacionMemoria,
    RelojSistema,
)
from qhawai.aplicacion.casos_uso.auth import ServicioAuth
from qhawai.aplicacion.puertos import (
    CachePort,
    LimitadorPort,
    NotificacionPort,
    RelojPort,
    VerificadorHumanoPort,
)
from qhawai.config import Configuracion


@dataclass
class Contenedor:
    config: Configuracion
    reloj: RelojPort
    cache: CachePort
    limitador: LimitadorPort
    notificador: NotificacionPort
    tokens: JwtHs256
    auth: ServicioAuth
    extras: dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, nombre: str) -> Any:
        # Servicios de otros módulos (predicciones, mapa, suscripciones…) se registran en `extras`.
        extras = self.__dict__.get("extras", {})
        if nombre in extras:
            return extras[nombre]
        raise AttributeError(nombre)


def _tokens(config: Configuracion) -> JwtHs256:
    return JwtHs256(
        config.jwt_secreto, config.jwt_emisor, config.jwt_audiencia, config.jwt_expira_min
    )


def _verificador_humano(config: Configuracion) -> VerificadorHumanoPort | None:
    if not config.turnstile_secreto:
        return None
    from qhawai.adaptadores.salida.turnstile import VerificadorTurnstile

    return VerificadorTurnstile(config.turnstile_secreto)


def crear_contenedor(config: Configuracion) -> Contenedor:
    """Contenedor de producción: PostgreSQL + Redis."""
    from qhawai.adaptadores.salida.redis_adaptadores import (
        CacheRedis,
        LimitadorRedis,
        crear_cliente,
    )
    from qhawai.adaptadores.salida.sql.conexion import crear_motor
    from qhawai.adaptadores.salida.sql.repo_usuarios import (
        ApiKeysSQL,
        PlanActivoSQL,
        RefreshSQL,
        UsuariosSQL,
        VerificacionesSQL,
    )

    motor = crear_motor(config.database_url)
    cliente_redis = crear_cliente(config.redis_url)
    reloj = RelojSistema()
    cache = CacheRedis(cliente_redis)
    limitador = LimitadorRedis(cliente_redis)
    notificador = NotificacionConsola(incluir_variables=config.es_dev)
    tokens = _tokens(config)
    auth = ServicioAuth(
        usuarios=UsuariosSQL(motor),
        verificaciones=VerificacionesSQL(motor),
        refresh=RefreshSQL(motor),
        api_keys=ApiKeysSQL(motor),
        planes=PlanActivoSQL(motor),
        hasher=Argon2Hasher(),
        tokens=tokens,
        secretos=SecretosOS(),
        notificador=notificador,
        reloj=reloj,
        limitador=limitador,
        url_frontend=config.url_frontend,
        refresh_dias=config.refresh_dias,
        humano=_verificador_humano(config),
    )
    contenedor = Contenedor(config, reloj, cache, limitador, notificador, tokens, auth)
    contenedor.extras["motor"] = motor
    contenedor.extras["redis"] = cliente_redis
    from qhawai.modulos import registrar_modulos_sql

    registrar_modulos_sql(contenedor, motor)
    return contenedor


def crear_contenedor_memoria(config: Configuracion, reloj: RelojPort | None = None) -> Contenedor:
    """Contenedor sin infraestructura: pruebas unitarias/API y demos rápidas."""
    from qhawai.adaptadores.salida.memoria import (
        ApiKeysMemoria,
        PlanesActivosMemoria,
        RefreshMemoria,
        UsuariosMemoria,
        VerificacionesMemoria,
    )

    reloj = reloj or RelojSistema()
    notificador = NotificacionMemoria()
    limitador = LimitadorMemoria()
    tokens = _tokens(config)
    planes = PlanesActivosMemoria()
    auth = ServicioAuth(
        usuarios=UsuariosMemoria(),
        verificaciones=VerificacionesMemoria(),
        refresh=RefreshMemoria(),
        api_keys=ApiKeysMemoria(),
        planes=planes,
        hasher=Argon2Hasher(),
        tokens=tokens,
        secretos=SecretosOS(),
        notificador=notificador,
        reloj=reloj,
        limitador=limitador,
        url_frontend=config.url_frontend,
        refresh_dias=config.refresh_dias,
    )
    contenedor = Contenedor(config, reloj, CacheMemoria(), limitador, notificador, tokens, auth)
    contenedor.extras["planes_memoria"] = planes
    from qhawai.modulos import registrar_modulos_memoria

    registrar_modulos_memoria(contenedor)
    return contenedor
