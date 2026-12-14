"""Esquema relacional de QhawAI (PostgreSQL 16 + PostGIS), con SQLAlchemy Core.

Fuente: specs/03-modelo-de-datos.md y specs/modulos/M1…M7 (sección "Tablas").
Este archivo es el único lugar donde se define el esquema; Alembic lo usa en la migración base.
"""

from __future__ import annotations

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID

# Convención de nombres estable para que Alembic genere migraciones deterministas.
metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

SHA256 = r"^[0-9a-f]{64}$"


def _ahora() -> Column:
    return Column("creado_en", DateTime(timezone=True), nullable=False, server_default=func.now())


def _uuid_pk() -> Column:
    return Column(
        "id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )


# ───────────────────────────── Geografía (M5) ─────────────────────────────
provincia = Table(
    "provincia",
    metadata,
    Column("ubigeo", String(4), primary_key=True),
    Column("nombre", String(80), nullable=False),
    Column("geom", Geometry("MULTIPOLYGON", 4326, spatial_index=False), nullable=False),
    Column(
        "geom_simplificada", Geometry("MULTIPOLYGON", 4326, spatial_index=False), nullable=False
    ),
    Column("punto_interior", Geometry("POINT", 4326, spatial_index=False), nullable=False),
    Column("area_km2", Numeric(10, 2), nullable=False),
    Index("ix_provincia_geom", "geom", postgresql_using="gist"),
)

distrito = Table(
    "distrito",
    metadata,
    Column("ubigeo", String(6), primary_key=True),
    Column(
        "provincia_ubigeo", String(4), ForeignKey("provincia.ubigeo"), nullable=False, index=True
    ),
    Column("nombre", String(80), nullable=False),
    Column("geom", Geometry("MULTIPOLYGON", 4326, spatial_index=False), nullable=False),
    Column(
        "geom_simplificada", Geometry("MULTIPOLYGON", 4326, spatial_index=False), nullable=False
    ),
    Column("punto_interior", Geometry("POINT", 4326, spatial_index=False), nullable=False),
    Column("area_km2", Numeric(10, 2), nullable=False),
    CheckConstraint("ubigeo LIKE '05%'", name="ayacucho"),
    Index("ix_distrito_geom", "geom", postgresql_using="gist"),
)

fuente_geografica = Table(
    "fuente_geografica",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(120), nullable=False),
    Column("url", String(300)),
    Column("sha256", String(64), nullable=False),
    Column("fecha_corte", Date),
    Column("licencia", String(120)),
    Column("crs_origen", String(40)),
    Column("provisional", Boolean, nullable=False, server_default=text("false")),
    Column("cargado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

celda_grilla = Table(
    "celda_grilla",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("fila", SmallInteger, nullable=False),
    Column("columna", SmallInteger, nullable=False),
    Column("lon", Double, nullable=False),
    Column("lat", Double, nullable=False),
    Column("geom", Geometry("POLYGON", 4326, spatial_index=False), nullable=False),
    Column("distrito_ubigeo", String(6), ForeignKey("distrito.ubigeo"), index=True),
    Column("resolucion", Numeric(5, 3), nullable=False),
    UniqueConstraint("fila", "columna"),
    Index("ix_celda_grilla_geom", "geom", postgresql_using="gist"),
)

# ───────────────────────────── Estaciones y datos ─────────────────────────────
estacion = Table(
    "estacion",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(20), nullable=False, unique=True),
    Column("nombre", String(120), nullable=False),
    Column("provincia", String(80), nullable=False),
    Column("distrito", String(80), nullable=False),
    Column("distrito_ubigeo", String(6), ForeignKey("distrito.ubigeo")),
    Column("latitud", Double, nullable=False),
    Column("longitud", Double, nullable=False),
    Column("altitud_m", Numeric(6, 1), nullable=False),
    Column(
        "ubicacion",
        Geography("POINT", 4326, spatial_index=False),
        Computed("ST_SetSRID(ST_MakePoint(longitud, latitud), 4326)::geography", persisted=True),
    ),
    Column("activa", Boolean, nullable=False, server_default=text("true")),
    _ahora(),
    CheckConstraint("latitud BETWEEN -90 AND 90 AND longitud BETWEEN -180 AND 180", name="coords"),
    Index("ix_estacion_ubicacion", "ubicacion", postgresql_using="gist"),
)

carga_datos = Table(
    "carga_datos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuario.id")),
    Column("nombre_archivo", String(255), nullable=False),
    Column("sha256", String(64), nullable=False, unique=True),
    Column("filas_leidas", Integer, nullable=False),
    Column("filas_insertadas", Integer, nullable=False),
    Column("filas_actualizadas", Integer, nullable=False),
    Column("filas_rechazadas", Integer, nullable=False),
    Column("valores_nulos", Integer, nullable=False),
    Column("meses_recalculados", Integer, nullable=False),
    Column("meses_nulos", Integer, nullable=False),
    _ahora(),
    CheckConstraint(f"sha256 ~ '{SHA256}'", name="sha256"),
)

