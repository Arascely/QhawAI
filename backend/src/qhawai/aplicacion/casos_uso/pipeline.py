"""Pipeline de datos → SPI → predicciones → mapa (CU-06, CU-07, CU-22, CU-26)."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from qhawai_features.agregacion import ConfigAgregacion, ModoAgregacion, agregar_serie
from qhawai_features.features import (
    AtributosEstacion,
    ConfigFeatures,
    FeatureDesconocida,
    FeatureFaltante,
    MesCiclico,
    construir_features,
)
from qhawai_features.mes import Mes
from qhawai_features.spi import CalculadorSPI, PeriodoCalibracion

from qhawai.aplicacion.puertos import CachePort, CdnPort, EstacionDTO, EstacionRepository, RelojPort
from qhawai.aplicacion.puertos_datos import (
    DiaMedido,
    EnsoRepository,
    GeografiaRepository,
    Instancia,
    LecturaCSV,
    MapaRepository,
    MedicionRepository,
    ModeloAsignado,
    ModeloRepository,
    PrediccionRegistro,
    PrediccionRepository,
    PredictorPort,
    RegistroCarga,
    ResultadoEstacion,
    RiesgoZona,
)
from qhawai.dominio.errores import (
    Conflicto,
    ErrorServicioExterno,
    ErrorValidacion,
    ServicioNoDisponible,
)
from qhawai.dominio.mapa import (
    DatosInsuficientes,
    InterpoladorIDW,
    PuntoRiesgo,
    clasificar_confianza,
    promedio,
    promedio_ponderado,
)
from qhawai.dominio.riesgo import AjusteENSO, CondicionENSO, nivel_riesgo

log = logging.getLogger("qhawai.pipeline")

PREFIJO_CACHE = "qhawai:v1:"
RANURAS = ("estandar", "mejor")
URLS_PUBLICAS = ("/estaciones", "/predicciones", "/mapa/provincias", "/mapa/grilla", "/enso")


@dataclass(frozen=True, slots=True)
class ReglasNegocio:
    corte_alerta: float = 0.7
    calibracion: PeriodoCalibracion = PeriodoCalibracion(Mes(1993, 1), Mes(2014, 12))  # noqa: RUF009 - inmutable
    agregacion: ConfigAgregacion = ConfigAgregacion(0.9, ModoAgregacion.ESCALAR)  # noqa: RUF009 - inmutable
    periodo_util_inicio: date = date(1993, 1, 1)
    max_bytes_csv: int = 10 * 1024 * 1024
    confianza_alta_km: float = 15.0
    confianza_media_km: float = 35.0
    meses_busqueda_fecha_base: int = 12


@dataclass
class Invalidador:
    """Invalida Redis y purga el CDN tras una escritura (RF-15)."""

    cache: CachePort
    cdn: CdnPort
    url_publica: str = ""

    def __call__(self) -> None:
        self.cache.invalidar_prefijo(PREFIJO_CACHE)
        try:
            self.cdn.purgar([f"{self.url_publica}{u}" for u in URLS_PUBLICAS])
        except Exception as error:
            log.warning("no se pudo purgar el CDN: %s", error)


def _sha256(datos: str) -> str:
    return hashlib.sha256(datos.encode()).hexdigest()


def _json(datos: object) -> str:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str)


# ══════════════════════════════ Predicciones (CU-07) ══════════════════════════════


@dataclass(slots=True)
class ResultadoRanura:
    ranura: str
    modelo_version: str
    generadas: int = 0
    omitidas: list[dict[str, object]] = field(default_factory=list)


@dataclass
class GenerarPredicciones:
    estaciones: EstacionRepository
    mediciones: MedicionRepository
    modelos: ModeloRepository
    predicciones: PrediccionRepository
    enso: EnsoRepository
    predictores: Mapping[str, PredictorPort]
    ajuste: AjusteENSO
    reglas: ReglasNegocio
    precalcular: PrecalcularMapa
    invalidar: Callable[[], None]

    def __call__(
        self, estacion_ids: Sequence[int] | None = None, fecha_base: Mes | None = None
    ) -> list[ResultadoRanura]:
        asignaciones = self.modelos.asignaciones()
        if not asignaciones:
            raise Conflicto("no hay ningún modelo asignado a una ranura", tipo="sin-modelo")
        estaciones = [
            e for e in self.estaciones.listar_activas() if not estacion_ids or e.id in estacion_ids
        ]
        series = {e.id: self._series(e.id) for e in estaciones}
        registros_enso = self.enso.todos()
        resultados: list[ResultadoRanura] = []
        fechas: set[Mes] = set()
        vistos: set[int] = set()
        for ranura in RANURAS:
            modelo = asignaciones.get(ranura)
            if modelo is None or modelo.id in vistos:
                continue
            vistos.add(modelo.id)
            r, guardadas = self._predecir_modelo(
                ranura, modelo, estaciones, series, registros_enso, fecha_base
            )
            resultados.append(r)
            fechas |= {p.fecha_objetivo for p in guardadas}
        for fecha in sorted(fechas):
            self.precalcular(fecha)
        self.invalidar()
        return resultados

    def _series(self, estacion_id: int) -> tuple[dict, dict, dict]:
        return (
            self.mediciones.mensual(estacion_id),
            self.mediciones.spi_serie(estacion_id, 3),
            self.mediciones.spi_serie(estacion_id, 6),
        )

    def _predecir_modelo(
        self,
        ranura: str,
        modelo: ModeloAsignado,
        estaciones: Sequence[EstacionDTO],
        series: Mapping[int, tuple[dict, dict, dict]],
        registros_enso: Mapping[Mes, CondicionENSO],
        fecha_base: Mes | None,
    ) -> tuple[ResultadoRanura, list[PrediccionRegistro]]:
        resultado = ResultadoRanura(ranura, modelo.version)
        requeridas = [f.canonico for f in modelo.features]
        config = ConfigFeatures(MesCiclico(modelo.mes_ciclico))
        instancias: list[Instancia] = []
        for e in estaciones:
            precip, spi3, spi6 = series[e.id]
            atributos = AtributosEstacion(e.altitud_m, e.latitud, e.longitud)
            candidatas = [fecha_base] if fecha_base else self._candidatas(precip)
            motivo = "sin datos mensuales"
            for t in candidatas:
                try:
                    feats = construir_features(t, precip, spi3, spi6, atributos, requeridas, config)
                except FeatureFaltante as error:
                    motivo = str(error)
                    continue
                except FeatureDesconocida as error:
                    raise ErrorServicioExterno(str(error), tipo="feature-desconocida") from error
                instancias.append(Instancia(e.id, t, feats))
                break
            else:
                resultado.omitidas.append({"estacion_id": e.id, "motivo": motivo})
        if not instancias:
            return resultado, []
        respuesta = self.predictores[ranura].predecir(instancias)
        if respuesta.modelo_version != modelo.version:
            raise Conflicto(
                f"la ranura {ranura} tiene cargado {respuesta.modelo_version}, se esperaba {modelo.version}",
                tipo="modelo-desincronizado",
            )
        registros = []
        for inferido in respuesta.resultados:
            objetivo = inferido.fecha_base.siguiente()
            ajuste = self.ajuste.aplicar(inferido.probabilidad, objetivo, registros_enso)
            registros.append(
                PrediccionRegistro(
                    estacion_id=inferido.estacion_id,
                    modelo_version_id=modelo.id,
                    fecha_base=inferido.fecha_base,
                    fecha_objetivo=objetivo,
                    probabilidad_modelo=round(inferido.probabilidad, 4),
                    riesgo_ajustado=ajuste.riesgo_ajustado,
                    ajuste_enso_aplicado=ajuste.aplicado,
                    condicion_enso=ajuste.condicion.value,
                    mes_enso=ajuste.mes_enso,
                    factor_enso=ajuste.factor,
                    es_sequia=inferido.probabilidad >= respuesta.umbral,
                    nivel_riesgo=nivel_riesgo(
                        ajuste.riesgo_ajustado, respuesta.umbral, self.reglas.corte_alerta
                    ).value,
                    umbral=respuesta.umbral,
                    modelo_version=modelo.version,
                )
            )
        self.predicciones.guardar(registros)
        resultado.generadas = len(registros)
        return resultado, registros

    def _candidatas(self, precip: Mapping[Mes, float | None]) -> list[Mes]:
        if not precip:
            return []
        ultimo = max(precip)
        return [ultimo.anterior(i) for i in range(self.reglas.meses_busqueda_fecha_base)]


# ══════════════════════════════ Mapa (CU-26) ══════════════════════════════


@dataclass
class PrecalcularMapa:
    estaciones: EstacionRepository
    modelos: ModeloRepository
    predicciones: PrediccionRepository
    geografia: GeografiaRepository
    mapa: MapaRepository
    idw: InterpoladorIDW
    reglas: ReglasNegocio
    reloj: RelojPort
    al_terminar: list[Callable[[Mes], None]] = field(default_factory=list)

    def __call__(self, fecha_objetivo: Mes) -> int:
        asignaciones = self.modelos.asignaciones()
        estaciones = {e.id: e for e in self.estaciones.listar_activas()}
        capas = 0
        vistos: set[int] = set()
        for ranura in RANURAS:
            modelo = asignaciones.get(ranura)
            if modelo is None or modelo.id in vistos:
                continue
            vistos.add(modelo.id)
            capas += self._precalcular_modelo(fecha_objetivo, ranura, modelo, estaciones)
        for callback in self.al_terminar:
            callback(fecha_objetivo)
        return capas

    def _precalcular_modelo(
        self, fecha: Mes, ranura: str, modelo: ModeloAsignado, estaciones: Mapping[int, EstacionDTO]
    ) -> int:
        preds = [
            p for p in self.predicciones.por_fecha(fecha, modelo.id) if p.estacion_id in estaciones
        ]
        puntos = [
            PuntoRiesgo(
                p.estacion_id,
                estaciones[p.estacion_id].nombre,
                estaciones[p.estacion_id].latitud,
                estaciones[p.estacion_id].longitud,
                p.riesgo_ajustado,
                p.probabilidad_modelo,
            )
            for p in preds
        ]
        enso = None
        if preds:
            p0 = preds[0]
            enso = {
                "condicion": p0.condicion_enso,
                "mes": str(p0.mes_enso) if p0.mes_enso else None,
                "factor": p0.factor_enso,
            }
        metadatos = {
            "estado": "ok",
            "fecha_objetivo": str(fecha),
            "ranura": ranura,
            "modelo_version": modelo.version,
            "metodo": f"IDW p={self.idw.potencia:g}",
            "enso": enso,
            "generado_en": self.reloj.ahora().isoformat(),
        }
        ajuste = any(p.ajuste_enso_aplicado for p in preds)
        resolucion, celdas = self.geografia.celdas()
        distritos = self.geografia.distritos()
        provincias = self.geografia.provincias()
        try:
            self.idw.validar(puntos)
        except DatosInsuficientes:
            metadatos["estado"] = "insuficiente"
            vacio = {"type": "FeatureCollection", "metadatos": metadatos, "features": []}
            capas = {t: vacio for t in ("provincias", "distritos", "grilla_geojson")}
            capas["grilla_matriz"] = {"metadatos": metadatos, "origen": [0, 0], "paso": resolucion,
                                      "filas": 0, "columnas": 0, "riesgo": [], "confianza": []}  # fmt: skip
            self._guardar(fecha, modelo.id, capas, [])
            return len(capas)

        umbral = modelo.umbral

        def nivel(r: float) -> str:
            return nivel_riesgo(r, umbral, self.reglas.corte_alerta).value

        def confianza(d: float) -> str:
            return clasificar_confianza(
                d, self.reglas.confianza_alta_km, self.reglas.confianza_media_km
            ).value

        # ── Celdas ──
        valores = {c.id: self.idw.interpolar(puntos, c.lat, c.lon) for c in celdas}
        features_grilla = []
        for c in celdas:
            v = valores[c.id]
            mitad = resolucion / 2
            features_grilla.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[
                    [round(c.lon - mitad, 5), round(c.lat - mitad, 5)],
                    [round(c.lon + mitad, 5), round(c.lat - mitad, 5)],
                    [round(c.lon + mitad, 5), round(c.lat + mitad, 5)],
                    [round(c.lon - mitad, 5), round(c.lat + mitad, 5)],
                    [round(c.lon - mitad, 5), round(c.lat - mitad, 5)],
                ]]},
                "properties": {
                    "riesgo_ajustado": v.riesgo_ajustado,
                    "probabilidad_modelo": v.probabilidad_modelo,
                    "nivel_riesgo": nivel(v.riesgo_ajustado),
                    "confianza": confianza(v.distancia_km),
                    "distancia_km": v.distancia_km,
                    "estacion_cercana": v.estacion_cercana.nombre,
                },
            })  # fmt: skip

        # ── Distritos ──
        por_distrito: dict[str, list[int]] = defaultdict(list)
        for c in celdas:
            if c.distrito_ubigeo:
                por_distrito[c.distrito_ubigeo].append(c.id)
        zonas: list[RiesgoZona] = []
        riesgo_distrito: dict[str, RiesgoZona] = {}
        for d in distritos:
            en_punto = self.idw.interpolar(puntos, d.punto_lat, d.punto_lon)
            ids = por_distrito.get(d.ubigeo)
            riesgo = (
                promedio(valores[i].riesgo_ajustado for i in ids)
                if ids
                else en_punto.riesgo_ajustado
            )
            prob = (
                promedio(valores[i].probabilidad_modelo for i in ids)
                if ids
                else en_punto.probabilidad_modelo
            )
            z = RiesgoZona(
                d.ubigeo, "distrito", d.nombre, d.provincia, prob, riesgo, None, nivel(riesgo),
                confianza(en_punto.distancia_km), en_punto.distancia_km,
                en_punto.estacion_cercana.estacion_id, en_punto.estacion_cercana.nombre, ajuste,
            )  # fmt: skip
            zonas.append(z)
            riesgo_distrito[d.ubigeo] = z

        # ── Provincias (promedio ponderado por área + máximo) ──
        area_distrito = {d.ubigeo: d.area_km2 for d in distritos}
        for p in provincias:
            hijos = [z for u, z in riesgo_distrito.items() if u.startswith(p.ubigeo)]
            en_punto = self.idw.interpolar(puntos, p.punto_lat, p.punto_lon)
            if hijos:
                riesgo = promedio_ponderado(
                    (z.riesgo_ajustado, area_distrito[z.ubigeo]) for z in hijos
                )
                prob = promedio_ponderado(
                    (z.probabilidad_modelo, area_distrito[z.ubigeo]) for z in hijos
                )
                riesgo_max = max(z.riesgo_ajustado for z in hijos)
            else:
                riesgo, prob, riesgo_max = (
                    en_punto.riesgo_ajustado,
                    en_punto.probabilidad_modelo,
                    en_punto.riesgo_ajustado,
                )
            zonas.append(
                RiesgoZona(
                    p.ubigeo, "provincia", p.nombre, p.nombre, prob, riesgo, riesgo_max, nivel(riesgo),
                    confianza(en_punto.distancia_km), en_punto.distancia_km,
                    en_punto.estacion_cercana.estacion_id, en_punto.estacion_cercana.nombre, ajuste,
                )
            )  # fmt: skip

        def coleccion(nivel_zona: str, geos: Sequence) -> dict:
            por_ubigeo = {z.ubigeo: z for z in zonas if z.nivel_zona == nivel_zona}
            return {
                "type": "FeatureCollection",
                "metadatos": metadatos,
                "features": [
                    {"type": "Feature", "geometry": g.geometria, "properties": _propiedades_zona(por_ubigeo[g.ubigeo], enso)}
                    for g in geos if g.ubigeo in por_ubigeo
                ],
            }  # fmt: skip

        # ── Matriz compacta para mapas de calor ──
        filas = max((c.fila for c in celdas), default=-1) + 1
        columnas = max((c.columna for c in celdas), default=-1) + 1
        matriz_riesgo: list[float | None] = [None] * (filas * columnas)
        matriz_conf: list[str | None] = [None] * (filas * columnas)
        for c in celdas:
            v = valores[c.id]
            matriz_riesgo[c.fila * columnas + c.columna] = v.riesgo_ajustado
            matriz_conf[c.fila * columnas + c.columna] = confianza(v.distancia_km)
        origen = (
            [round(min(c.lon - c.columna * resolucion for c in celdas) - resolucion / 2, 5),
             round(max(c.lat + c.fila * resolucion for c in celdas) + resolucion / 2, 5)]
            if celdas else [0, 0]
        )  # fmt: skip

        capas = {
            "provincias": coleccion("provincia", provincias),
            "distritos": coleccion("distrito", distritos),
            "grilla_geojson": {"type": "FeatureCollection", "metadatos": metadatos, "features": features_grilla},
            "grilla_matriz": {
                "metadatos": metadatos, "origen": origen, "paso": resolucion, "filas": filas,
                "columnas": columnas, "riesgo": matriz_riesgo, "confianza": matriz_conf,
            },
        }  # fmt: skip
        self._guardar(fecha, modelo.id, capas, zonas)
        return len(capas)

    def _guardar(
        self, fecha: Mes, modelo_id: int, capas: Mapping[str, object], zonas: list[RiesgoZona]
    ) -> None:
        serializadas = {}
        for tipo, contenido in capas.items():
            texto = _json(contenido)
            serializadas[tipo] = (texto, _sha256(texto))
        self.mapa.guardar_capas(fecha, modelo_id, serializadas, zonas)


def _propiedades_zona(z: RiesgoZona, enso: object) -> dict[str, object]:
    return {
        "ubigeo": z.ubigeo,
        "nombre": z.nombre,
        "provincia": z.provincia,
        "probabilidad_modelo": z.probabilidad_modelo,
        "riesgo_ajustado": z.riesgo_ajustado,
        "riesgo_max": z.riesgo_max,
        "ajuste_enso_aplicado": z.ajuste_enso_aplicado,
        "enso": enso,
        "nivel_riesgo": z.nivel_riesgo,
        "confianza": z.confianza,
        "distancia_km": z.distancia_km,
        "estacion_cercana": z.estacion_cercana,
    }


# ══════════════════════════════ Carga de datos (CU-06) ══════════════════════════════


@dataclass
class CargarDatos:
    estaciones: EstacionRepository
    mediciones: MedicionRepository
    calculador: CalculadorSPI
    generar: GenerarPredicciones
    invalidar: Callable[[], None]
    reglas: ReglasNegocio

    def __call__(
        self,
        contenido: bytes,
        nombre_archivo: str,
        lectura: LecturaCSV,
        usuario_id: uuid.UUID | None,
    ) -> dict[str, object]:
        sha = hashlib.sha256(contenido).hexdigest()
        previa = self.mediciones.carga_por_hash(sha)
        if previa is not None:
            raise Conflicto(
                "el archivo ya fue cargado", tipo="carga-duplicada", carga_id_previa=previa
            )
        estaciones = self.estaciones.por_codigos({f.codigo for f in lectura.filas})
        rechazos = list(lectura.rechazos)
        por_estacion: dict[int, dict[date, DiaMedido]] = defaultdict(dict)
        for fila in lectura.filas:
            estacion = estaciones.get(fila.codigo)
            if estacion is None:
                rechazos.append((fila.numero, f"estacion_codigo desconocido: {fila.codigo}"))
                continue
            por_estacion[estacion.id][fila.fecha] = fila.dia
        if not por_estacion:
            raise ErrorValidacion(
                "ninguna fila válida", tipo="sin-filas-validas",
                rechazos=[{"fila": n, "motivo": m} for n, m in sorted(rechazos)[:100]],
            )  # fmt: skip

        resultados, insertadas, actualizadas, meses, nulos, recalibradas = [], 0, 0, 0, 0, []
        for estacion_id, nuevos in por_estacion.items():
            existentes = self.mediciones.diarios(estacion_id)
            actualizadas += sum(1 for f in nuevos if f in existentes)
            insertadas += sum(1 for f in nuevos if f not in existentes)
            todos = {**existentes, **nuevos}
            mensual = agregar_serie(
                {f: d.precipitacion_mm for f, d in todos.items()}, self.reglas.agregacion
            )
            afectados = {Mes.de_fecha(f) for f in nuevos}
            meses += len(afectados)
            nulos += sum(1 for m in afectados if mensual[m].es_nulo)
            precip = {m: v.precipitacion_mm for m, v in mensual.items()}
            parametros = self.mediciones.parametros(estacion_id)
            # Un mes m entra en las sumas que terminan en m…m+5: influye en la calibración
            # exactamente cuando m ≤ fin del periodo de calibración.
            toca_calibracion = min(afectados) <= self.reglas.calibracion.hasta
            recalibrar = toca_calibracion or not parametros
            if recalibrar:
                parametros = {
                    e: self.calculador.calibrar(precip, e, self.reglas.calibracion) for e in (3, 6)
                }
                recalibradas.append(estacion_id)
            spi = {e: self.calculador.calcular(precip, e, parametros.get(e, {})) for e in (3, 6)}
            resultados.append(
                ResultadoEstacion(
                    estacion_id, nuevos, mensual, spi, parametros if recalibrar else None
                )
            )
        carga_id = self.mediciones.aplicar_carga(
            RegistroCarga(usuario_id, nombre_archivo[:255], sha, lectura.filas_leidas, insertadas,
                          actualizadas, len(rechazos), lectura.valores_nulos, meses, nulos),
            resultados,
        )  # fmt: skip
        self.invalidar()
        estado_predicciones = "generadas"
        try:
            self.generar(estacion_ids=list(por_estacion))
        except (ServicioNoDisponible, ErrorServicioExterno, Conflicto) as error:
            log.warning("predicciones pendientes tras la carga %s: %s", carga_id, error)
            estado_predicciones = "pendientes"
        return {
            "carga_id": carga_id,
            "sha256": sha,
            "filas_leidas": lectura.filas_leidas,
            "filas_insertadas": insertadas,
            "filas_actualizadas": actualizadas,
            "filas_rechazadas": len(rechazos),
            "valores_nulos": lectura.valores_nulos,
            "rechazos": [{"fila": n, "motivo": m} for n, m in sorted(rechazos)[:100]],
            "meses_recalculados": meses,
            "meses_nulos": nulos,
            "estaciones_afectadas": sorted(por_estacion),
            "estaciones_recalibradas": sorted(recalibradas),
            "predicciones": estado_predicciones,
        }


# ══════════════════════════════ ENSO (CU-22) ══════════════════════════════


@dataclass
class RegistrarENSO:
    enso: EnsoRepository
    modelos: ModeloRepository
    predicciones: PrediccionRepository
    ajuste: AjusteENSO
    reglas: ReglasNegocio
    precalcular: PrecalcularMapa
    invalidar: Callable[[], None]

    def guardar(self, mes: Mes, datos: Mapping[str, object], usuario_id: uuid.UUID | None) -> dict:
        CondicionENSO(str(datos["condicion"]))  # valida
        self.enso.guardar(mes, datos, usuario_id)
        return self._recalcular(mes)

    def eliminar(self, mes: Mes) -> dict:
        if not self.enso.eliminar(mes):
            from qhawai.dominio.errores import NoEncontrado

            raise NoEncontrado("no hay registro ENSO para ese mes")
        return self._recalcular(mes)

    def _recalcular(self, mes: Mes) -> dict:
        registros = self.enso.todos()
        afectadas = self.predicciones.en_ventana(mes, mes.desplazar(self.ajuste.ventana_meses))
        cambiadas = []
        for p in afectadas:
            ajuste = self.ajuste.aplicar(p.probabilidad_modelo, p.fecha_objetivo, registros)
            nivel = nivel_riesgo(ajuste.riesgo_ajustado, p.umbral, self.reglas.corte_alerta).value
            cambiadas.append(
                PrediccionRegistro(
                    p.estacion_id, p.modelo_version_id, p.fecha_base, p.fecha_objetivo,
                    p.probabilidad_modelo, ajuste.riesgo_ajustado, ajuste.aplicado,
                    ajuste.condicion.value, ajuste.mes_enso, ajuste.factor, p.es_sequia, nivel, p.umbral,
                )
            )  # fmt: skip
        if cambiadas:
            self.predicciones.guardar(cambiadas)
        fechas = sorted({p.fecha_objetivo for p in afectadas})
        for fecha in fechas:
            self.precalcular(fecha)
        self.invalidar()
        return {
            "mes": str(mes),
            "predicciones_actualizadas": len(cambiadas),
            "fechas_recalculadas": [str(f) for f in fechas],
        }
