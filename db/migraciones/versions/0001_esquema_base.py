"""Esquema base de QhawAI: todas las tablas de specs/03 y M1–M7.

Decisión (ADR-21): la migración base crea el esquema desde `tablas.metadata`. Cualquier cambio
posterior se agrega como migración incremental (`alembic revision --autogenerate`), nunca
editando esta. La CI verifica con `alembic check` que el metadata y la BD migrada coinciden.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

from alembic import op

from qhawai.adaptadores.salida.sql.tablas import metadata

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")  # gen_random_uuid() en PG < 13 y digest()
    metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind())
