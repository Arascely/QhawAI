"""Repositorios en memoria del núcleo, M4, M5 y M7 + predictor falso (pruebas y demo)."""

from __future__ import annotations

import csv
import math
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from qhawai_features.mes import Mes
from qhawai_features.spi import ParametrosSPI
from qhawai_features.variables_modelo import VARIABLES_MODELO
from shapely.geometry import mapping

from qhawai.aplicacion.puertos import EstacionDTO, PuntoSPI
from qhawai.aplicacion.puertos_datos import (
    CeldaDTO,
    DiaMedido,
    FeatureModelo,
    InfoModelo,
    Instancia,
    ModeloAsignado,
    PrediccionRegistro,
    RegistroCarga,
    RespuestaInferencia,
    ResultadoEstacion,
    ResultadoInferencia,
    RiesgoZona,
    VersionModelo,
    ZonaDTO,
)
from qhawai.dominio.errores import Conflicto, ErrorServicioExterno
from qhawai.dominio.riesgo import CondicionENSO


class EstacionesMemoria:
    def __init__(self, estaciones: Iterable[EstacionDTO] = ()) -> None:
        self.datos = {e.id: e for e in estaciones}

    @classmethod
    def desde_seed(cls) -> EstacionesMemoria:
        from qhawai.adaptadores.entrada.seed import ruta_seed
        from qhawai.adaptadores.salida.geografia import geografia_provisional

        _, _, distritos = geografia_provisional()
        from shapely import Point

        with ruta_seed("estaciones.csv").open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        estaciones = []
        for i, fila in enumerate(filas, start=1):
            lat, lon = float(fila["latitud"]), float(fila["longitud"])
            ubigeo = next((d.ubigeo for d in distritos if d.geom.contains(Point(lon, lat))), None)
            estaciones.append(
                EstacionDTO(i, fila["codigo"], fila["nombre"], fila["provincia"], fila["distrito"],
                            ubigeo, lat, lon, float(fila["altitud_m"]))
            )  # fmt: skip
        return cls(estaciones)

    def listar_activas(self) -> list[EstacionDTO]:
        return sorted(self.datos.values(), key=lambda e: e.id)

    def por_id(self, estacion_id: int) -> EstacionDTO | None:
        return self.datos.get(estacion_id)

    def por_codigos(self, codigos: Iterable[str]) -> dict[str, EstacionDTO]:
        buscados = set(codigos)
        return {e.codigo: e for e in self.datos.values() if e.codigo in buscados}


class MedicionesMemoria:
    def __init__(self) -> None:
        self.diarios_por_estacion: dict[int, dict[date, DiaMedido]] = {}
        self.mensual_por_estacion: dict[int, dict[Mes, float | None]] = {}
        self.spi_por_estacion: dict[tuple[int, int], dict[Mes, float]] = {}
        self.parametros_por_estacion: dict[int, dict[int, dict[int, ParametrosSPI]]] = {}
        self.cargas: dict[str, int] = {}
        self.registros: list[RegistroCarga] = []
        self.origenes: dict[int, dict[Mes, str]] = {}

    def carga_por_hash(self, sha256: str) -> int | None:
        return self.cargas.get(sha256)

    def diarios(self, estacion_id: int) -> dict[date, DiaMedido]:
        return dict(self.diarios_por_estacion.get(estacion_id, {}))

    def parametros(self, estacion_id: int) -> dict[int, dict[int, ParametrosSPI]]:
        return dict(self.parametros_por_estacion.get(estacion_id, {}))

    def aplicar_carga(
        self, registro: RegistroCarga, resultados: Sequence[ResultadoEstacion]
    ) -> int:
        for r in resultados:
            self.diarios_por_estacion.setdefault(r.estacion_id, {}).update(r.diarios)
            self.mensual_por_estacion[r.estacion_id] = {
                m: v.precipitacion_mm for m, v in r.mensual.items()
            }
            nuevos = {Mes.de_fecha(f) for f in r.diarios}
            origenes = self.origenes.setdefault(r.estacion_id, {})
            for m in r.mensual:
                if m in nuevos or m not in origenes:
                    origenes[m] = r.origen
            for escala, serie in r.spi.items():
                self.spi_por_estacion[(r.estacion_id, escala)] = dict(serie)
            if r.parametros is not None:
                self.parametros_por_estacion[r.estacion_id] = r.parametros
        carga_id = len(self.registros) + 1
        self.cargas[registro.sha256] = carga_id
        self.registros.append(registro)
        return carga_id

    def mensual(self, estacion_id: int) -> dict[Mes, float | None]:
        return dict(self.mensual_por_estacion.get(estacion_id, {}))

    def spi_serie(self, estacion_id: int, escala: int) -> dict[Mes, float]:
        return dict(self.spi_por_estacion.get((estacion_id, escala), {}))

    def guardar_parametros(self, estacion_id, parametros, periodo: str) -> None:
        self.parametros_por_estacion[estacion_id] = {k: dict(v) for k, v in parametros.items()}

    def meses_cargados(self, estacion_id: int) -> dict[Mes, str]:
        return dict(self.origenes.get(estacion_id, {}))

    # SerieRepository (compatibilidad con el puerto del enunciado)
    def obtener_spi(
        self, estacion_id: int, escala: int, desde: date, hasta: date
    ) -> list[PuntoSPI]:
        from qhawai_features.spi import categoria_spi

        return [
            PuntoSPI(m.primer_dia(), v, categoria_spi(v))
            for m, v in sorted(self.spi_serie(estacion_id, escala).items())
            if desde <= m.primer_dia() <= hasta
        ]


