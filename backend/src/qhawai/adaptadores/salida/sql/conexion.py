"""Creación del motor SQLAlchemy (síncrono, psycopg 3)."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine


def crear_motor(url: str, **kwargs: object) -> Engine:
    opciones: dict[str, object] = {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20}
    opciones.update(kwargs)
    return create_engine(url, **opciones)
