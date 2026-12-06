"""El esquema compila a DDL de PostgreSQL y respeta los índices de las specs."""

import pytest
from qhawai.adaptadores.salida.sql.tablas import metadata
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

TABLAS_ESPERADAS = {
    "provincia", "distrito", "fuente_geografica", "celda_grilla", "estacion", "carga_datos",
    "medicion_diaria", "medicion_mensual", "parametro_spi", "spi", "usuario", "verificacion_email",
    "refresh_token", "api_key", "modelo_version", "asignacion_modelo",
    "asignacion_modelo_historial", "estado_enso", "prediccion", "alerta", "riesgo_zona",
    "capa_mapa", "plan", "suscripcion", "zona_suscrita", "notificacion", "pago", "evento_webhook",
}  # fmt: skip


def test_estan_todas_las_tablas():
    assert set(metadata.tables) == TABLAS_ESPERADAS


@pytest.mark.parametrize("nombre", sorted(TABLAS_ESPERADAS))
def test_ddl_compila_en_postgres(nombre):
    tabla = metadata.tables[nombre]
    ddl = str(CreateTable(tabla).compile(dialect=postgresql.dialect()))
    assert f"CREATE TABLE {nombre}" in ddl
    for indice in tabla.indexes:
        str(CreateIndex(indice).compile(dialect=postgresql.dialect()))


@pytest.mark.parametrize(
    ("tabla", "columnas"),
    [
        ("medicion_diaria", ["estacion_id", "fecha"]),
        ("medicion_mensual", ["estacion_id", "fecha"]),
        ("spi", ["estacion_id", "escala", "fecha"]),
    ],
)
def test_pk_por_estacion_y_fecha(tabla, columnas):
    assert [c.name for c in metadata.tables[tabla].primary_key.columns] == columnas


def test_prediccion_unica_por_estacion_fecha_modelo():
    uniques = [
        [c.name for c in u.columns]
        for u in metadata.tables["prediccion"].constraints
        if u.__class__.__name__ == "UniqueConstraint"
    ]
    assert ["estacion_id", "fecha_objetivo", "modelo_version_id"] in uniques


def test_suscripcion_indices_parciales_unicos():
    indices = {i.name: i for i in metadata.tables["suscripcion"].indexes}
    for nombre in ("uq_suscripcion_una_activa", "uq_suscripcion_una_pendiente"):
        assert indices[nombre].unique
        assert indices[nombre].dialect_options["postgresql"]["where"] is not None


def test_sin_columnas_de_tarjeta():
    """RF-56 / SEG-33: ninguna columna guarda datos de tarjeta o del pagador."""
    prohibidas = ("tarjeta", "card", "cvv", "pan", "payer", "titular")
    for tabla in ("pago", "evento_webhook"):
        for col in metadata.tables[tabla].columns:
            assert not any(p in col.name for p in prohibidas), col.name