class ModelosMemoria:
    def __init__(self) -> None:
        self.versiones: dict[str, VersionModelo] = {}
        self.asignadas: dict[str, str] = {}  # ranura → versión

    def asignaciones(self) -> dict[str, ModeloAsignado]:
        resultado = {}
        for ranura, version in self.asignadas.items():
            v = self.versiones[version]
            resultado[ranura] = ModeloAsignado(
                v.id,
                v.version,
                ranura,
                v.features,
                v.umbral or 0.5,
                v.mes_ciclico,
                v.sha256_artefacto,
            )
        return resultado

    def por_version(self, version: str) -> VersionModelo | None:
        v = self.versiones.get(version)
        return (
            replace(v, ranuras=tuple(r for r, x in self.asignadas.items() if x == version))
            if v
            else None
        )

    def listar(self) -> list[VersionModelo]:
        return [self.por_version(v) for v in self.versiones]  # type: ignore[misc]

    def registrar(
        self,
        version: str,
        sha256_artefacto: str,
        sha256_metadatos: str,
        usuario_id: uuid.UUID | None,
    ) -> VersionModelo:
        if version in self.versiones:
            raise Conflicto("la versión ya está registrada")
        # (versión, ranura) se guardan juntos; el id es correlativo.
        v = VersionModelo(len(self.versiones) + 1, version, sha256_artefacto, sha256_metadatos,
                          "registrado", datetime.now())  # fmt: skip
        self.versiones[version] = v
        return v

    def guardar_detalle(self, version, algoritmo, umbral, features, metricas) -> None:
        v = self.versiones[version]
        v.algoritmo, v.umbral, v.metricas = algoritmo, umbral, dict(metricas)
        v.features = tuple(FeatureModelo(f, f) for f in features)

    def asignar(
        self, ranura: str, version: VersionModelo, info: InfoModelo, usuario_id, ahora
    ) -> None:
        v = self.versiones[version.version]
        v.algoritmo, v.features, v.umbral = info.algoritmo, info.features, info.umbral
        v.metricas = v.metricas or dict(info.metricas)
        v.mes_ciclico, v.estado = info.mes_ciclico, "en_uso"
        self.asignadas[ranura] = v.version
        for otra in self.versiones.values():
            if otra.version not in self.asignadas.values() and otra.estado == "en_uso":
                otra.estado = "retirado"


