"""Registro de los servicios de cada módulo en el contenedor (se amplía por bloques)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from qhawai.contenedor import Contenedor


def registrar_modulos_sql(contenedor: Contenedor, motor: Engine) -> None:
    """Servicios con repositorios PostgreSQL."""


def registrar_modulos_memoria(contenedor: Contenedor) -> None:
    """Servicios con repositorios en memoria (pruebas)."""