medicion_diaria = Table(
    "medicion_diaria",
    metadata,
    Column("estacion_id", Integer, ForeignKey("estacion.id", ondelete="CASCADE"), nullable=False),
    Column("fecha", Date, nullable=False),
    Column("precipitacion_mm", Numeric(6, 1)),
    Column("temp_max_c", Numeric(4, 1)),
    Column("temp_min_c", Numeric(4, 1)),
    Column("humedad_rel", Numeric(4, 1)),
    Column("carga_id", Integer, ForeignKey("carga_datos.id")),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("estacion_id", "fecha"),
    CheckConstraint("fecha >= DATE '1993-01-01'", name="periodo_util"),
    CheckConstraint("precipitacion_mm IS NULL OR precipitacion_mm >= 0", name="precip_no_negativa"),
    CheckConstraint("humedad_rel IS NULL OR humedad_rel BETWEEN 0 AND 100", name="humedad"),
)

medicion_mensual = Table(
    "medicion_mensual",
    metadata,
    Column("estacion_id", Integer, ForeignKey("estacion.id", ondelete="CASCADE"), nullable=False),
    Column("fecha", Date, nullable=False),
    Column("precipitacion_mm", Numeric(7, 1)),
    Column("dias_validos", SmallInteger, nullable=False),
    Column("dias_en_mes", SmallInteger, nullable=False),
    # historico = Excel SENAMHI 1993-2025 (importar-historico); carga = CSV mensual subido por el admin.
    Column("origen", String(10), nullable=False, server_default="carga"),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("estacion_id", "fecha"),
    CheckConstraint("EXTRACT(DAY FROM fecha) = 1", name="dia_uno"),
    CheckConstraint("origen IN ('historico','carga')", name="origen"),
    CheckConstraint("dias_validos BETWEEN 0 AND dias_en_mes", name="dias_validos"),
    CheckConstraint("dias_en_mes BETWEEN 28 AND 31", name="dias_en_mes"),
    CheckConstraint("precipitacion_mm IS NULL OR precipitacion_mm >= 0", name="precip_no_negativa"),
)