class PrediccionesMemoria:
    """Las consultas por fecha/estación devuelven solo horizonte 1; los escenarios van aparte."""

    def __init__(self) -> None:
        self.todas: dict[tuple[int, Mes, int, int], PrediccionRegistro] = {}

    @property
    def datos(self) -> dict[tuple[int, Mes, int], PrediccionRegistro]:
        return {(e, f, m): p for (e, f, m, h), p in self.todas.items() if h == 1}

    def guardar(self, predicciones: Sequence[PrediccionRegistro]) -> None:
        for p in predicciones:
            clave = (p.estacion_id, p.fecha_objetivo, p.modelo_version_id, p.horizonte)
            previa = self.todas.get(clave)
            version = p.modelo_version or (previa.modelo_version if previa else "")
            verificacion = {}
            if previa and previa.verificado_en and p.verificado_en is None:
                verificacion = {"sequia_real": previa.sequia_real, "spi3_real": previa.spi3_real,
                                "verificado_en": previa.verificado_en,
                                "acierto": p.es_sequia == previa.sequia_real}  # fmt: skip
            self.todas[clave] = replace(
                p, modelo_version=version, creado_en=previa.creado_en if previa else datetime.now(),
                **verificacion,
            )  # fmt: skip

    def escenarios(self, modelo_version_id: int) -> list[PrediccionRegistro]:
        ultimas = self.ultimas_por_estacion(modelo_version_id)
        return sorted(
            (p for (e, _, m, h), p in self.todas.items()
             if m == modelo_version_id and h > 1 and e in ultimas and p.fecha_base == ultimas[e].fecha_base),
            key=lambda p: (p.estacion_id, p.horizonte),
        )  # fmt: skip

    def verificar(self, estacion_id: int, fecha_objetivo: Mes, spi3_real: float, ahora) -> int:
        n = 0
        for clave, p in self.todas.items():
            if clave[0] == estacion_id and clave[1] == fecha_objetivo:
                real = spi3_real <= -1.0
                self.todas[clave] = replace(p, sequia_real=real, spi3_real=spi3_real,
                                            acierto=p.es_sequia == real, verificado_en=ahora)  # fmt: skip
                n += 1
        return n

    def verificadas(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]:
        return sorted(
            (
                p
                for p in self.todas.values()
                if p.verificado_en and desde <= p.fecha_objetivo <= hasta
            ),
            key=lambda p: (p.fecha_objetivo, p.estacion_id, p.horizonte),
        )

    def por_fecha(self, fecha_objetivo: Mes, modelo_version_id: int) -> list[PrediccionRegistro]:
        return sorted(
            (
                p
                for (_, f, m), p in self.datos.items()
                if f == fecha_objetivo and m == modelo_version_id
            ),
            key=lambda p: p.estacion_id,
        )

    def por_estacion(
        self, estacion_id: int, modelo_version_id: int, limite: int
    ) -> list[PrediccionRegistro]:
        return sorted(
            (
                p
                for (e, _, m), p in self.datos.items()
                if e == estacion_id and m == modelo_version_id
            ),
            key=lambda p: p.fecha_objetivo,
            reverse=True,
        )[:limite]

    def ultima_fecha_objetivo(self, modelo_version_id: int) -> Mes | None:
        return max((f for (_, f, m) in self.datos if m == modelo_version_id), default=None)

    def en_ventana(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]:
        return [p for (_, f, _), p in self.datos.items() if desde <= f <= hasta]

    def ultimas_por_estacion(self, modelo_version_id: int) -> dict[int, PrediccionRegistro]:
        resultado: dict[int, PrediccionRegistro] = {}
        for (e, f, m), p in self.datos.items():
            if m == modelo_version_id and (e not in resultado or f > resultado[e].fecha_objetivo):
                resultado[e] = p
        return resultado


class EnsoMemoria:
    def __init__(self) -> None:
        self.datos: dict[Mes, dict[str, Any]] = {}

    def todos(self) -> dict[Mes, CondicionENSO]:
        return {m: CondicionENSO(d["condicion"]) for m, d in self.datos.items()}

    def listar(self, desde: Mes, hasta: Mes) -> list[dict[str, Any]]:
        return [
            {"mes": str(m), **d}
            for m, d in sorted(self.datos.items(), reverse=True)
            if desde <= m <= hasta
        ]

    def guardar(self, mes: Mes, datos: Mapping[str, Any], usuario_id: uuid.UUID | None) -> None:
        self.datos[mes] = {
            "fuente": "ICEN - ENFEN",
            **{k: v for k, v in datos.items() if v is not None},
        }

    def eliminar(self, mes: Mes) -> bool:
        return self.datos.pop(mes, None) is not None


class GeografiaMemoria:
    """Geografía provisional (la misma que siembra `qhawai seed`)."""

    def __init__(self, resolucion: float = 0.1) -> None:
        from qhawai.adaptadores.salida.geografia import (
            area_km2,
            generar_grilla,
            geografia_provisional,
        )

        departamento, provincias, distritos = geografia_provisional()
        self.resolucion = resolucion
        self._celdas = [
            CeldaDTO(i, c.fila, c.columna, c.lon, c.lat, c.distrito_ubigeo)
            for i, c in enumerate(generar_grilla(departamento, distritos, resolucion), start=1)
        ]
        nombres_prov = {p.ubigeo: p.nombre for p in provincias}

        def zona(z, provincia) -> ZonaDTO:
            punto = z.punto_interior
            geo = mapping(z.geom.simplify(0.01))
            return ZonaDTO(z.ubigeo, z.nombre, z.provincia_ubigeo, provincia, round(area_km2(z.geom), 2),
                           punto.y, punto.x, geo)  # fmt: skip

        self._distritos = [zona(d, nombres_prov[d.provincia_ubigeo]) for d in distritos]
        self._provincias = [zona(p, p.nombre) for p in provincias]

    def celdas(self) -> tuple[float, list[CeldaDTO]]:
        return self.resolucion, self._celdas

    def distritos(self) -> list[ZonaDTO]:
        return self._distritos

    def provincias(self) -> list[ZonaDTO]:
        return self._provincias


