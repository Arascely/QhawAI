"""Pipeline de datos → SPI → predicciones → mapa (CU-06, CU-07, CU-22, CU-26)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from qhawai_features.agregacion import ConfigAgregacion, ModoAgregacion, agregar_serie
from qhawai_features.mes import Mes
from qhawai_features.spi import LIMITE_SPI, PeriodoCalibracion
from qhawai_features.variables_modelo import (
    VARIABLES_MODELO,
    FilaVariables,
    Ubicacion,
    climatologia,
    con_escenario,
    construir_variables,
    serie_spi,
)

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
HORIZONTES = (1, 2, 3)  # t+1 real; t+2 y t+3 son escenarios con lluvia climatológica
# Nombres de modelos antiguos (specs/03 §5) → variables del notebook final.
ALIAS_VARIABLES = {
    "precip_t": "pp", "precip_t1": "pp_l1", "precip_t2": "pp_l2", "precip_t3": "pp_l3",
    "spi3_t": "spi3", "spi6_t": "spi6", "altitud_m": "alt", "latitud": "lat", "longitud": "lon",
}  # fmt: skip
URLS_PUBLICAS = ("/estaciones", "/predicciones", "/mapa/provincias", "/mapa/grilla", "/enso")


@dataclass(frozen=True, slots=True)
class ReglasNegocio:
    corte_alerta: float = 0.7
    calibracion: PeriodoCalibracion = PeriodoCalibracion(Mes(1993, 1), Mes(2014, 12))  # noqa: RUF009 - inmutable
    agregacion: ConfigAgregacion = ConfigAgregacion(0.9, ModoAgregacion.SUMAR)  # noqa: RUF009 - inmutable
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
    escenarios: int = 0
    omitidas: list[dict[str, object]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DatosRegion:
    """Series mensuales de TODAS las estaciones activas (spi3_reg necesita la región completa)."""

    estaciones: dict[str, EstacionDTO]  # código → estación
    mensual: dict[str, dict[Mes, float | None]]
    parametros: dict[str, dict]
    clima: dict[str, dict[int, float | None]]

    def ubicaciones(self) -> dict[str, Ubicacion]:
        return {
            c: Ubicacion(e.altitud_m, e.latitud, e.longitud) for c, e in self.estaciones.items()
        }

    def variables(
        self, meses: Sequence[Mes], mensual: Mapping | None = None
    ) -> dict[tuple[str, Mes], FilaVariables]:
        filas = construir_variables(
            mensual or self.mensual, self.ubicaciones(), self.parametros, self.clima, meses
        )
        return {(f.codigo, f.mes): f for f in filas}


def cargar_region(estaciones: EstacionRepository, mediciones: MedicionRepository) -> DatosRegion:
    activas = {e.codigo: e for e in estaciones.listar_activas()}
    mensual = {c: mediciones.mensual(e.id) for c, e in activas.items()}
    return DatosRegion(
        activas,
        mensual,
        {c: mediciones.parametros(e.id) for c, e in activas.items()},
        {c: climatologia(serie) for c, serie in mensual.items()},
    )


def variables_requeridas(canonicas: Sequence[str]) -> list[str]:
    nombres = [ALIAS_VARIABLES.get(c, c) for c in canonicas]
    desconocidas = [c for c, n in zip(canonicas, nombres, strict=True) if n not in VARIABLES_MODELO]
    if desconocidas:
        raise ErrorServicioExterno(
            f"el modelo pide variables que la app no calcula: {', '.join(desconocidas)}",
            tipo="feature-desconocida",
        )
    return nombres


def sincronizar_predictor(
    predictor: PredictorPort, modelos: ModeloRepository, asignado: ModeloAsignado
) -> None:
    """Si el ml-service se reinició, vuelve con el modelo de su variable de entorno: se recarga el
    asignado en la base de datos (el ml-service verifica sus SHA-256 antes de cargarlo, SEG-01)."""
    cargado = predictor.info()
    if (cargado.version, cargado.sha256_artefacto) == (asignado.version, asignado.sha256_artefacto):
        return
    registrada = modelos.por_version(asignado.version)
    if registrada is None:
        raise Conflicto(
            f"la versión {asignado.version} no está registrada", tipo="modelo-desincronizado"
        )
    log.info("ml-service con %s; se recarga %s", cargado.version, asignado.version)
    predictor.recargar(registrada.version, registrada.sha256_artefacto, registrada.sha256_metadatos)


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
        region = cargar_region(self.estaciones, self.mediciones)
        objetivo = [
            e for e in region.estaciones.values() if not estacion_ids or e.id in estacion_ids
        ]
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
                ranura, modelo, objetivo, region, registros_enso, fecha_base
            )
            resultados.append(r)
            fechas |= {p.fecha_objetivo for p in guardadas if p.horizonte == 1}
        for fecha in sorted(fechas):
            self.precalcular(fecha)
        self.invalidar()
        return resultados

    def _candidatas(self, serie: Mapping[Mes, float | None]) -> list[Mes]:
        con_dato = [m for m, v in serie.items() if v is not None]
        if not con_dato:
            return []
        ultimo = max(con_dato)
        return [ultimo.anterior(i) for i in range(self.reglas.meses_busqueda_fecha_base)]

    def _predecir_modelo(
        self,
        ranura: str,
        modelo: ModeloAsignado,
        estaciones: Sequence[EstacionDTO],
        region: DatosRegion,
        registros_enso: Mapping[Mes, CondicionENSO],
        fecha_base: Mes | None,
    ) -> tuple[ResultadoRanura, list[PrediccionRegistro]]:
        resultado = ResultadoRanura(ranura, modelo.version)
        canonicas = [f.canonico for f in modelo.features]
        nombres = variables_requeridas(canonicas)
        candidatas = {
            e.codigo: [fecha_base] if fecha_base else self._candidatas(region.mensual[e.codigo])
            for e in estaciones
        }
        tabla = region.variables(sorted({m for ms in candidatas.values() for m in ms}))

        def vector(fila: FilaVariables | None) -> dict[str, float] | None:
            if fila is None or any(fila.valores[n] is None for n in nombres):
                return None
            return {c: float(fila.valores[n]) for c, n in zip(canonicas, nombres, strict=True)}  # type: ignore[arg-type]

        # (estación, mes enviado al modelo) → (fecha_base real t, horizonte)
        destino: dict[tuple[int, Mes], tuple[Mes, int]] = {}
        instancias: list[Instancia] = []
        bases: dict[Mes, list[EstacionDTO]] = defaultdict(list)
        for e in estaciones:
            for t in candidatas[e.codigo]:
                feats = vector(tabla.get((e.codigo, t)))
                if feats is not None:
                    instancias.append(Instancia(e.id, t, feats))
                    destino[(e.id, t)] = (t, 1)
                    bases[t].append(e)
                    break
            else:
                fila = (
                    tabla.get((e.codigo, candidatas[e.codigo][0])) if candidatas[e.codigo] else None
                )
                motivo = f"faltan: {', '.join(fila.faltantes)}" if fila else "sin datos mensuales"
                resultado.omitidas.append({"estacion_id": e.id, "motivo": motivo})

        # Escenarios t+2 y t+3: lluvia de t+1 y t+2 = climatología en todas las estaciones.
        for t, grupo in bases.items():
            futuros = [t.desplazar(h - 1) for h in HORIZONTES[1:]]
            extendida = {
                c: con_escenario(serie, region.clima[c], t.siguiente(), futuros[-1])
                for c, serie in region.mensual.items()
            }
            escenario = region.variables(futuros, extendida)
            for e in grupo:
                for h, mes in zip(HORIZONTES[1:], futuros, strict=True):
                    feats = vector(escenario.get((e.codigo, mes)))
                    if feats is not None:
                        instancias.append(Instancia(e.id, mes, feats))
                        destino[(e.id, mes)] = (t, h)

        if not instancias:
            return resultado, []
        sincronizar_predictor(self.predictores[ranura], self.modelos, modelo)
        respuesta = self.predictores[ranura].predecir(instancias)
        if respuesta.modelo_version != modelo.version:
            raise Conflicto(
                f"la ranura {ranura} tiene cargado {respuesta.modelo_version}, se esperaba {modelo.version}",
                tipo="modelo-desincronizado",
            )
        registros = []
        for inferido in respuesta.resultados:
            base, horizonte = destino[(inferido.estacion_id, inferido.fecha_base)]
            objetivo = base.desplazar(horizonte)
            ajuste = self.ajuste.aplicar(inferido.probabilidad, objetivo, registros_enso)
            registros.append(
                PrediccionRegistro(
                    estacion_id=inferido.estacion_id,
                    modelo_version_id=modelo.id,
                    fecha_base=base,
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
                    horizonte=horizonte,
                    es_escenario=horizonte > 1,
                )
            )
        self.predicciones.guardar(registros)
        resultado.generadas = sum(1 for r in registros if r.horizonte == 1)
        resultado.escenarios = len(registros) - resultado.generadas
        return resultado, registros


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


def spi_para_guardar(valor: float) -> float:
    """El notebook no acota el SPI; la tabla `spi` (solo para mostrar) lo guarda en ±3,5."""
    return round(max(-LIMITE_SPI, min(LIMITE_SPI, valor)), 3)


@dataclass
class CargarDatos:
    """CU-06: carga de datos diarios → mensual → SPI (parámetros FIJOS) → verificación → predicción."""

    estaciones: EstacionRepository
    mediciones: MedicionRepository
    predicciones: PrediccionRepository
    generar: GenerarPredicciones
    invalidar: Callable[[], None]
    reglas: ReglasNegocio
    reloj: RelojPort

    def previsualizar(
        self, contenido: bytes, codigo: str, periodo: Mes, lectura: LecturaCSV
    ) -> dict[str, object]:
        """Resumen de un CSV mensual de una estación, SIN guardar nada (el admin confirma después)."""
        estacion = self.estaciones.por_codigos({codigo}).get(codigo)
        if estacion is None:
            raise ErrorValidacion(
                f"la estación {codigo} no está registrada en Qhawai", tipo="estacion-desconocida"
            )
        sha = hashlib.sha256(contenido).hexdigest()
        dias = {f.fecha: f.dia.precipitacion_mm for f in lectura.filas}
        mes = agregar_serie(dias, self.reglas.agregacion).get(periodo)
        cargados = self.mediciones.meses_cargados(estacion.id)
        valores = [f.dia for f in lectura.filas]

        def media(nombre: str) -> float | None:
            datos = [getattr(d, nombre) for d in valores if getattr(d, nombre) is not None]
            return round(sum(datos) / len(datos), 1) if datos else None

        return {
            "sha256": sha,
            "duplicado": self.mediciones.carga_por_hash(sha) is not None,
            "estacion": {"id": estacion.id, "codigo": estacion.codigo, "nombre": estacion.nombre},
            "periodo": str(periodo),
            "dias_en_mes": periodo.dias(),
            "filas_leidas": lectura.filas_leidas,
            "filas_validas": len(lectura.filas),
            "dias_con_lluvia_valida": mes.dias_validos if mes else 0,
            "dias_sin_dato": periodo.dias() - (mes.dias_validos if mes else 0),
            "minimo_dias_validos": math.ceil(self.reglas.agregacion.min_fraccion_dias_validos * periodo.dias()),
            "mes_valido": bool(mes and not mes.es_nulo),
            "precipitacion_mes_mm": mes.precipitacion_mm if mes else None,
            "temp_max_media_c": media("temp_max_c"),
            "temp_min_media_c": media("temp_min_c"),
            "humedad_media": media("humedad_rel"),
            "rechazos": [{"fila": n, "motivo": m} for n, m in lectura.rechazos[:100]],
            "reemplaza": periodo in cargados,
            "origen_previo": cargados.get(periodo),
        }  # fmt: skip

    def __call__(
        self,
        contenido: bytes,
        nombre_archivo: str,
        lectura: LecturaCSV,
        usuario_id: uuid.UUID | None,
        periodo: Mes | None = None,
        origen: str = "carga",
        generar: bool = True,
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
                if periodo is not None:  # CSV de una sola estación: no se carga nada
                    raise ErrorValidacion(
                        f"la estación {fila.codigo} no está registrada en Qhawai",
                        tipo="estacion-desconocida",
                    )
                rechazos.append((fila.numero, f"estacion_codigo desconocido: {fila.codigo}"))
                continue
            por_estacion[estacion.id][fila.fecha] = fila.dia
        if not por_estacion:
            raise ErrorValidacion(
                "ninguna fila válida", tipo="sin-filas-validas",
                rechazos=[{"fila": n, "motivo": m} for n, m in sorted(rechazos)[:100]],
            )  # fmt: skip

        resultados, insertadas, actualizadas, meses, nulos = [], 0, 0, 0, 0
        spi3_afectado: dict[int, dict[Mes, float]] = {}
        for estacion_id, nuevos in por_estacion.items():
            parametros = self.mediciones.parametros(estacion_id)
            if not parametros.get(3):
                raise Conflicto(
                    "faltan los parámetros SPI de la estación: ejecute "
                    "`qhawai importar-parametros-spi spi_params.json`",
                    tipo="sin-parametros-spi", estacion_id=estacion_id,
                )  # fmt: skip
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
            # SPI con los parámetros gamma del ajuste 1993-2014: NUNCA se reajustan (sin fuga).
            spi = {e: serie_spi(precip, e, parametros.get(e, {})) for e in (3, 6)}
            spi3_afectado[estacion_id] = {
                m: v for m in afectados if (v := spi[3].get(m)) is not None
            }
            resultados.append(
                ResultadoEstacion(
                    estacion_id, nuevos, mensual,
                    {e: {m: spi_para_guardar(v) for m, v in s.items() if v is not None} for e, s in spi.items()},
                    origen=origen,
                )
            )  # fmt: skip
        carga_id = self.mediciones.aplicar_carga(
            RegistroCarga(usuario_id, nombre_archivo[:255], sha, lectura.filas_leidas, insertadas,
                          actualizadas, len(rechazos), lectura.valores_nulos, meses, nulos),
            resultados,
        )  # fmt: skip
        # Verificación: lo que se predijo para estos meses frente al SPI-3 real.
        ahora = self.reloj.ahora()
        verificadas = sum(
            self.predicciones.verificar(estacion_id, mes, valor, ahora)
            for estacion_id, por_mes in spi3_afectado.items()
            for mes, valor in por_mes.items()
        )
        self.invalidar()
        estado_predicciones = "omitidas"
        if generar:
            estado_predicciones = "generadas"
            try:
                # Con periodo: se recalcula ese mes para TODAS las estaciones (spi3_reg cambia).
                self.generar(fecha_base=periodo) if periodo else self.generar(
                    estacion_ids=list(por_estacion)
                )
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
            "spi3": {str(m): round(v, 3) for por_mes in spi3_afectado.values() for m, v in por_mes.items()}
            if periodo else None,
            "predicciones_verificadas": verificadas,
            "predicciones": estado_predicciones,
        }  # fmt: skip


def importar_parametros_spi(
    estaciones: EstacionRepository, mediciones: MedicionRepository, datos: Mapping
) -> dict[str, int]:
    """Carga `spi_params.json` (exportado por el notebook) en la tabla de parámetros."""
    from qhawai_features.variables_modelo import leer_parametros_spi

    por_codigo = leer_parametros_spi(datos)
    registradas = estaciones.por_codigos(por_codigo)
    guardados = {}
    for codigo, escalas in por_codigo.items():
        e = registradas.get(codigo)
        if e is None:
            continue
        limpio = {
            k: {m: p for m, p in meses.items() if p is not None} for k, meses in escalas.items()
        }
        mediciones.guardar_parametros(e.id, limpio, str(datos.get("periodo_ajuste", "1993-2014")))
        guardados[codigo] = sum(len(v) for v in limpio.values())
    return guardados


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
