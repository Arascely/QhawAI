"""Configuración del ml-service por variables de entorno."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfiguracionML(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    modelos_dir: Path = Path("/modelos")
    modelo_version: str | None = None
    modelo_sha256: str | None = None
    modelo_metadatos_sha256: str | None = None
    ml_token_interno: str = "dev-token-interno"  # noqa: S105 - solo valor de desarrollo
    sklearn_version: str | None = None
