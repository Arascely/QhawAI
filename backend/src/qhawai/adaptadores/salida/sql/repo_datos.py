"""Repositorios SQL del núcleo (estaciones, mediciones, SPI), modelos, predicciones, ENSO y mapa."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from functools import cached_property
from typing import Any

from qhawai_features.mes import Mes
from qhawai_features.spi import ParametrosSPI, categoria_spi
from sqlalchemy import Engine, Text, and_, cast, delete, func, literal, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import IntegrityError

from qhawai.adaptadores.salida.sql import tablas as t
from qhawai.aplicacion.puertos import EstacionDTO, PuntoSPI
from qhawai.aplicacion.puertos_datos import (
    CeldaDTO,
    DiaMedido,
    FeatureModelo,
    InfoModelo,
    ModeloAsignado,
    PrediccionRegistro,
    RegistroCarga,
    ResultadoEstacion,
    RiesgoZona,
    VersionModelo,
    ZonaDTO,
)
from qhawai.dominio.errores import Conflicto
from qhawai.dominio.riesgo import CondicionENSO

LOTE = 1000


def _mes(d: date | None) -> Mes | None:
    return Mes.de_fecha(d) if d else None


def _f(valor: Any) -> float | None:
    return None if valor is None else float(valor)


def _lotes(filas: list[dict], n: int = LOTE) -> Iterable[list[dict]]:
    for i in range(0, len(filas), n):
        yield filas[i : i + n]


# ───────────────────────────── Estaciones ─────────────────────────────


def _estacion(f) -> EstacionDTO:
    return EstacionDTO(
        f.id, f.codigo, f.nombre, f.provincia, f.distrito, f.distrito_ubigeo,
        float(f.latitud), float(f.longitud), float(f.altitud_m),
    )  # fmt: skip


class EstacionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def listar_activas(self) -> list[EstacionDTO]:
        with self.motor.connect() as c:
            filas = c.execute(
                select(t.estacion).where(t.estacion.c.activa).order_by(t.estacion.c.id)
            ).all()
        return [_estacion(f) for f in filas]

    def por_id(self, estacion_id: int) -> EstacionDTO | None:
        with self.motor.connect() as c:
            f = c.execute(select(t.estacion).where(t.estacion.c.id == estacion_id)).first()
        return _estacion(f) if f else None

    def por_codigos(self, codigos: Iterable[str]) -> dict[str, EstacionDTO]:
        lista = list(set(codigos))
        if not lista:
            return {}
        with self.motor.connect() as c:
            filas = c.execute(
                select(t.estacion).where(and_(t.estacion.c.codigo.in_(lista), t.estacion.c.activa))
            ).all()
        return {f.codigo: _estacion(f) for f in filas}


# ───────────────────────────── Mediciones y SPI ─────────────────────────────


class MedicionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def carga_por_hash(self, sha256: str) -> int | None:
        with self.motor.connect() as c:
            return c.execute(
                select(t.carga_datos.c.id).where(t.carga_datos.c.sha256 == sha256)
            ).scalar()

    def diarios(self, estacion_id: int) -> dict[date, DiaMedido]:
        d = t.medicion_diaria
        with self.motor.connect() as c:
            filas = c.execute(
                select(
                    d.c.fecha, d.c.precipitacion_mm, d.c.temp_max_c, d.c.temp_min_c, d.c.humedad_rel
                ).where(d.c.estacion_id == estacion_id)
            ).all()
        return {
            f.fecha: DiaMedido(
                _f(f.precipitacion_mm), _f(f.temp_max_c), _f(f.temp_min_c), _f(f.humedad_rel)
            )
            for f in filas
        }

    def parametros(self, estacion_id: int) -> dict[int, dict[int, ParametrosSPI]]:
        p = t.parametro_spi
        with self.motor.connect() as c:
            filas = c.execute(select(p).where(p.c.estacion_id == estacion_id)).all()
        resultado: dict[int, dict[int, ParametrosSPI]] = {}
        for f in filas:
            resultado.setdefault(f.escala, {})[f.mes_calendario] = ParametrosSPI(
                f.escala, f.mes_calendario, f.alfa, f.beta, f.prob_cero, f.n_muestras
            )
        return resultado

    def aplicar_carga(
        self, registro: RegistroCarga, resultados: Sequence[ResultadoEstacion]
    ) -> int:
        with self.motor.begin() as c:  # una sola transacción (CU-06 paso 5)
            carga_id = c.execute(
                t.carga_datos.insert()
                .values(
                    usuario_id=registro.usuario_id,
                    nombre_archivo=registro.nombre_archivo,
                    sha256=registro.sha256,
                    filas_leidas=registro.filas_leidas,
                    filas_insertadas=registro.filas_insertadas,
                    filas_actualizadas=registro.filas_actualizadas,
                    filas_rechazadas=registro.filas_rechazadas,
                    valores_nulos=registro.valores_nulos,
                    meses_recalculados=registro.meses_recalculados,
                    meses_nulos=registro.meses_nulos,
                )
                .returning(t.carga_datos.c.id)
            ).scalar_one()
            for r in resultados:
                diarios = [
                    {"estacion_id": r.estacion_id, "fecha": f, "precipitacion_mm": d.precipitacion_mm,
                     "temp_max_c": d.temp_max_c, "temp_min_c": d.temp_min_c, "humedad_rel": d.humedad_rel,
                     "carga_id": carga_id}
                    for f, d in r.diarios.items()
                ]  # fmt: skip
                for lote in _lotes(diarios):
                    stmt = insert(t.medicion_diaria).values(lote)
                    c.execute(stmt.on_conflict_do_update(
                        index_elements=["estacion_id", "fecha"],
                        set_={k: stmt.excluded[k] for k in ("precipitacion_mm", "temp_max_c", "temp_min_c",
                                                             "humedad_rel", "carga_id")}
                        | {"actualizado_en": func.now()},
                    ))  # fmt: skip
                # Solo los meses que trae esta carga (los demás no cambian y conservan su origen).
                tocados = {Mes.de_fecha(f) for f in r.diarios}
                mensual = [
                    {"estacion_id": r.estacion_id, "fecha": m.primer_dia(), "precipitacion_mm": v.precipitacion_mm,
                     "dias_validos": v.dias_validos, "dias_en_mes": v.dias_en_mes, "origen": r.origen}
                    for m, v in r.mensual.items() if m in tocados
                ]  # fmt: skip
                for lote in _lotes(mensual):
                    stmt = insert(t.medicion_mensual).values(lote)
                    c.execute(stmt.on_conflict_do_update(
                        index_elements=["estacion_id", "fecha"],
                        set_={k: stmt.excluded[k] for k in ("precipitacion_mm", "dias_validos", "dias_en_mes", "origen")}
                        | {"actualizado_en": func.now()},
                    ))  # fmt: skip
                if r.parametros is not None:
                    c.execute(
                        delete(t.parametro_spi).where(
                            t.parametro_spi.c.estacion_id == r.estacion_id
                        )
                    )
                    params = [
                        {"estacion_id": r.estacion_id, "escala": p.escala, "mes_calendario": p.mes_calendario,
                         "alfa": p.alfa, "beta": p.beta, "prob_cero": p.prob_cero, "n_muestras": p.n_muestras,
                         "periodo_desde": date(1993, 1, 1), "periodo_hasta": date(2014, 12, 1)}
                        for por_mes in r.parametros.values() for p in por_mes.values()
                    ]  # fmt: skip
                    if params:
                        c.execute(t.parametro_spi.insert(), params)
                c.execute(delete(t.spi).where(t.spi.c.estacion_id == r.estacion_id))
                spi = [
                    {"estacion_id": r.estacion_id, "escala": e, "fecha": m.primer_dia(), "valor": v,
                     "categoria": categoria_spi(v)}
                    for e, serie in r.spi.items() for m, v in serie.items()
                ]  # fmt: skip
                for lote in _lotes(spi):
                    c.execute(t.spi.insert(), lote)
        return carga_id

    def guardar_parametros(
        self, estacion_id: int, parametros: Mapping[int, Mapping[int, ParametrosSPI]], periodo: str
    ) -> None:
        desde, hasta = (int(a) for a in periodo.split("-"))
        filas = [
            {"estacion_id": estacion_id, "escala": p.escala, "mes_calendario": p.mes_calendario,
             "alfa": p.alfa, "beta": p.beta, "prob_cero": p.prob_cero, "n_muestras": p.n_muestras,
             "periodo_desde": date(desde, 1, 1), "periodo_hasta": date(hasta, 12, 1)}
            for por_mes in parametros.values() for p in por_mes.values()
        ]  # fmt: skip
        with self.motor.begin() as c:
            c.execute(delete(t.parametro_spi).where(t.parametro_spi.c.estacion_id == estacion_id))
            if filas:
                c.execute(t.parametro_spi.insert(), filas)

    def meses_cargados(self, estacion_id: int) -> dict[Mes, str]:
        m = t.medicion_mensual
        with self.motor.connect() as c:
            filas = c.execute(
                select(m.c.fecha, m.c.origen).where(m.c.estacion_id == estacion_id)
            ).all()
        return {Mes.de_fecha(f.fecha): f.origen for f in filas}

    def mensual(self, estacion_id: int) -> dict[Mes, float | None]:
        m = t.medicion_mensual
        with self.motor.connect() as c:
            filas = c.execute(
                select(m.c.fecha, m.c.precipitacion_mm).where(m.c.estacion_id == estacion_id)
            ).all()
        return {Mes.de_fecha(f.fecha): _f(f.precipitacion_mm) for f in filas}

    def spi_serie(self, estacion_id: int, escala: int) -> dict[Mes, float]:
        s = t.spi
        with self.motor.connect() as c:
            filas = c.execute(
                select(s.c.fecha, s.c.valor).where(
                    and_(s.c.estacion_id == estacion_id, s.c.escala == escala)
                )
            ).all()
        return {Mes.de_fecha(f.fecha): float(f.valor) for f in filas}

    def obtener_spi(
        self, estacion_id: int, escala: int, desde: date, hasta: date
    ) -> list[PuntoSPI]:
        s = t.spi
        with self.motor.connect() as c:
            filas = c.execute(
                select(s.c.fecha, s.c.valor, s.c.categoria)
                .where(
                    and_(
                        s.c.estacion_id == estacion_id,
                        s.c.escala == escala,
                        s.c.fecha.between(desde, hasta),
                    )
                )
                .order_by(s.c.fecha)
            ).all()
        return [PuntoSPI(f.fecha, float(f.valor), f.categoria) for f in filas]


# ───────────────────────────── Modelos (M7) ─────────────────────────────


def _features(dato: Any) -> tuple[tuple[FeatureModelo, ...], str]:
    if not dato:
        return (), "t"
    columnas = dato.get("columnas", dato) if isinstance(dato, dict) else dato
    return tuple(FeatureModelo(f["columna"], f["canonico"]) for f in columnas), (
        dato.get("mes_ciclico", "t") if isinstance(dato, dict) else "t"
    )


class ModelosSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def asignaciones(self) -> dict[str, ModeloAsignado]:
        a, m = t.asignacion_modelo, t.modelo_version
        with self.motor.connect() as c:
            filas = c.execute(select(a.c.ranura, m).join(m, m.c.id == a.c.modelo_version_id)).all()
        resultado = {}
        for f in filas:
            features, mes_ciclico = _features(f.features)
            resultado[f.ranura] = ModeloAsignado(
                f.id,
                f.version,
                f.ranura,
                features,
                float(f.umbral or 0.5),
                mes_ciclico,
                f.sha256_artefacto,
            )
        return resultado

    def _version(self, f, ranuras: tuple[str, ...]) -> VersionModelo:
        features, mes_ciclico = _features(f.features)
        return VersionModelo(
            f.id, f.version, f.sha256_artefacto, f.sha256_metadatos, f.estado, f.registrado_en,
            f.algoritmo, features, _f(f.umbral), f.metricas, mes_ciclico, ranuras,
        )  # fmt: skip

    def _ranuras(self) -> dict[int, tuple[str, ...]]:
        with self.motor.connect() as c:
            filas = c.execute(select(t.asignacion_modelo)).all()
        por_id: dict[int, tuple[str, ...]] = {}
        for f in filas:
            por_id[f.modelo_version_id] = (*por_id.get(f.modelo_version_id, ()), f.ranura)
        return por_id

    def por_version(self, version: str) -> VersionModelo | None:
        with self.motor.connect() as c:
            f = c.execute(
                select(t.modelo_version).where(t.modelo_version.c.version == version)
            ).first()
        return self._version(f, self._ranuras().get(f.id, ())) if f else None

    def listar(self) -> list[VersionModelo]:
        ranuras = self._ranuras()
        with self.motor.connect() as c:
            filas = c.execute(
                select(t.modelo_version).order_by(t.modelo_version.c.registrado_en.desc())
            ).all()
        return [self._version(f, ranuras.get(f.id, ())) for f in filas]

    def registrar(
        self,
        version: str,
        sha256_artefacto: str,
        sha256_metadatos: str,
        usuario_id: uuid.UUID | None,
    ) -> VersionModelo:
        try:
            with self.motor.begin() as c:
                c.execute(
                    t.modelo_version.insert().values(
                        version=version,
                        sha256_artefacto=sha256_artefacto,
                        sha256_metadatos=sha256_metadatos,
                        registrado_por=usuario_id,
                    )
                )
        except IntegrityError as error:
            raise Conflicto("la versión ya está registrada") from error
        return self.por_version(version)  # type: ignore[return-value]

    def asignar(
        self,
        ranura: str,
        version: VersionModelo,
        info: InfoModelo,
        usuario_id: uuid.UUID | None,
        ahora: datetime,
    ) -> None:
        m, a, h = t.modelo_version, t.asignacion_modelo, t.asignacion_modelo_historial
        features = {"columnas": [{"columna": f.columna, "canonico": f.canonico} for f in info.features],
                    "mes_ciclico": info.mes_ciclico}  # fmt: skip
        with self.motor.begin() as c:
            c.execute(
                update(m)
                .where(m.c.id == version.id)
                .values(
                    algoritmo=info.algoritmo,
                    features=features,
                    umbral=info.umbral,
                    # Las métricas del reentrenamiento (guardar_detalle) tienen prioridad.
                    metricas=func.coalesce(m.c.metricas, cast(info.metricas or None, JSONB)),
                    estado="en_uso",
                )
            )
            c.execute(
                update(h).where(and_(h.c.ranura == ranura, h.c.hasta.is_(None))).values(hasta=ahora)
            )
            c.execute(h.insert().values(ranura=ranura, modelo_version_id=version.id, desde=ahora))
            stmt = insert(a).values(
                ranura=ranura,
                modelo_version_id=version.id,
                asignado_por=usuario_id,
                asignado_en=ahora,
            )
            c.execute(stmt.on_conflict_do_update(index_elements=["ranura"], set_={
                "modelo_version_id": version.id, "asignado_por": usuario_id, "asignado_en": ahora}))  # fmt: skip
            c.execute(
                update(m)
                .where(and_(m.c.estado == "en_uso", m.c.id.not_in(select(a.c.modelo_version_id))))
                .values(estado="retirado")
            )

    def guardar_detalle(
        self,
        version: str,
        algoritmo: str,
        umbral: float,
        features: Sequence[str],
        metricas: Mapping[str, Any],
    ) -> None:
        m = t.modelo_version
        columnas = {
            "columnas": [{"columna": f, "canonico": f} for f in features],
            "mes_ciclico": "t",
        }
        with self.motor.begin() as c:
            c.execute(update(m).where(m.c.version == version).values(
                algoritmo=algoritmo, umbral=umbral, features=columnas, metricas=dict(metricas)))  # fmt: skip


# ───────────────────────────── Predicciones ─────────────────────────────


def _prediccion(f) -> PrediccionRegistro:
    return PrediccionRegistro(
        f.estacion_id, f.modelo_version_id, Mes.de_fecha(f.fecha_base), Mes.de_fecha(f.fecha_objetivo),
        float(f.probabilidad_modelo), float(f.riesgo_ajustado), f.ajuste_enso_aplicado, f.condicion_enso,
        _mes(f.mes_enso), float(f.factor_enso), f.es_sequia, f.nivel_riesgo, float(f.umbral),
        f.version, f.creado_en, f.horizonte, f.es_escenario, f.sequia_real, _f(f.spi3_real), f.acierto,
        f.verificado_en,
    )  # fmt: skip


class PrediccionesSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def _base(self, solo_t1: bool = True):
        """Por defecto solo horizonte 1: el mapa, las alertas y el historial usan la predicción real."""
        p, m = t.prediccion, t.modelo_version
        consulta = select(p, m.c.version).join(m, m.c.id == p.c.modelo_version_id)
        return consulta.where(p.c.horizonte == 1) if solo_t1 else consulta

    def guardar(self, predicciones: Sequence[PrediccionRegistro]) -> None:
        p, al = t.prediccion, t.alerta
        with self.motor.begin() as c:
            for r in predicciones:
                valores = {
                    "estacion_id": r.estacion_id, "modelo_version_id": r.modelo_version_id,
                    "fecha_base": r.fecha_base.primer_dia(), "fecha_objetivo": r.fecha_objetivo.primer_dia(),
                    "probabilidad_modelo": r.probabilidad_modelo, "riesgo_ajustado": r.riesgo_ajustado,
                    "ajuste_enso_aplicado": r.ajuste_enso_aplicado, "condicion_enso": r.condicion_enso,
                    "mes_enso": r.mes_enso.primer_dia() if r.mes_enso else None, "factor_enso": r.factor_enso,
                    "es_sequia": r.es_sequia, "nivel_riesgo": r.nivel_riesgo, "umbral": r.umbral,
                    "horizonte": r.horizonte, "es_escenario": r.es_escenario,
                }  # fmt: skip
                stmt = insert(p).values(**valores)
                pid = c.execute(
                    stmt.on_conflict_do_update(
                        index_elements=[
                            "estacion_id",
                            "fecha_objetivo",
                            "modelo_version_id",
                            "horizonte",
                        ],
                        set_={k: stmt.excluded[k] for k in valores}
                        | {
                            "actualizado_en": func.now(),
                            # Si ya estaba verificada, el acierto se recalcula con la nueva clase.
                            "acierto": stmt.excluded.es_sequia == p.c.sequia_real,
                        },
                    ).returning(p.c.id)
                ).scalar_one()
                # Alerta sincronizada con el nivel de riesgo (RF-06); los escenarios no alertan.
                if r.horizonte == 1 and r.nivel_riesgo in ("vigilancia", "alerta"):
                    a = insert(al).values(prediccion_id=pid, estacion_id=r.estacion_id,
                                          fecha_objetivo=r.fecha_objetivo.primer_dia(), nivel=r.nivel_riesgo)  # fmt: skip
                    c.execute(
                        a.on_conflict_do_update(
                            index_elements=["prediccion_id"], set_={"nivel": r.nivel_riesgo}
                        )
                    )
                else:
                    c.execute(delete(al).where(al.c.prediccion_id == pid))

    def por_fecha(self, fecha_objetivo: Mes, modelo_version_id: int) -> list[PrediccionRegistro]:
        p = t.prediccion
        consulta = (
            self._base()
            .where(
                and_(
                    p.c.fecha_objetivo == fecha_objetivo.primer_dia(),
                    p.c.modelo_version_id == modelo_version_id,
                )
            )
            .order_by(p.c.estacion_id)
        )
        with self.motor.connect() as c:
            return [_prediccion(f) for f in c.execute(consulta).all()]

    def por_estacion(
        self, estacion_id: int, modelo_version_id: int, limite: int
    ) -> list[PrediccionRegistro]:
        p = t.prediccion
        consulta = (
            self._base()
            .where(and_(p.c.estacion_id == estacion_id, p.c.modelo_version_id == modelo_version_id))
            .order_by(p.c.fecha_objetivo.desc())
            .limit(limite)
        )
        with self.motor.connect() as c:
            return [_prediccion(f) for f in c.execute(consulta).all()]

    def ultima_fecha_objetivo(self, modelo_version_id: int) -> Mes | None:
        p = t.prediccion
        with self.motor.connect() as c:
            return _mes(
                c.execute(
                    select(func.max(p.c.fecha_objetivo)).where(
                        and_(p.c.modelo_version_id == modelo_version_id, p.c.horizonte == 1)
                    )
                ).scalar()
            )

    def en_ventana(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]:
        p = t.prediccion
        consulta = self._base().where(
            p.c.fecha_objetivo.between(desde.primer_dia(), hasta.primer_dia())
        )
        with self.motor.connect() as c:
            return [_prediccion(f) for f in c.execute(consulta).all()]

    def ultimas_por_estacion(self, modelo_version_id: int) -> dict[int, PrediccionRegistro]:
        p = t.prediccion
        consulta = (
            self._base()
            .where(p.c.modelo_version_id == modelo_version_id)
            .order_by(p.c.estacion_id, p.c.fecha_objetivo.desc())
            .distinct(p.c.estacion_id)
        )
        with self.motor.connect() as c:
            return {f.estacion_id: _prediccion(f) for f in c.execute(consulta).all()}

    def escenarios(self, modelo_version_id: int) -> list[PrediccionRegistro]:
        p = t.prediccion
        ultimas = (
            select(p.c.estacion_id, func.max(p.c.fecha_base).label("base"))
            .where(and_(p.c.modelo_version_id == modelo_version_id, p.c.horizonte == 1))
            .group_by(p.c.estacion_id)
            .subquery()
        )
        consulta = (
            self._base(solo_t1=False)
            .join(ultimas, and_(ultimas.c.estacion_id == p.c.estacion_id, ultimas.c.base == p.c.fecha_base))
            .where(and_(p.c.modelo_version_id == modelo_version_id, p.c.horizonte > 1))
            .order_by(p.c.estacion_id, p.c.horizonte)
        )  # fmt: skip
        with self.motor.connect() as c:
            return [_prediccion(f) for f in c.execute(consulta).all()]

    def verificar(
        self, estacion_id: int, fecha_objetivo: Mes, spi3_real: float, ahora: datetime
    ) -> int:
        p = t.prediccion
        real = spi3_real <= -1.0
        with self.motor.begin() as c:
            return c.execute(
                update(p)
                .where(and_(p.c.estacion_id == estacion_id, p.c.fecha_objetivo == fecha_objetivo.primer_dia()))
                .values(sequia_real=real, spi3_real=spi3_real, acierto=p.c.es_sequia == real, verificado_en=ahora)
            ).rowcount  # fmt: skip

    def verificadas(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]:
        p = t.prediccion
        consulta = (
            self._base(solo_t1=False)
            .where(and_(p.c.verificado_en.is_not(None),
                        p.c.fecha_objetivo.between(desde.primer_dia(), hasta.primer_dia())))
            .order_by(p.c.fecha_objetivo, p.c.estacion_id, p.c.horizonte)
        )  # fmt: skip
        with self.motor.connect() as c:
            return [_prediccion(f) for f in c.execute(consulta).all()]


# ───────────────────────────── ENSO (M4) ─────────────────────────────


class EnsoSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def todos(self) -> dict[Mes, CondicionENSO]:
        with self.motor.connect() as c:
            filas = c.execute(select(t.estado_enso.c.mes, t.estado_enso.c.condicion)).all()
        return {Mes.de_fecha(f.mes): CondicionENSO(f.condicion) for f in filas}

    def listar(self, desde: Mes, hasta: Mes) -> list[dict[str, Any]]:
        e = t.estado_enso
        with self.motor.connect() as c:
            filas = c.execute(
                select(e)
                .where(e.c.mes.between(desde.primer_dia(), hasta.primer_dia()))
                .order_by(e.c.mes.desc())
            ).all()
        return [
            {"mes": str(Mes.de_fecha(f.mes)), "condicion": f.condicion, "valor_icen": _f(f.valor_icen),
             "fuente": f.fuente, "comunicado": f.comunicado, "url_fuente": f.url_fuente,
             "actualizado_en": f.actualizado_en.isoformat()}
            for f in filas
        ]  # fmt: skip

    def guardar(self, mes: Mes, datos: Mapping[str, Any], usuario_id: uuid.UUID | None) -> None:
        valores = {
            "mes": mes.primer_dia(), "condicion": datos["condicion"], "valor_icen": datos.get("valor_icen"),
            "fuente": datos.get("fuente") or "ICEN - ENFEN", "comunicado": datos.get("comunicado"),
            "url_fuente": datos.get("url_fuente"), "registrado_por": usuario_id,
        }  # fmt: skip
        stmt = insert(t.estado_enso).values(**valores)
        with self.motor.begin() as c:
            c.execute(stmt.on_conflict_do_update(
                index_elements=["mes"],
                set_={k: stmt.excluded[k] for k in valores if k != "mes"} | {"actualizado_en": func.now()},
            ))  # fmt: skip

    def eliminar(self, mes: Mes) -> bool:
        with self.motor.begin() as c:
            return (
                c.execute(
                    delete(t.estado_enso).where(t.estado_enso.c.mes == mes.primer_dia())
                ).rowcount
                == 1
            )


# ───────────────────────────── Geografía y mapa (M5) ─────────────────────────────


class GeografiaSQL:
    """Datos estáticos: se leen una vez por proceso (cambian solo al recargar límites)."""

    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    @cached_property
    def _celdas(self) -> tuple[float, list[CeldaDTO]]:
        g = t.celda_grilla
        with self.motor.connect() as c:
            filas = c.execute(
                select(
                    g.c.id,
                    g.c.fila,
                    g.c.columna,
                    g.c.lon,
                    g.c.lat,
                    g.c.distrito_ubigeo,
                    g.c.resolucion,
                )
            ).all()
        resolucion = float(filas[0].resolucion) if filas else 0.05
        return resolucion, [
            CeldaDTO(f.id, f.fila, f.columna, f.lon, f.lat, f.distrito_ubigeo) for f in filas
        ]

    def celdas(self) -> tuple[float, list[CeldaDTO]]:
        return self._celdas

    def _zonas(self, tabla, con_provincia: bool) -> list[ZonaDTO]:
        cols = [
            tabla.c.ubigeo, tabla.c.nombre, tabla.c.area_km2,
            func.ST_Y(tabla.c.punto_interior).label("lat"), func.ST_X(tabla.c.punto_interior).label("lon"),
            func.ST_AsGeoJSON(tabla.c.geom_simplificada, 5).label("geo"),
        ]  # fmt: skip
        consulta = select(*cols)
        if con_provincia:
            consulta = select(
                *cols, tabla.c.provincia_ubigeo, t.provincia.c.nombre.label("provincia")
            ).join(t.provincia, t.provincia.c.ubigeo == tabla.c.provincia_ubigeo)
        with self.motor.connect() as c:
            filas = c.execute(consulta.order_by(tabla.c.ubigeo)).all()
        return [
            ZonaDTO(f.ubigeo, f.nombre, getattr(f, "provincia_ubigeo", None),
                    getattr(f, "provincia", f.nombre), float(f.area_km2), f.lat, f.lon, json.loads(f.geo))
            for f in filas
        ]  # fmt: skip

    @cached_property
    def _distritos(self) -> list[ZonaDTO]:
        return self._zonas(t.distrito, True)

    @cached_property
    def _provincias(self) -> list[ZonaDTO]:
        return self._zonas(t.provincia, False)

    def distritos(self) -> list[ZonaDTO]:
        return self._distritos

    def provincias(self) -> list[ZonaDTO]:
        return self._provincias


def _zona(f, nombre: str = "", provincia: str | None = None) -> RiesgoZona:
    return RiesgoZona(
        f.ubigeo, f.nivel_zona, nombre, provincia, float(f.probabilidad_modelo), float(f.riesgo_ajustado),
        _f(f.riesgo_max), f.nivel_riesgo, f.confianza, float(f.distancia_km), f.estacion_cercana_id,
        getattr(f, "estacion_nombre", ""), f.ajuste_enso_aplicado,
    )  # fmt: skip


class MapaSQL:
    def __init__(self, motor: Engine) -> None:
        self.motor = motor

    def guardar_capas(
        self,
        fecha_objetivo: Mes,
        modelo_version_id: int,
        capas: Mapping[str, tuple[str, str]],
        zonas: Sequence[RiesgoZona],
    ) -> None:
        fecha = fecha_objetivo.primer_dia()
        with self.motor.begin() as c:
            for tipo, (contenido, etag) in capas.items():
                stmt = insert(t.capa_mapa).values(
                    tipo=tipo, fecha_objetivo=fecha, modelo_version_id=modelo_version_id,
                    # El texto ya es JSON: se pasa como Text para que PostgreSQL lo parsee (con
                    # cast(str, JSONB) SQLAlchemy lo serializaría otra vez y quedaría un string JSON).
                    contenido=cast(literal(contenido, Text()), JSONB), etag=etag,
                )  # fmt: skip
                c.execute(stmt.on_conflict_do_update(
                    index_elements=["tipo", "fecha_objetivo", "modelo_version_id"],
                    set_={"contenido": stmt.excluded.contenido, "etag": stmt.excluded.etag, "generado_en": func.now()},
                ))  # fmt: skip
            for z in zonas:
                valores = {
                    "ubigeo": z.ubigeo, "nivel_zona": z.nivel_zona, "fecha_objetivo": fecha,
                    "modelo_version_id": modelo_version_id, "probabilidad_modelo": z.probabilidad_modelo,
                    "riesgo_ajustado": z.riesgo_ajustado, "riesgo_max": z.riesgo_max, "nivel_riesgo": z.nivel_riesgo,
                    "confianza": z.confianza, "distancia_km": z.distancia_km,
                    "estacion_cercana_id": z.estacion_cercana_id, "ajuste_enso_aplicado": z.ajuste_enso_aplicado,
                }  # fmt: skip
                stmt = insert(t.riesgo_zona).values(**valores)
                c.execute(stmt.on_conflict_do_update(
                    index_elements=["ubigeo", "fecha_objetivo", "modelo_version_id"],
                    set_={k: stmt.excluded[k] for k in valores} | {"calculado_en": func.now()},
                ))  # fmt: skip

    def capa(
        self, tipo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> tuple[str, str] | None:
        m = t.capa_mapa
        with self.motor.connect() as c:
            f = c.execute(
                select(text("contenido::text AS contenido"), m.c.etag)
                .select_from(m)
                .where(
                    and_(
                        m.c.tipo == tipo,
                        m.c.fecha_objetivo == fecha_objetivo.primer_dia(),
                        m.c.modelo_version_id == modelo_version_id,
                    )
                )
            ).first()
        return (f.contenido, f.etag) if f else None

    def ultima_fecha(self, modelo_version_id: int) -> Mes | None:
        m = t.capa_mapa
        with self.motor.connect() as c:
            return _mes(
                c.execute(
                    select(func.max(m.c.fecha_objetivo)).where(
                        m.c.modelo_version_id == modelo_version_id
                    )
                ).scalar()
            )

    def riesgo_zona(
        self, ubigeo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> RiesgoZona | None:
        r, e = t.riesgo_zona, t.estacion
        with self.motor.connect() as c:
            f = c.execute(
                select(r, e.c.nombre.label("estacion_nombre"))
                .join(e, e.c.id == r.c.estacion_cercana_id, isouter=True)
                .where(and_(r.c.ubigeo == ubigeo, r.c.fecha_objetivo == fecha_objetivo.primer_dia(),
                            r.c.modelo_version_id == modelo_version_id))
            ).first()  # fmt: skip
        return _zona(f) if f else None

    def historial_zona(
        self, ubigeo: str, modelo_version_id: int, desde: Mes, hasta: Mes
    ) -> list[tuple[Mes, RiesgoZona]]:
        r = t.riesgo_zona
        with self.motor.connect() as c:
            filas = c.execute(
                select(r).where(and_(
                    r.c.ubigeo == ubigeo, r.c.modelo_version_id == modelo_version_id,
                    r.c.fecha_objetivo.between(desde.primer_dia(), hasta.primer_dia()),
                )).order_by(r.c.fecha_objetivo)
            ).all()  # fmt: skip
        return [(Mes.de_fecha(f.fecha_objetivo), _zona(f)) for f in filas]
