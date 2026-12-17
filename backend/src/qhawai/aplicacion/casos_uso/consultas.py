"""Consultas de lectura con caché (cache-aside) — CU-01…CU-04, CU-23, CU-24 (RF-01…RF-06, M5)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date

from qhawai_features.mes import Mes
from qhawai_features.spi import categoria_spi

from qhawai.aplicacion.casos_uso.metricas_modelo import f1_prueba
from qhawai.aplicacion.casos_uso.pipeline import PREFIJO_CACHE
from qhawai.aplicacion.puertos import CachePort, EstacionRepository
from qhawai.aplicacion.puertos_datos import (
    EnsoRepository,
    GeografiaRepository,
    MapaRepository,
    MedicionRepository,
    ModeloAsignado,
    ModeloRepository,
    PrediccionRegistro,
    PrediccionRepository,
)
from qhawai.dominio.errores import ErrorValidacion, NoEncontrado
from qhawai.dominio.mapa import haversine_km
from qhawai.dominio.permisos import TODAS_LAS_ZONAS

MESES_PUBLICOS_SPI = 12
MAX_MESES_SPI = 600
TIPOS_CAPA = ("provincias", "distritos", "grilla_geojson", "grilla_matriz")


@dataclass(frozen=True, slots=True)
class TTLs:
    estaciones: int = 600
    spi: int = 3600
    predicciones: int = 600
    mapa: int = 3600
    catalogo: int = 86400


def _json(datos: object) -> str:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str)


@dataclass
class ServicioConsultas:
    estaciones: EstacionRepository
    mediciones: MedicionRepository
    predicciones: PrediccionRepository
    modelos: ModeloRepository
    mapa: MapaRepository
    geografia: GeografiaRepository
    enso: EnsoRepository
    cache: CachePort
    ttl: TTLs = TTLs()

    # ── Utilidades ──
    def _cacheado(self, clave: str, ttl: int, producir: Callable[[], object]) -> str:
        clave = PREFIJO_CACHE + clave
        guardado = self.cache.obtener(clave)
        if guardado is not None:
            return guardado
        texto = _json(producir())
        self.cache.guardar(clave, texto, ttl)
        return texto

    def modelo_de(self, ranura: str) -> ModeloAsignado | None:
        asignaciones = self.modelos.asignaciones()
        return asignaciones.get(ranura) or asignaciones.get("estandar")

    # ── Estaciones (RF-01) ──
    def estaciones_geojson(self) -> str:
        return self._cacheado("estaciones", self.ttl.estaciones, self._producir_estaciones)

    def _producir_estaciones(self) -> dict:
        modelo = self.modelo_de("estandar")
        ultimas = self.predicciones.ultimas_por_estacion(modelo.id) if modelo else {}
        spi = self._ultimo_spi()
        features = []
        for e in self.estaciones.listar_activas():
            p = ultimas.get(e.id)
            features.append({
                "type": "Feature",
                "id": e.id,
                "geometry": {"type": "Point", "coordinates": [e.longitud, e.latitud]},
                "properties": {
                    "codigo": e.codigo, "nombre": e.nombre, "provincia": e.provincia,
                    "distrito": e.distrito, "distrito_ubigeo": e.distrito_ubigeo, "altitud_m": e.altitud_m,
                    "ultimo_spi": spi.get(e.id),
                    "ultima_prediccion": _resumen(p) if p else None,
                },
            })  # fmt: skip
        return {"type": "FeatureCollection", "features": features}

    def _ultimo_spi(self) -> dict[int, dict]:
        resultado = {}
        for e in self.estaciones.listar_activas():
            serie = self.mediciones.spi_serie(e.id, 3)
            if serie:
                mes = max(serie)
                resultado[e.id] = {
                    "fecha": str(mes),
                    "valor": serie[mes],
                    "categoria": categoria_spi(serie[mes]),
                }
        return resultado

    # ── SPI (RF-02, RF-02b) ──
    def serie_spi(
        self, estacion_id: int, escala: int, desde: Mes | None, hasta: Mes | None, publica: bool
    ) -> str:
        if escala not in (3, 6):
            raise ErrorValidacion("la escala debe ser 3 o 6")
        if self.estaciones.por_id(estacion_id) is None:
            raise NoEncontrado("estación inexistente")
        if desde and hasta and desde > hasta:
            raise ErrorValidacion("desde debe ser ≤ hasta")
        clave = f"spi:{estacion_id}:{escala}:{desde}:{hasta}:{'pub' if publica else 'priv'}"

        def producir() -> dict:
            serie = self.mediciones.spi_serie(estacion_id, escala)
            if not serie:
                return {"estacion_id": estacion_id, "escala": escala, "puntos": []}
            fin = hasta or max(serie)
            inicio = desde or fin.anterior(35)
            if publica:  # visitante: solo los últimos 12 meses (RF-02)
                fin = max(serie)
                inicio = fin.anterior(MESES_PUBLICOS_SPI - 1)
            elif inicio.meses_hasta(fin) >= MAX_MESES_SPI:
                raise ErrorValidacion(f"el rango máximo es de {MAX_MESES_SPI} meses")
            puntos = [
                {"fecha": str(m), "valor": v, "categoria": categoria_spi(v)}
                for m, v in sorted(serie.items())
                if inicio <= m <= fin
            ]
            return {
                "estacion_id": estacion_id,
                "escala": escala,
                "desde": str(inicio),
                "hasta": str(fin),
                "puntos": puntos,
            }

        return self._cacheado(clave, self.ttl.spi, producir)

    # ── Predicciones (RF-03, RF-04) ──
    def predicciones_mes(self, fecha: Mes | None, ranura: str = "estandar") -> str:
        modelo = self.modelo_de(ranura)

        def producir() -> dict:
            if modelo is None:
                return {
                    "fecha_objetivo": None,
                    "ranura": ranura,
                    "modelo_version": None,
                    "predicciones": [],
                }
            objetivo = fecha or self.predicciones.ultima_fecha_objetivo(modelo.id)
            if objetivo is None:
                return {
                    "fecha_objetivo": None,
                    "ranura": ranura,
                    "modelo_version": modelo.version,
                    "predicciones": [],
                }
            nombres = {e.id: e.nombre for e in self.estaciones.listar_activas()}
            preds = self.predicciones.por_fecha(objetivo, modelo.id)
            bases = {p.estacion_id: p.fecha_base for p in preds}
            escenarios = [
                s for s in self.predicciones.escenarios(modelo.id)
                if bases.get(s.estacion_id) == s.fecha_base
            ]  # fmt: skip
            version = self.modelos.por_version(modelo.version)
            return {
                "fecha_objetivo": str(objetivo),
                "ranura": ranura,
                "modelo_version": modelo.version,
                "algoritmo": version.algoritmo if version else None,
                "umbral": modelo.umbral,
                "f1_prueba": f1_prueba(version),
                "enso": _enso(preds[0]) if preds else None,
                "predicciones": [_prediccion(p, ranura, nombres.get(p.estacion_id)) for p in preds],
                # t+2 y t+3: escenario con lluvia climatológica, NO es una predicción del modelo.
                "escenarios": [
                    _prediccion(p, ranura, nombres.get(p.estacion_id)) for p in escenarios
                ],
            }

        return self._cacheado(
            f"predicciones:{ranura}:{fecha or 'ultima'}", self.ttl.predicciones, producir
        )

    def historial_estacion(self, estacion_id: int, ranura: str, limite: int) -> dict:
        if self.estaciones.por_id(estacion_id) is None:
            raise NoEncontrado("estación inexistente")
        modelo = self.modelo_de(ranura)
        if modelo is None:
            return {"estacion_id": estacion_id, "ranura": ranura, "predicciones": []}
        spi3 = self.mediciones.spi_serie(estacion_id, 3)
        salida = []
        for p in self.predicciones.por_estacion(estacion_id, modelo.id, limite):
            item = _prediccion(p, ranura, None)
            observado = spi3.get(p.fecha_objetivo)
            item["observado"] = (
                None if observado is None else
                {"spi": observado, "es_sequia": observado <= -1.0, "acierto": (observado <= -1.0) == p.es_sequia}
            )  # fmt: skip
            salida.append(item)
        return {"estacion_id": estacion_id, "ranura": ranura, "predicciones": salida}

    # ── Mapa (RF-71…RF-73) ──
    def capa(self, tipo: str, fecha: Mes | None, ranura: str = "estandar") -> str:
        if tipo not in TIPOS_CAPA:
            raise ErrorValidacion("tipo de capa inválido")
        modelo = self.modelo_de(ranura)

        def producir() -> object:
            vacio = {
                "type": "FeatureCollection",
                "metadatos": {"estado": "sin_datos", "fecha_objetivo": None, "ranura": ranura,
                              "modelo_version": None, "metodo": "IDW", "generado_en": None},
                "features": [],
            }  # fmt: skip
            if modelo is None:
                return vacio
            objetivo = fecha or self.mapa.ultima_fecha(modelo.id)
            guardada = self.mapa.capa(tipo, objetivo, modelo.id) if objetivo else None
            return json.loads(guardada[0]) if guardada else vacio

        return self._cacheado(f"mapa:{tipo}:{fecha or 'ultima'}:{ranura}", self.ttl.mapa, producir)

    def distritos_permitidos(self, fecha: Mes | None, ranura: str, zonas: frozenset[str]) -> dict:
        capa = json.loads(self.capa("distritos", fecha, ranura))
        if TODAS_LAS_ZONAS not in zonas:
            capa["features"] = [f for f in capa["features"] if f["properties"]["ubigeo"] in zonas]
        return capa

    def catalogo_zonas(self) -> str:
        def producir() -> list[dict]:
            provincias = {p.ubigeo: p.nombre for p in self.geografia.provincias()}
            return sorted(
                (
                    {"ubigeo": d.ubigeo, "nombre": d.nombre, "provincia_ubigeo": d.provincia_ubigeo,
                     "provincia": provincias.get(d.provincia_ubigeo or "", d.provincia)}
                    for d in self.geografia.distritos()
                ),
                key=lambda z: (z["provincia"] or "", z["nombre"]),
            )  # fmt: skip

        return self._cacheado("zonas:catalogo", self.ttl.catalogo, producir)

    def detalle_zona(self, ubigeo: str, fecha: Mes | None, ranura: str) -> dict:
        distrito = next((d for d in self.geografia.distritos() if d.ubigeo == ubigeo), None)
        if distrito is None:
            raise NoEncontrado("distrito inexistente")
        modelo = self.modelo_de(ranura)
        objetivo = fecha or (self.mapa.ultima_fecha(modelo.id) if modelo else None)
        zona = self.mapa.riesgo_zona(ubigeo, objetivo, modelo.id) if modelo and objetivo else None
        preds = (
            {p.estacion_id: p for p in self.predicciones.por_fecha(objetivo, modelo.id)}
            if modelo and objetivo
            else {}
        )
        cercanas = sorted(
            (
                (haversine_km(distrito.punto_lat, distrito.punto_lon, e.latitud, e.longitud), e)
                for e in self.estaciones.listar_activas()
            ),
            key=lambda x: x[0],
        )[:3]
        return {
            "zona": _zona(zona, distrito) if zona else None,
            "fecha_objetivo": str(objetivo) if objetivo else None,
            "ranura": ranura,
            "estaciones_cercanas": [
                {"estacion_id": e.id, "nombre": e.nombre, "distancia_km": round(d, 2),
                 "prediccion": _resumen(preds[e.id]) if e.id in preds else None}
                for d, e in cercanas
            ],
        }  # fmt: skip

    def historial_zona(
        self, ubigeo: str, ranura: str, desde: Mes | None, hasta: Mes | None
    ) -> dict:
        modelo = self.modelo_de(ranura)
        if modelo is None:
            return {"ubigeo": ubigeo, "ranura": ranura, "puntos": []}
        fin = hasta or self.mapa.ultima_fecha(modelo.id) or Mes.de_fecha(date.today())
        inicio = desde or fin.anterior(35)
        puntos = [
            {"fecha_objetivo": str(m), "probabilidad_modelo": z.probabilidad_modelo,
             "riesgo_ajustado": z.riesgo_ajustado, "ajuste_enso_aplicado": z.ajuste_enso_aplicado,
             "nivel_riesgo": z.nivel_riesgo, "confianza": z.confianza}
            for m, z in self.mapa.historial_zona(ubigeo, modelo.id, inicio, fin)
        ]  # fmt: skip
        return {"ubigeo": ubigeo, "ranura": ranura, "puntos": puntos}

    # ── ENSO (RF-65) ──
    def estados_enso(self, desde: Mes | None, hasta: Mes | None) -> str:
        fin = hasta or Mes.de_fecha(date.today()).desplazar(3)
        inicio = desde or fin.anterior(23)
        return self._cacheado(
            f"enso:{inicio}:{fin}", self.ttl.estaciones, lambda: self.enso.listar(inicio, fin)
        )


def _enso(p: PrediccionRegistro) -> dict:
    return {
        "condicion": p.condicion_enso,
        "mes": str(p.mes_enso) if p.mes_enso else None,
        "factor": p.factor_enso,
    }


def _resumen(p: PrediccionRegistro) -> dict:
    return {
        "fecha_objetivo": str(p.fecha_objetivo),
        "probabilidad_modelo": p.probabilidad_modelo,
        "riesgo_ajustado": p.riesgo_ajustado,
        "ajuste_enso_aplicado": p.ajuste_enso_aplicado,
        "enso": _enso(p),
        "nivel_riesgo": p.nivel_riesgo,
    }


def _prediccion(p: PrediccionRegistro, ranura: str, nombre: str | None) -> dict:
    return {
        **_resumen(p),
        "estacion_id": p.estacion_id,
        "estacion_nombre": nombre,
        "fecha_base": str(p.fecha_base),
        "es_sequia": p.es_sequia,
        "umbral": p.umbral,
        "modelo_version": p.modelo_version,
        "ranura": ranura,
        "horizonte": p.horizonte,
        "es_escenario": p.es_escenario,
        "sequia_real": p.sequia_real,
        "spi3_real": p.spi3_real,
        "acierto": p.acierto,
        "creado_en": p.creado_en,
    }


def _zona(z, distrito) -> dict:
    return {
        "ubigeo": z.ubigeo, "nombre": distrito.nombre, "provincia": distrito.provincia,
        "probabilidad_modelo": z.probabilidad_modelo, "riesgo_ajustado": z.riesgo_ajustado,
        "ajuste_enso_aplicado": z.ajuste_enso_aplicado, "nivel_riesgo": z.nivel_riesgo,
        "confianza": z.confianza, "distancia_km": z.distancia_km, "estacion_cercana": z.estacion_cercana,
    }  # fmt: skip


def etag(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


__all__ = ["Mapping", "ServicioConsultas", "TTLs"]
