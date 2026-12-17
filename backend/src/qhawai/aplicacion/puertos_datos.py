"""Puertos y DTOs de datos, predicciones, modelos, ENSO y mapa (núcleo, M4, M5, M7)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Protocol

from qhawai_features.agregacion import ValorMensual
from qhawai_features.mes import Mes
from qhawai_features.spi import ParametrosSPI

from qhawai.aplicacion.puertos import EstacionDTO, PuntoSPI
from qhawai.dominio.riesgo import CondicionENSO

# ───────────────────────────── Carga de datos ─────────────────────────────


@dataclass(frozen=True, slots=True)
class DiaMedido:
    precipitacion_mm: float | None
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    humedad_rel: float | None = None


@dataclass(frozen=True, slots=True)
class FilaCSV:
    numero: int
    codigo: str
    fecha: date
    dia: DiaMedido


@dataclass(slots=True)
class LecturaCSV:
    filas: list[FilaCSV] = field(default_factory=list)
    rechazos: list[tuple[int, str]] = field(default_factory=list)
    valores_nulos: int = 0
    filas_leidas: int = 0


@dataclass(slots=True)
class ResultadoEstacion:
    """Todo lo que se persiste para una estación en una carga (una sola transacción)."""

    estacion_id: int
    diarios: dict[date, DiaMedido]
    mensual: dict[Mes, ValorMensual]
    spi: dict[int, dict[Mes, float]]
    parametros: dict[int, dict[int, ParametrosSPI]] | None = None  # se guardan solo si no es None
    origen: str = "carga"  # historico (Excel SENAMHI 1993-2025) | carga (CSV mensual del admin)


@dataclass(frozen=True, slots=True)
class RegistroCarga:
    usuario_id: uuid.UUID | None
    nombre_archivo: str
    sha256: str
    filas_leidas: int
    filas_insertadas: int
    filas_actualizadas: int
    filas_rechazadas: int
    valores_nulos: int
    meses_recalculados: int
    meses_nulos: int


class MedicionRepository(Protocol):
    def carga_por_hash(self, sha256: str) -> int | None: ...
    def diarios(self, estacion_id: int) -> dict[date, DiaMedido]: ...
    def parametros(self, estacion_id: int) -> dict[int, dict[int, ParametrosSPI]]: ...
    def aplicar_carga(
        self, registro: RegistroCarga, resultados: Sequence[ResultadoEstacion]
    ) -> int:
        """Persiste todo atómicamente y devuelve el id de la carga."""
        ...

    def mensual(self, estacion_id: int) -> dict[Mes, float | None]: ...
    def spi_serie(self, estacion_id: int, escala: int) -> dict[Mes, float]: ...
    def guardar_parametros(
        self, estacion_id: int, parametros: Mapping[int, Mapping[int, ParametrosSPI]], periodo: str
    ) -> None:
        """Guarda los parámetros gamma FIJOS (spi_params.json). Nunca se recalculan en la app."""
        ...

    def meses_cargados(self, estacion_id: int) -> dict[Mes, str]:
        """Mes → origen de los meses que ya tienen dato mensual."""
        ...


# ───────────────────────────── Modelos (M7) ─────────────────────────────


@dataclass(frozen=True, slots=True)
class FeatureModelo:
    columna: str
    canonico: str


@dataclass(frozen=True, slots=True)
class ModeloAsignado:
    id: int
    version: str
    ranura: str
    features: tuple[FeatureModelo, ...]
    umbral: float
    mes_ciclico: str = "t"
    sha256_artefacto: str = ""


@dataclass(slots=True)
class VersionModelo:
    id: int
    version: str
    sha256_artefacto: str
    sha256_metadatos: str
    estado: str
    registrado_en: datetime
    algoritmo: str | None = None
    features: tuple[FeatureModelo, ...] = ()
    umbral: float | None = None
    metricas: dict[str, float] | None = None
    mes_ciclico: str = "t"
    ranuras: tuple[str, ...] = ()


class ModeloRepository(Protocol):
    def asignaciones(self) -> dict[str, ModeloAsignado]: ...
    def por_version(self, version: str) -> VersionModelo | None: ...
    def listar(self) -> list[VersionModelo]: ...
    def registrar(
        self,
        version: str,
        sha256_artefacto: str,
        sha256_metadatos: str,
        usuario_id: uuid.UUID | None,
    ) -> VersionModelo: ...
    def asignar(
        self,
        ranura: str,
        version: VersionModelo,
        info: InfoModelo,
        usuario_id: uuid.UUID | None,
        ahora: datetime,
    ) -> None: ...
    def guardar_detalle(
        self,
        version: str,
        algoritmo: str,
        umbral: float,
        features: Sequence[str],
        metricas: Mapping[str, Any],
    ) -> None:
        """Guarda algoritmo, umbral, variables y métricas de una versión (aunque no se active)."""
        ...


# ───────────────────────────── Predictor (ml-service) ─────────────────────────────


@dataclass(frozen=True, slots=True)
class Instancia:
    estacion_id: int
    fecha_base: Mes
    features: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class ResultadoInferencia:
    estacion_id: int
    fecha_base: Mes
    probabilidad: float
    es_sequia: bool


@dataclass(frozen=True, slots=True)
class RespuestaInferencia:
    modelo_version: str
    umbral: float
    resultados: list[ResultadoInferencia]
    sha256_artefacto: str = ""


@dataclass(frozen=True, slots=True)
class InfoModelo:
    version: str
    algoritmo: str
    features: tuple[FeatureModelo, ...]
    umbral: float
    sha256_artefacto: str
    sha256_metadatos: str
    sklearn_version: str = ""
    mes_ciclico: str = "t"
    metricas: dict[str, float] = field(default_factory=dict)
    cargado_en: str = ""


@dataclass(frozen=True, slots=True)
class FilaEntrenamiento:
    anio: int
    variables: Mapping[str, float]
    sequia_t1: int


class PredictorPort(Protocol):
    def predecir(self, instancias: Sequence[Instancia]) -> RespuestaInferencia: ...
    def info(self) -> InfoModelo: ...
    def recargar(
        self, version: str, sha256_artefacto: str, sha256_metadatos: str
    ) -> InfoModelo: ...
    def entrenar(
        self,
        version: str,
        variables: Sequence[str],
        filas: Sequence[FilaEntrenamiento],
        familia: str | None = None,
    ) -> dict[str, Any]:
        """Entrena un candidato (procedimiento del notebook) sin activarlo.

        `familia` fija el algoritmo ("random_forest" en la ranura de pago); None = el mejor en
        validación.
        """
        ...


# ───────────────────────────── Predicciones ─────────────────────────────


@dataclass(frozen=True, slots=True)
class PrediccionRegistro:
    estacion_id: int
    modelo_version_id: int
    fecha_base: Mes
    fecha_objetivo: Mes
    probabilidad_modelo: float
    riesgo_ajustado: float
    ajuste_enso_aplicado: bool
    condicion_enso: str
    mes_enso: Mes | None
    factor_enso: float
    es_sequia: bool
    nivel_riesgo: str
    umbral: float
    modelo_version: str = ""
    creado_en: datetime | None = None
    horizonte: int = 1  # meses entre fecha_base (último mes observado) y fecha_objetivo
    es_escenario: bool = False  # t+2 y t+3: la lluvia futura se rellena con la climatología
    sequia_real: bool | None = None  # verificación: SPI-3 real del mes objetivo ≤ −1
    spi3_real: float | None = None
    acierto: bool | None = None
    verificado_en: datetime | None = None


class PrediccionRepository(Protocol):
    def guardar(self, predicciones: Sequence[PrediccionRegistro]) -> None:
        """Upsert por (estación, fecha_objetivo, modelo) y sincroniza la alerta asociada."""
        ...

    def por_fecha(
        self, fecha_objetivo: Mes, modelo_version_id: int
    ) -> list[PrediccionRegistro]: ...
    def por_estacion(
        self, estacion_id: int, modelo_version_id: int, limite: int
    ) -> list[PrediccionRegistro]: ...
    def ultima_fecha_objetivo(self, modelo_version_id: int) -> Mes | None: ...
    def en_ventana(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]: ...
    def ultimas_por_estacion(self, modelo_version_id: int) -> dict[int, PrediccionRegistro]: ...
    def escenarios(self, modelo_version_id: int) -> list[PrediccionRegistro]:
        """Predicciones de horizonte 2 y 3 hechas desde la última fecha base de cada estación."""
        ...

    def verificar(
        self, estacion_id: int, fecha_objetivo: Mes, spi3_real: float, ahora: datetime
    ) -> int:
        """Registra el SPI-3 real en todas las predicciones de ese mes y estación."""
        ...

    def verificadas(self, desde: Mes, hasta: Mes) -> list[PrediccionRegistro]: ...


class EnsoRepository(Protocol):
    def todos(self) -> dict[Mes, CondicionENSO]: ...
    def listar(self, desde: Mes, hasta: Mes) -> list[dict[str, Any]]: ...
    def guardar(self, mes: Mes, datos: Mapping[str, Any], usuario_id: uuid.UUID | None) -> None: ...
    def eliminar(self, mes: Mes) -> bool: ...


# ───────────────────────────── Geografía y mapa (M5) ─────────────────────────────


@dataclass(frozen=True, slots=True)
class CeldaDTO:
    id: int
    fila: int
    columna: int
    lon: float
    lat: float
    distrito_ubigeo: str | None


@dataclass(frozen=True, slots=True)
class ZonaDTO:
    ubigeo: str
    nombre: str
    provincia_ubigeo: str | None
    provincia: str | None
    area_km2: float
    punto_lat: float
    punto_lon: float
    geometria: Mapping[str, Any]  # GeoJSON simplificado


class GeografiaRepository(Protocol):
    def celdas(self) -> tuple[float, list[CeldaDTO]]:
        """(resolución en grados, celdas)."""
        ...

    def distritos(self) -> list[ZonaDTO]: ...
    def provincias(self) -> list[ZonaDTO]: ...


@dataclass(frozen=True, slots=True)
class RiesgoZona:
    ubigeo: str
    nivel_zona: str  # distrito | provincia
    nombre: str
    provincia: str | None
    probabilidad_modelo: float
    riesgo_ajustado: float
    riesgo_max: float | None
    nivel_riesgo: str
    confianza: str
    distancia_km: float
    estacion_cercana_id: int
    estacion_cercana: str
    ajuste_enso_aplicado: bool


class MapaRepository(Protocol):
    def guardar_capas(
        self,
        fecha_objetivo: Mes,
        modelo_version_id: int,
        capas: Mapping[str, tuple[str, str]],  # tipo → (json, etag)
        zonas: Sequence[RiesgoZona],
    ) -> None: ...
    def capa(
        self, tipo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> tuple[str, str] | None: ...
    def ultima_fecha(self, modelo_version_id: int) -> Mes | None: ...
    def riesgo_zona(
        self, ubigeo: str, fecha_objetivo: Mes, modelo_version_id: int
    ) -> RiesgoZona | None: ...
    def historial_zona(
        self, ubigeo: str, modelo_version_id: int, desde: Mes, hasta: Mes
    ) -> list[tuple[Mes, RiesgoZona]]: ...


__all__ = ["EstacionDTO", "PuntoSPI"]