parametro_spi = Table(
    "parametro_spi",
    metadata,
    Column("estacion_id", Integer, ForeignKey("estacion.id", ondelete="CASCADE"), nullable=False),
    Column("escala", SmallInteger, nullable=False),
    Column("mes_calendario", SmallInteger, nullable=False),
    Column("alfa", Double, nullable=False),
    Column("beta", Double, nullable=False),
    Column("prob_cero", Double, nullable=False),
    Column("n_muestras", SmallInteger, nullable=False),
    Column("periodo_desde", Date, nullable=False),
    Column("periodo_hasta", Date, nullable=False),
    Column("calculado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("estacion_id", "escala", "mes_calendario"),
    CheckConstraint("escala IN (3, 6)", name="escala"),
    CheckConstraint("mes_calendario BETWEEN 1 AND 12", name="mes"),
    CheckConstraint("alfa > 0 AND beta > 0", name="positivos"),
    CheckConstraint("prob_cero >= 0 AND prob_cero < 1", name="prob_cero"),
)

spi = Table(
    "spi",
    metadata,
    Column("estacion_id", Integer, ForeignKey("estacion.id", ondelete="CASCADE"), nullable=False),
    Column("escala", SmallInteger, nullable=False),
    Column("fecha", Date, nullable=False),
    Column("valor", Numeric(5, 3), nullable=False),
    Column("categoria", String(25), nullable=False),
    Column("calculado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("estacion_id", "escala", "fecha"),
    CheckConstraint("escala IN (3, 6)", name="escala"),
    CheckConstraint("valor BETWEEN -3.5 AND 3.5", name="rango"),
)

# ───────────────────────────── Usuarios (M1) ─────────────────────────────
usuario = Table(
    "usuario",
    metadata,
    _uuid_pk(),
    Column("email", CITEXT, nullable=False, unique=True),
    Column("hash_password", String(255), nullable=False),
    Column("rol", String(12), nullable=False),
    Column("nombre", String(120), nullable=False),
    Column("telefono_e164", String(16)),
    Column("canal_alertas", String(10), nullable=False, server_default="whatsapp"),
    Column("email_verificado_en", DateTime(timezone=True)),
    Column("activo", Boolean, nullable=False, server_default=text("true")),
    _ahora(),
    Column("ultimo_login_en", DateTime(timezone=True)),
    CheckConstraint("rol IN ('owner','agricultor','empresa')", name="rol"),
    CheckConstraint("canal_alertas IN ('sms','whatsapp')", name="canal"),
    CheckConstraint(
        r"telefono_e164 IS NULL OR telefono_e164 ~ '^\+[1-9][0-9]{7,14}$'", name="telefono"
    ),
    Index("ix_usuario_rol_activo", "rol", postgresql_where=text("activo")),
)

verificacion_email = Table(
    "verificacion_email",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column(
        "usuario_id",
        UUID(as_uuid=True),
        ForeignKey("usuario.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("sha256_token", String(64), nullable=False, unique=True),
    Column("expira_en", DateTime(timezone=True), nullable=False),
    Column("usado_en", DateTime(timezone=True)),
)

refresh_token = Table(
    "refresh_token",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column(
        "usuario_id",
        UUID(as_uuid=True),
        ForeignKey("usuario.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("familia_id", UUID(as_uuid=True), nullable=False, index=True),
    Column("sha256_token", String(64), nullable=False, unique=True),
    Column("emitido_en", DateTime(timezone=True), nullable=False),
    Column("expira_en", DateTime(timezone=True), nullable=False),
    Column("usado_en", DateTime(timezone=True)),
    Column("revocado_en", DateTime(timezone=True)),
    Index(
        "ix_refresh_token_usuario_vigente",
        "usuario_id",
        postgresql_where=text("revocado_en IS NULL"),
    ),
)

api_key = Table(
    "api_key",
    metadata,
    _uuid_pk(),
    Column(
        "usuario_id",
        UUID(as_uuid=True),
        ForeignKey("usuario.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("nombre", String(60), nullable=False),
    Column("prefijo", String(12), nullable=False),
    Column("sha256_clave", String(64), nullable=False, unique=True),
    Column("creada_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("ultimo_uso_en", DateTime(timezone=True)),
    Column("expira_en", DateTime(timezone=True)),
    Column("revocada_en", DateTime(timezone=True)),
    Index("ix_api_key_usuario_activa", "usuario_id", postgresql_where=text("revocada_en IS NULL")),
)

# ───────────────────────────── Modelos (M7) ─────────────────────────────
modelo_version = Table(
    "modelo_version",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("version", String(40), nullable=False, unique=True),
    Column("sha256_artefacto", String(64), nullable=False),
    Column("sha256_metadatos", String(64), nullable=False),
    Column("algoritmo", String(60)),
    Column("features", JSONB),
    Column("umbral", Numeric(5, 4)),
    Column("metricas", JSONB),
    Column("estado", String(10), nullable=False, server_default="registrado"),
    Column("registrado_por", UUID(as_uuid=True), ForeignKey("usuario.id")),
    Column("registrado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("version ~ '^[A-Za-z0-9._-]{1,40}$'", name="version"),
    CheckConstraint(
        f"sha256_artefacto ~ '{SHA256}' AND sha256_metadatos ~ '{SHA256}'", name="hashes"
    ),
    CheckConstraint("estado IN ('registrado','en_uso','retirado')", name="estado"),
)

asignacion_modelo = Table(
    "asignacion_modelo",
    metadata,
    Column("ranura", String(10), primary_key=True),
    Column("modelo_version_id", Integer, ForeignKey("modelo_version.id"), nullable=False),
    Column("asignado_por", UUID(as_uuid=True), ForeignKey("usuario.id")),
    Column("asignado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("ranura IN ('estandar','mejor')", name="ranura"),
)

asignacion_modelo_historial = Table(
    "asignacion_modelo_historial",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("ranura", String(10), nullable=False),
    Column("modelo_version_id", Integer, ForeignKey("modelo_version.id"), nullable=False),
    Column("desde", DateTime(timezone=True), nullable=False),
    Column("hasta", DateTime(timezone=True)),
)

# ───────────────────────────── ENSO (M4) ─────────────────────────────
estado_enso = Table(
    "estado_enso",
    metadata,
    Column("mes", Date, primary_key=True),
    Column("condicion", String(15), nullable=False),
    Column("valor_icen", Numeric(4, 2)),
    Column("fuente", String(60), nullable=False, server_default="ICEN - ENFEN"),
    Column("comunicado", String(40)),
    Column("url_fuente", String(300)),
    Column("registrado_por", UUID(as_uuid=True), ForeignKey("usuario.id")),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("EXTRACT(DAY FROM mes) = 1", name="dia_uno"),
    CheckConstraint(
        "condicion IN ('neutral','nino_debil','nino_moderado','nino_fuerte')", name="condicion"
    ),
)

# ───────────────────────────── Predicciones ─────────────────────────────
prediccion = Table(
    "prediccion",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("estacion_id", Integer, ForeignKey("estacion.id", ondelete="CASCADE"), nullable=False),
    Column("modelo_version_id", Integer, ForeignKey("modelo_version.id"), nullable=False),
    Column("fecha_base", Date, nullable=False),
    Column("fecha_objetivo", Date, nullable=False, index=True),
    Column("probabilidad_modelo", Numeric(5, 4), nullable=False),
    Column("riesgo_ajustado", Numeric(5, 4), nullable=False),
    Column("ajuste_enso_aplicado", Boolean, nullable=False),
    Column("condicion_enso", String(15), nullable=False),
    Column("mes_enso", Date),
    Column("factor_enso", Numeric(4, 3), nullable=False),
    Column("es_sequia", Boolean, nullable=False),
    Column("nivel_riesgo", String(10), nullable=False),
    Column("umbral", Numeric(5, 4), nullable=False),
    # horizonte h: fecha_objetivo = fecha_base + h meses. h = 1 es la predicción del modelo;
    # h = 2 y 3 son escenarios (la lluvia de los meses intermedios se rellena con la climatología).
    Column("horizonte", SmallInteger, nullable=False, server_default="1"),
    Column("es_escenario", Boolean, nullable=False, server_default=text("false")),
    # Verificación cuando llega el dato real del mes objetivo.
    Column("sequia_real", Boolean),
    Column("spi3_real", Numeric(6, 3)),
    Column("acierto", Boolean),
    Column("verificado_en", DateTime(timezone=True)),
    _ahora(),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint(
        "estacion_id",
        "fecha_objetivo",
        "modelo_version_id",
        "horizonte",
        name="uq_prediccion_estacion_objetivo_modelo_horizonte",
    ),
    Index("ix_prediccion_fecha_modelo", "fecha_objetivo", "modelo_version_id"),
    CheckConstraint(
        "fecha_objetivo = (fecha_base + horizonte * INTERVAL '1 month')::date", name="t_mas_h"
    ),
    CheckConstraint(
        "horizonte BETWEEN 1 AND 3 AND es_escenario = (horizonte > 1)", name="horizonte"
    ),
    CheckConstraint("probabilidad_modelo BETWEEN 0 AND 1", name="probabilidad"),
    CheckConstraint("riesgo_ajustado BETWEEN probabilidad_modelo AND 1", name="riesgo_ajustado"),
    CheckConstraint("nivel_riesgo IN ('bajo','vigilancia','alerta')", name="nivel"),
)

alerta = Table(
    "alerta",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column(
        "prediccion_id",
        BigInteger,
        ForeignKey("prediccion.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    Column("estacion_id", Integer, ForeignKey("estacion.id"), nullable=False),
    Column("fecha_objetivo", Date, nullable=False),
    Column("nivel", String(12), nullable=False),
    Column("estado", String(10), nullable=False, server_default="activa"),
    _ahora(),
    CheckConstraint("nivel IN ('vigilancia','alerta')", name="nivel"),
    CheckConstraint("estado IN ('activa','cerrada')", name="estado"),
    Index("ix_alerta_estacion_fecha", "estacion_id", "fecha_objetivo"),
    Index("ix_alerta_activas", "estado", postgresql_where=text("estado = 'activa'")),
)

# ───────────────────────────── Mapa precalculado (M5) ─────────────────────────────
riesgo_zona = Table(
    "riesgo_zona",
    metadata,
    Column("ubigeo", String(6), nullable=False),
    Column("nivel_zona", String(9), nullable=False),
    Column("fecha_objetivo", Date, nullable=False),
    Column("modelo_version_id", Integer, ForeignKey("modelo_version.id"), nullable=False),
    Column("probabilidad_modelo", Numeric(5, 4), nullable=False),
    Column("riesgo_ajustado", Numeric(5, 4), nullable=False),
    Column("riesgo_max", Numeric(5, 4)),
    Column("nivel_riesgo", String(10), nullable=False),
    Column("confianza", String(5), nullable=False),
    Column("distancia_km", Numeric(7, 2), nullable=False),
    Column("estacion_cercana_id", Integer, ForeignKey("estacion.id")),
    Column("ajuste_enso_aplicado", Boolean, nullable=False),
    Column("calculado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("ubigeo", "fecha_objetivo", "modelo_version_id"),
    Index("ix_riesgo_zona_fecha", "fecha_objetivo", "modelo_version_id", "nivel_zona"),
    CheckConstraint("nivel_zona IN ('distrito','provincia')", name="nivel_zona"),
    CheckConstraint("confianza IN ('alta','media','baja')", name="confianza"),
)

capa_mapa = Table(
    "capa_mapa",
    metadata,
    Column("tipo", String(20), nullable=False),
    Column("fecha_objetivo", Date, nullable=False),
    Column("modelo_version_id", Integer, ForeignKey("modelo_version.id"), nullable=False),
    Column("contenido", JSONB, nullable=False),
    Column("etag", String(64), nullable=False),
    Column("generado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("tipo", "fecha_objetivo", "modelo_version_id"),
)

# ───────────────────────────── Planes y suscripciones (M2) ─────────────────────────────
plan = Table(
    "plan",
    metadata,
    Column("id", SmallInteger, primary_key=True),
    Column("codigo", String(20), nullable=False, unique=True),
    Column("nombre", String(60), nullable=False),
    Column("precio_centimos", Integer, nullable=False),
    Column("moneda", String(3), nullable=False, server_default="PEN"),
    Column("periodo_dias", SmallInteger, nullable=False, server_default="30"),
    Column("roles_permitidos", ARRAY(String(12)), nullable=False),
    Column("max_zonas", SmallInteger),
    Column("capacidades", ARRAY(Text), nullable=False),
    Column("limite_rpm", Integer, nullable=False),
    Column("limite_diario_api", Integer),
    Column("activo", Boolean, nullable=False, server_default=text("true")),
    CheckConstraint("precio_centimos >= 0", name="precio"),
)

suscripcion = Table(
    "suscripcion",
    metadata,
    _uuid_pk(),
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False),
    Column("plan_id", SmallInteger, ForeignKey("plan.id"), nullable=False),
    Column("estado", String(10), nullable=False),
    Column("inicio_en", DateTime(timezone=True)),
    Column("fin_en", DateTime(timezone=True)),
    Column("zonas_cambiadas_en", DateTime(timezone=True)),
    Column("aviso_vencimiento_en", DateTime(timezone=True)),
    Column("cancelada_en", DateTime(timezone=True)),
    Column("motivo_cancelacion", String(30)),
    Column("creada_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("actualizada_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("estado IN ('pendiente','activa','vencida','cancelada')", name="estado"),
    CheckConstraint("fin_en IS NULL OR inicio_en IS NULL OR fin_en > inicio_en", name="periodo"),
    Index(
        "uq_suscripcion_una_activa",
        "usuario_id",
        unique=True,
        postgresql_where=text("estado = 'activa'"),
    ),
    Index(
        "uq_suscripcion_una_pendiente",
        "usuario_id",
        unique=True,
        postgresql_where=text("estado = 'pendiente'"),
    ),
    Index("ix_suscripcion_estado_fin", "estado", "fin_en"),
    Index("ix_suscripcion_plan_estado", "plan_id", "estado"),
)

zona_suscrita = Table(
    "zona_suscrita",
    metadata,
    Column(
        "suscripcion_id",
        UUID(as_uuid=True),
        ForeignKey("suscripcion.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("distrito_ubigeo", String(6), ForeignKey("distrito.ubigeo"), nullable=False, index=True),
    PrimaryKeyConstraint("suscripcion_id", "distrito_ubigeo"),
)

notificacion = Table(
    "notificacion",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False),
    Column("canal", String(10), nullable=False),
    Column("plantilla", String(40), nullable=False),
    Column("clave_idempotencia", String(64), nullable=False, unique=True),
    Column("referencia", JSONB),
    Column("estado", String(10), nullable=False),
    Column("error", String(60)),
    Column("creada_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("canal IN ('email','sms','whatsapp')", name="canal"),
    CheckConstraint("estado IN ('enviada','fallida')", name="estado"),
    Index("ix_notificacion_usuario_fecha", "usuario_id", text("creada_en DESC")),
)

# ───────────────────────────── Pagos (M3) ─────────────────────────────
pago = Table(
    "pago",
    metadata,
    _uuid_pk(),
    Column(
        "suscripcion_id",
        UUID(as_uuid=True),
        ForeignKey("suscripcion.id"),
        nullable=False,
        index=True,
    ),
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False),
    Column("proveedor", String(15), nullable=False),
    Column("referencia_externa", UUID(as_uuid=True), nullable=False, unique=True),
    Column("id_preferencia", String(80)),
    Column("id_pago_proveedor", String(40), unique=True),
    Column("monto_centimos", Integer, nullable=False),
    Column("moneda", String(3), nullable=False, server_default="PEN"),
    Column("estado", String(12), nullable=False, server_default="pendiente"),
    Column("detalle_estado", String(60)),
    Column("aplicado_en", DateTime(timezone=True)),
    _ahora(),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("proveedor IN ('mercadopago','fake')", name="proveedor"),
    CheckConstraint("monto_centimos > 0", name="monto"),
    CheckConstraint(
        "estado IN ('pendiente','aprobado','rechazado','cancelado','reembolsado')", name="estado"
    ),
    Index("ix_pago_usuario_fecha", "usuario_id", text("creado_en DESC")),
    Index("ix_pago_estado_fecha", "estado", "creado_en"),
)

evento_webhook = Table(
    "evento_webhook",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("proveedor", String(15), nullable=False),
    Column("id_solicitud", String(80), nullable=False),
    Column("tipo", String(40)),
    Column("id_recurso", String(40), index=True),
    Column("firma_valida", Boolean, nullable=False),
    Column("sha256_cuerpo", String(64), nullable=False),
    Column("cuerpo", JSONB),
    Column("recibido_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("procesado_en", DateTime(timezone=True)),
    Column("resultado", String(20)),
    Column("error", String(200)),
    UniqueConstraint("proveedor", "id_solicitud"),
)
