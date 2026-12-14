"""Ciclo mensual: humedad diaria, origen del dato mensual, horizontes y verificación de predicciones.

Idempotente a propósito: la migración 0001 crea el esquema desde `tablas.metadata` (ADR-21), así que
una base nueva ya trae estas columnas; en una base creada antes, esta migración las agrega.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL_SUBIDA = """
ALTER TABLE medicion_diaria ADD COLUMN IF NOT EXISTS humedad_rel NUMERIC(4, 1);
ALTER TABLE medicion_diaria DROP CONSTRAINT IF EXISTS ck_medicion_diaria_humedad;
ALTER TABLE medicion_diaria ADD CONSTRAINT ck_medicion_diaria_humedad
    CHECK (humedad_rel IS NULL OR humedad_rel BETWEEN 0 AND 100);

ALTER TABLE medicion_mensual ADD COLUMN IF NOT EXISTS origen VARCHAR(10) NOT NULL DEFAULT 'carga';
ALTER TABLE medicion_mensual DROP CONSTRAINT IF EXISTS ck_medicion_mensual_origen;
ALTER TABLE medicion_mensual ADD CONSTRAINT ck_medicion_mensual_origen
    CHECK (origen IN ('historico','carga'));

ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS horizonte SMALLINT NOT NULL DEFAULT 1;
ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS es_escenario BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS sequia_real BOOLEAN;
ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS spi3_real NUMERIC(6, 3);
ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS acierto BOOLEAN;
ALTER TABLE prediccion ADD COLUMN IF NOT EXISTS verificado_en TIMESTAMPTZ;
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS ck_prediccion_t_mas_1;
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS ck_prediccion_t_mas_h;
ALTER TABLE prediccion ADD CONSTRAINT ck_prediccion_t_mas_h
    CHECK (fecha_objetivo = (fecha_base + horizonte * INTERVAL '1 month')::date);
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS ck_prediccion_horizonte;
ALTER TABLE prediccion ADD CONSTRAINT ck_prediccion_horizonte
    CHECK (horizonte BETWEEN 1 AND 3 AND es_escenario = (horizonte > 1));
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS uq_prediccion_estacion_id_fecha_objetivo_modelo_version_id;
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS uq_prediccion_estacion_objetivo_modelo_horizonte;
ALTER TABLE prediccion ADD CONSTRAINT uq_prediccion_estacion_objetivo_modelo_horizonte
    UNIQUE (estacion_id, fecha_objetivo, modelo_version_id, horizonte);
"""

SQL_BAJADA = """
DELETE FROM prediccion WHERE horizonte > 1;
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS uq_prediccion_estacion_objetivo_modelo_horizonte;
ALTER TABLE prediccion ADD CONSTRAINT uq_prediccion_estacion_id_fecha_objetivo_modelo_version_id
    UNIQUE (estacion_id, fecha_objetivo, modelo_version_id);
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS ck_prediccion_horizonte;
ALTER TABLE prediccion DROP CONSTRAINT IF EXISTS ck_prediccion_t_mas_h;
ALTER TABLE prediccion ADD CONSTRAINT ck_prediccion_t_mas_1
    CHECK (fecha_objetivo = (fecha_base + INTERVAL '1 month')::date);
ALTER TABLE prediccion DROP COLUMN IF EXISTS verificado_en, DROP COLUMN IF EXISTS acierto,
    DROP COLUMN IF EXISTS spi3_real, DROP COLUMN IF EXISTS sequia_real,
    DROP COLUMN IF EXISTS es_escenario, DROP COLUMN IF EXISTS horizonte;
ALTER TABLE medicion_mensual DROP CONSTRAINT IF EXISTS ck_medicion_mensual_origen;
ALTER TABLE medicion_mensual DROP COLUMN IF EXISTS origen;
ALTER TABLE medicion_diaria DROP CONSTRAINT IF EXISTS ck_medicion_diaria_humedad;
ALTER TABLE medicion_diaria DROP COLUMN IF EXISTS humedad_rel;
"""


def upgrade() -> None:
    op.execute(SQL_SUBIDA)


def downgrade() -> None:
    op.execute(SQL_BAJADA)