class MapaMemoria:
    def __init__(self) -> None:
        self.capas: dict[tuple[str, Mes, int], tuple[str, str]] = {}
        self.zonas: dict[tuple[str, Mes, int], RiesgoZona] = {}

    def guardar_capas(self, fecha_objetivo, modelo_version_id, capas, zonas) -> None:
        for tipo, valor in capas.items():
            self.capas[(tipo, fecha_objetivo, modelo_version_id)] = valor
        for z in zonas:
            self.zonas[(z.ubigeo, fecha_objetivo, modelo_version_id)] = z

    def capa(
        self, tipo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> tuple[str, str] | None:
        return self.capas.get((tipo, fecha_objetivo, modelo_version_id))

    def ultima_fecha(self, modelo_version_id: int) -> Mes | None:
        return max((f for (_, f, m) in self.capas if m == modelo_version_id), default=None)

    def riesgo_zona(
        self, ubigeo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> RiesgoZona | None:
        return self.zonas.get((ubigeo, fecha_objetivo, modelo_version_id))

    def historial_zona(
        self, ubigeo, modelo_version_id, desde, hasta
    ) -> list[tuple[Mes, RiesgoZona]]:
        return sorted(
            (f, z) for (u, f, m), z in self.zonas.items()
            if u == ubigeo and m == modelo_version_id and desde <= f <= hasta
        )  # fmt: skip


FEATURES_EJEMPLO = tuple(FeatureModelo(n, n) for n in VARIABLES_MODELO)


class PredictorFalso:
    """Predictor determinista (logística sobre SPI-3) para pruebas y demo sin ml-service."""

    def __init__(
        self, version: str = "ejemplo-falso", umbral: float = 0.4, sesgo: float = 0.0
    ) -> None:
        self.version, self.umbral, self.sesgo = version, umbral, sesgo
        self.disponible = True
        self.llamadas = 0

    def predecir(self, instancias: Sequence[Instancia]) -> RespuestaInferencia:
        if not self.disponible:
            from qhawai.dominio.errores import ServicioNoDisponible

            raise ServicioNoDisponible("ml-service no disponible")
        self.llamadas += 1
        resultados = []
        for i in instancias:
            if "spi3" not in i.features:
                raise ErrorServicioExterno("faltan features", tipo="features-incompatibles")
            z = -1.8 * i.features["spi3"] - 1.0 + self.sesgo
            p = round(1 / (1 + math.exp(-z)), 4)
            resultados.append(ResultadoInferencia(i.estacion_id, i.fecha_base, p, p >= self.umbral))
        return RespuestaInferencia(self.version, self.umbral, resultados, "f" * 64)

    def info(self) -> InfoModelo:
        return InfoModelo(
            self.version, "Falso", FEATURES_EJEMPLO, self.umbral, "f" * 64, "e" * 64, "1.9.1"
        )

    def entrenar(self, version, variables, filas, familia=None) -> dict[str, Any]:
        """Candidato falso: métricas fijas (sirve para probar la regla de activación)."""
        self.entrenamientos = getattr(self, "entrenamientos", 0) + 1
        f1 = getattr(self, "f1_candidato", 0.65)
        return {
            "version": version, "algoritmo": "Random Forest" if familia == "random_forest" else "Falso",
            "umbral": self.umbral,
            "metricas": {c: {"f1": f1, "recall": 0.8, "exactitud_balanceada": 0.8, "n": 10}
                         for c in ("entrenamiento", "validacion", "prueba")},
            "metricas_activo_prueba": {"f1": getattr(self, "f1_activo", 0.636), "recall": 0.8, "n": 10},
            "sha256_artefacto": "a" * 64, "sha256_metadatos": "b" * 64,
            "filas": {"entrenamiento": len(filas), "validacion": 0, "prueba": 0},
        }  # fmt: skip

    def recargar(self, version: str, sha256_artefacto: str, sha256_metadatos: str) -> InfoModelo:
        self.version = version
        return replace(
            self.info(), sha256_artefacto=sha256_artefacto, sha256_metadatos=sha256_metadatos
        )
