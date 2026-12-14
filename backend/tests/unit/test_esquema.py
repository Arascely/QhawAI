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


def test_prediccion_unica_por_estacion_fecha_modelo_horizonte():
    uniques = [
        [c.name for c in u.columns]
        for u in metadata.tables["prediccion"].constraints
        if u.__class__.__name__ == "UniqueConstraint"
    ]
    assert ["estacion_id", "fecha_objetivo", "modelo_version_id", "horizonte"] in uniques


def test_migracion_0002_usa_los_mismos_nombres_que_el_metadata():
    """La 0002 es SQL a mano: sus restricciones deben llamarse igual que en tablas.py."""
    from pathlib import Path

    sql = (Path(__file__).parents[3] / "db/migraciones/versions/0002_ciclo_mensual.py").read_text(
        "utf-8"
    )
    nombres = {
        c.name
        for tabla in ("prediccion", "medicion_mensual", "medicion_diaria")
        for c in metadata.tables[tabla].constraints
        if c.name and any(x in c.name for x in ("horizonte", "t_mas_h", "origen", "humedad"))
    }
    assert len(nombres) == 5
    for nombre in nombres:
        assert f"ADD CONSTRAINT {nombre}" in sql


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
