"""Configuración por variables de entorno (ver .env.example)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    entorno: Literal["dev", "test", "prod"] = "dev"

    database_url: str = "postgresql+psycopg://qhawai:qhawai@localhost:5432/qhawai"
    redis_url: str = "redis://localhost:6379/0"

    # Auth (M1)
    jwt_secreto: str = Field(min_length=32, default="dev-inseguro-" + "x" * 32)
    jwt_expira_min: int = 15
    jwt_emisor: str = "qhawai"
    jwt_audiencia: str = "qhawai-api"
    refresh_dias: int = 30
    admin_email: str | None = None
    admin_password: str | None = None

    # ml-service (M7)
    ml_url_estandar: str = "http://localhost:8001"
    ml_url_mejor: str = "http://localhost:8002"
    ml_token_interno: str = "dev-token-interno"  # noqa: S105 - solo valor de desarrollo
    ml_timeout_s: float = 5.0

    # Caché
    cache_ttl_estaciones: int = 600
    cache_ttl_spi: int = 3600
    cache_ttl_predicciones: int = 600
    cache_ttl_mapa: int = 3600

    # Reglas de negocio
    corte_alerta: float = 0.7
    enso_factor: float = Field(default=1.15, ge=1, le=2)
    enso_ventana_meses: int = 2
    min_fraccion_dias_validos: float = 0.9
    modo_agregacion: Literal["escalar", "sumar"] = "sumar"
    valor_888: Literal["nulo", "cero"] = "cero"  # S-12 confirmado: -888 (traza) se toma como 0
    calibracion_desde: str = "1993-01"
    calibracion_hasta: str = "2014-12"
    periodo_util_inicio: str = "1993-01-01"

    # Mapa (M5)
    grilla_resolucion: float = 0.05
    idw_potencia: float = 2.0
    confianza_alta_km: float = 15.0
    confianza_media_km: float = 35.0

    # Pagos (M3)
    pago_proveedor: Literal["fake", "mercadopago"] = "fake"
    fake_pago_secreto: str = "dev-fake-pago"
    mp_access_token: str = ""
    mp_webhook_secreto: str = ""

    # URLs
    url_publica_api: str = "http://localhost:8000"
    url_frontend: str = "http://localhost:5173"
    cors_origenes: str = "http://localhost:5173"
    proxies_confiables: str = ""

    # Cloudflare
    cf_api_token: str = ""
    cf_zona_id: str = ""
    # Turnstile (anti-bots en login y registro); vacío = desactivado
    turnstile_secreto: str = ""

    @field_validator("jwt_secreto")
    @classmethod
    def _secreto_fuerte(cls, valor: str) -> str:
        if len(valor.encode()) < 32:
            raise ValueError("JWT_SECRETO debe tener al menos 32 bytes")
        return valor

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origenes.split(",") if o.strip()]

    @property
    def es_dev(self) -> bool:
        return self.entorno in ("dev", "test")


@lru_cache
def obtener_configuracion() -> Configuracion:
    return Configuracion()
