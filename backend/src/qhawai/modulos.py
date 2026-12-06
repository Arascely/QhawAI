"""Registro de los servicios de cada módulo en el contenedor."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from qhawai_features.agregacion import ConfigAgregacion, ModoAgregacion
from qhawai_features.mes import Mes
from qhawai_features.spi import CalculadorSPIGammaMLE, PeriodoCalibracion

from qhawai.aplicacion.casos_uso.consultas import ServicioConsultas, TTLs
from qhawai.aplicacion.casos_uso.modelos import ServicioModelos
from qhawai.aplicacion.casos_uso.pipeline import (
    CargarDatos,
    GenerarPredicciones,
    Invalidador,
    PrecalcularMapa,
    RegistrarENSO,
    ReglasNegocio,
)
from qhawai.dominio.mapa import InterpoladorIDW
from qhawai.dominio.riesgo import AjusteENSO

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from qhawai.config import Configuracion
    from qhawai.contenedor import Contenedor


@dataclass
class Repos:
    estaciones: Any
    mediciones: Any
    modelos: Any
    predicciones: Any
    enso: Any
    geografia: Any
    mapa: Any
    predictores: dict[str, Any]
    cdn: Any


def reglas_desde(config: Configuracion) -> ReglasNegocio:
    return ReglasNegocio(
        corte_alerta=config.corte_alerta,
        calibracion=PeriodoCalibracion(
            Mes.parse(config.calibracion_desde), Mes.parse(config.calibracion_hasta)
        ),
        agregacion=ConfigAgregacion(
            config.min_fraccion_dias_validos, ModoAgregacion(config.modo_agregacion)
        ),
        periodo_util_inicio=date.fromisoformat(config.periodo_util_inicio),
        confianza_alta_km=config.confianza_alta_km,
        confianza_media_km=config.confianza_media_km,
    )


def _registrar_nucleo(c: Contenedor, r: Repos) -> None:
    config = c.config
    reglas = reglas_desde(config)
    ajuste = AjusteENSO(
        factor_por_defecto=config.enso_factor, ventana_meses=config.enso_ventana_meses
    )
    invalidar = Invalidador(c.cache, r.cdn, config.url_publica_api)
    precalcular = PrecalcularMapa(
        r.estaciones, r.modelos, r.predicciones, r.geografia, r.mapa,
        InterpoladorIDW(potencia=config.idw_potencia), reglas, c.reloj,
    )  # fmt: skip
    generar = GenerarPredicciones(
        r.estaciones, r.mediciones, r.modelos, r.predicciones, r.enso, r.predictores,
        ajuste, reglas, precalcular, invalidar,
    )  # fmt: skip
    c.extras.update(
        repos=r,
        reglas=reglas,
        ajuste_enso=ajuste,
        invalidar=invalidar,
        precalcular_mapa=precalcular,
        generar_predicciones=generar,
        cargar_datos=CargarDatos(r.estaciones, r.mediciones, CalculadorSPIGammaMLE(), generar, invalidar, reglas),
        registrar_enso=RegistrarENSO(r.enso, r.modelos, r.predicciones, ajuste, reglas, precalcular, invalidar),
        modelos_servicio=ServicioModelos(
            r.modelos, r.predictores, r.predicciones, r.mediciones, r.estaciones, c.reloj, generar, invalidar
        ),
        consultas=ServicioConsultas(
            r.estaciones, r.mediciones, r.predicciones, r.modelos, r.mapa, r.geografia, r.enso, c.cache,
            TTLs(config.cache_ttl_estaciones, config.cache_ttl_spi, config.cache_ttl_predicciones, config.cache_ttl_mapa),
        ),
    )  # fmt: skip


def _registrar_negocio(
    c: Contenedor, planes: Any, suscripciones: Any, pagos: Any, notificaciones: Any, bloqueo: Any
) -> None:
    """M2/M3: suscripciones, pagos (FakePago / Mercado Pago sandbox), alertas y métricas."""
    from qhawai.adaptadores.salida.pagos import FakePago, MercadoPagoSandbox
    from qhawai.aplicacion.casos_uso.suscripciones import ServicioPagos, ServicioSuscripciones

    config = c.config
    proveedores: dict[str, Any] = {}
    if config.pago_proveedor == "fake" or config.es_dev:
        proveedores["fake"] = FakePago(config.fake_pago_secreto, config.url_publica_api)
    if config.mp_access_token:
        proveedores["mercadopago"] = MercadoPagoSandbox(
            config.mp_access_token,
            config.mp_webhook_secreto,
            config.url_publica_api,
            config.url_frontend,
        )
    servicio_pagos = ServicioPagos(pagos, planes, proveedores, config.pago_proveedor, c.reloj)
    r = c.extras["repos"]
    servicio = ServicioSuscripciones(
        planes, suscripciones, c.auth.usuarios, r.geografia, servicio_pagos, notificaciones, c.notificador,
        r.modelos, r.mapa, bloqueo, c.reloj, config.corte_alerta,
    )  # fmt: skip
    c.precalcular_mapa.al_terminar.append(servicio.notificar_alertas)
    c.extras.update(
        planes=planes, suscripciones=servicio, pagos=servicio_pagos, repo_pagos=pagos,
        notificaciones=notificaciones, proveedores_pago=proveedores,
    )  # fmt: skip


def registrar_modulos_sql(contenedor: Contenedor, motor: Engine) -> None:
    from qhawai.adaptadores.salida.cliente_ml import ClienteMLHttp
    from qhawai.adaptadores.salida.sql.repo_datos import (
        EnsoSQL,
        EstacionesSQL,
        GeografiaSQL,
        MapaSQL,
        MedicionesSQL,
        ModelosSQL,
        PrediccionesSQL,
    )
    from qhawai.adaptadores.salida.transversales import CdnNulo

    config = contenedor.config
    cdn: Any = CdnNulo()
    if config.cf_api_token and config.cf_zona_id:
        from qhawai.adaptadores.salida.cdn import CdnCloudflare

        cdn = CdnCloudflare(config.cf_api_token, config.cf_zona_id)
    predictores = {
        "estandar": ClienteMLHttp(
            config.ml_url_estandar, config.ml_token_interno, config.ml_timeout_s
        ),
        "mejor": ClienteMLHttp(config.ml_url_mejor, config.ml_token_interno, config.ml_timeout_s),
    }
    repos = Repos(
        EstacionesSQL(motor), MedicionesSQL(motor), ModelosSQL(motor), PrediccionesSQL(motor),
        EnsoSQL(motor), GeografiaSQL(motor), MapaSQL(motor), predictores, cdn,
    )  # fmt: skip
    _registrar_nucleo(contenedor, repos)
    contenedor.extras["verificar_dependencias"] = lambda: _verificar(contenedor, motor, predictores)
    from qhawai.adaptadores.salida.sql.repo_negocio import (
        BloqueoPostgres,
        NotificacionesSQL,
        PagosSQL,
        PlanesSQL,
        SuscripcionesSQL,
    )

    planes, suscripciones = PlanesSQL(motor), SuscripcionesSQL(motor)
    _registrar_negocio(
        contenedor,
        planes,
        suscripciones,
        PagosSQL(motor, suscripciones, planes),
        NotificacionesSQL(motor),
        BloqueoPostgres(motor),
    )


def _verificar(c: Contenedor, motor: Engine, predictores: dict[str, Any]) -> dict[str, str]:
    from sqlalchemy import text

    estado: dict[str, str] = {}
    try:
        with motor.connect() as conn:
            conn.execute(text("SELECT 1"))
        estado["postgres"] = "ok"
    except Exception:
        estado["postgres"] = "caido"
    try:
        c.extras["redis"].ping()
        estado["redis"] = "ok"
    except Exception:
        estado["redis"] = "caido"
    asignadas = {}
    if estado["postgres"] == "ok":
        asignadas = c.extras["repos"].modelos.asignaciones()
    for ranura, predictor in predictores.items():
        try:
            info = predictor.info()
            esperado = asignadas.get(ranura)
            estado[f"ml_{ranura}"] = (
                "ok" if not esperado or esperado.version == info.version else "desincronizado"
            )
        except Exception:
            estado[f"ml_{ranura}"] = "caido"
    return estado


def registrar_modulos_memoria(contenedor: Contenedor) -> None:
    from qhawai.adaptadores.salida.memoria_datos import (
        EnsoMemoria,
        EstacionesMemoria,
        GeografiaMemoria,
        MapaMemoria,
        MedicionesMemoria,
        ModelosMemoria,
        PrediccionesMemoria,
        PredictorFalso,
    )
    from qhawai.adaptadores.salida.transversales import CdnNulo

    repos = Repos(
        EstacionesMemoria.desde_seed(), MedicionesMemoria(), ModelosMemoria(), PrediccionesMemoria(),
        EnsoMemoria(), GeografiaMemoria(resolucion=0.1), MapaMemoria(),
        {"estandar": PredictorFalso("ejemplo-arbol"), "mejor": PredictorFalso("ejemplo-logistica", sesgo=0.3)},
        CdnNulo(),
    )  # fmt: skip
    _registrar_nucleo(contenedor, repos)
    from qhawai.adaptadores.salida.memoria_negocio import (
        BloqueoMemoria,
        NotificacionesMemoria,
        PagosMemoria,
        PlanesCompuestos,
        PlanesMemoria,
        SuscripcionesMemoria,
    )

    planes, suscripciones = PlanesMemoria.desde_seed(), SuscripcionesMemoria()
    _registrar_negocio(
        contenedor,
        planes,
        suscripciones,
        PagosMemoria(suscripciones, planes),
        NotificacionesMemoria(),
        BloqueoMemoria(),
    )
    # Permisos: primero los planes asignados a mano en pruebas, luego las suscripciones reales.
    contenedor.auth.planes = PlanesCompuestos(
        contenedor.extras["planes_memoria"], contenedor.suscripciones
    )
