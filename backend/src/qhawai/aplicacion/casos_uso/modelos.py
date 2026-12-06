"""Gestión de modelos por ranura y métricas en operación (M7: CU-08, CU-09, CU-27)."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from qhawai_features.mes import Mes

from qhawai.aplicacion.puertos import EstacionRepository, RelojPort
from qhawai.aplicacion.puertos_datos import (
    MedicionRepository,
    ModeloRepository,
    PrediccionRegistro,
    PrediccionRepository,
    PredictorPort,
    VersionModelo,
)
from qhawai.dominio.errores import (
    ErrorServicioExterno,
    ErrorValidacion,
    NoEncontrado,
    ServicioNoDisponible,
)

PATRON_VERSION = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
PATRON_SHA256 = re.compile(r"^[0-9a-f]{64}$")
RANURAS = ("estandar", "mejor")
UMBRAL_SEQUIA_SPI = -1.0


@dataclass
class ServicioModelos:
    modelos: ModeloRepository
    predictores: Mapping[str, PredictorPort]
    predicciones: PrediccionRepository
    mediciones: MedicionRepository
    estaciones: EstacionRepository
    reloj: RelojPort
    generar: Callable[..., object]
    invalidar: Callable[[], None]

    def registrar(
        self,
        version: str,
        sha256_artefacto: str,
        sha256_metadatos: str,
        usuario_id: uuid.UUID | None,
    ) -> VersionModelo:
        if not PATRON_VERSION.fullmatch(version):
            raise ErrorValidacion("nombre de versión inválido")
        for h in (sha256_artefacto, sha256_metadatos):
            if not PATRON_SHA256.fullmatch(h):
                raise ErrorValidacion("los hashes deben ser SHA-256 en hexadecimal minúsculas")
        return self.modelos.registrar(version, sha256_artefacto, sha256_metadatos, usuario_id)

    def activar(
        self, version: str, ranura: str, usuario_id: uuid.UUID | None, regenerar: bool = True
    ) -> tuple[VersionModelo, object | None]:
        if ranura not in RANURAS:
            raise ErrorValidacion("ranura inválida")
        registrada = self.modelos.por_version(version)
        if registrada is None:
            raise NoEncontrado("versión no registrada")
        # El ml-service verifica los hashes ANTES de deserializar (SEG-01).
        info = self.predictores[ranura].recargar(
            version, registrada.sha256_artefacto, registrada.sha256_metadatos
        )
        if (info.version, info.sha256_artefacto, info.sha256_metadatos) != (
            registrada.version, registrada.sha256_artefacto, registrada.sha256_metadatos,
        ):  # fmt: skip
            raise ErrorServicioExterno("el ml-service cargó un artefacto distinto al registrado")
        self.modelos.asignar(ranura, registrada, info, usuario_id, self.reloj.ahora())
        self.invalidar()
        generacion = self.generar() if regenerar else None
        return self.modelos.por_version(version), generacion  # type: ignore[return-value]

    def listar(self) -> list[VersionModelo]:
        return self.modelos.listar()

    def estado_ranuras(self) -> list[dict[str, object]]:
        asignaciones = self.modelos.asignaciones()
        estado = []
        for ranura in RANURAS:
            asignada = asignaciones.get(ranura)
            fila: dict[str, object] = {
                "ranura": ranura,
                "asignada": asignada.version if asignada else None,
            }
            try:
                info = self.predictores[ranura].info()
                fila["cargado"] = _info(info)
                fila["sincronizado"] = (
                    bool(asignada)
                    and info.version == asignada.version
                    and (info.sha256_artefacto == asignada.sha256_artefacto)
                )
                fila["error"] = None
            except (ServicioNoDisponible, ErrorServicioExterno) as error:
                fila.update(cargado=None, sincronizado=False, error=str(error))
            estado.append(fila)
        return estado

    def metricas(self, desde: Mes, hasta: Mes) -> dict[str, object]:
        observados = {
            e.id: self.mediciones.spi_serie(e.id, 3) for e in self.estaciones.listar_activas()
        }
        por_version: dict[int, list[PrediccionRegistro]] = {}
        for p in self.predicciones.en_ventana(desde, hasta):
            por_version.setdefault(p.modelo_version_id, []).append(p)
        resultado = []
        for v in self.modelos.listar():
            preds = por_version.get(v.id, [])
            pares = [
                (p, observados[p.estacion_id][p.fecha_objetivo])
                for p in preds
                if p.fecha_objetivo in observados.get(p.estacion_id, {})
            ]
            resultado.append({
                "version": v.version,
                "ranuras": list(v.ranuras),
                "offline": v.metricas or {},
                "operacion": evaluar([(p.probabilidad_modelo, p.umbral, o <= UMBRAL_SEQUIA_SPI) for p, o in pares]),
                "operacion_ajustada": evaluar([(p.riesgo_ajustado, p.umbral, o <= UMBRAL_SEQUIA_SPI) for p, o in pares]),
            })  # fmt: skip
        return {"desde": str(desde), "hasta": str(hasta), "versiones": resultado}


def evaluar(muestras: Sequence[tuple[float, float, bool]]) -> dict[str, float | int | None]:
    """Métricas de clasificación en Python puro: [(probabilidad, umbral, real)]."""
    n = len(muestras)
    vp = sum(1 for p, u, r in muestras if p >= u and r)
    fp = sum(1 for p, u, r in muestras if p >= u and not r)
    fn = sum(1 for p, u, r in muestras if p < u and r)
    vn = n - vp - fp - fn

    def div(a: float, b: float) -> float | None:
        return round(a / b, 4) if b else None

    precision, recall = div(vp, vp + fp), div(vp, vp + fn)
    f1 = (
        div(2 * precision * recall, precision + recall)
        if precision and recall
        else (0.0 if n else None)
    )
    return {
        "n": n, "vp": vp, "fp": fp, "vn": vn, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "exactitud": div(vp + vn, n),
        "brier": div(sum((p - r) ** 2 for p, _, r in muestras), n),
        "roc_auc": _auc([(p, r) for p, _, r in muestras]),
    }  # fmt: skip


def _auc(pares: Sequence[tuple[float, bool]]) -> float | None:
    """ROC-AUC por rangos (Mann-Whitney), con empates promediados."""
    positivos = sum(1 for _, r in pares if r)
    negativos = len(pares) - positivos
    if not positivos or not negativos:
        return None
    ordenados = sorted(pares, key=lambda x: x[0])
    rangos: list[float] = [0.0] * len(ordenados)
    i = 0
    while i < len(ordenados):
        j = i
        while j + 1 < len(ordenados) and ordenados[j + 1][0] == ordenados[i][0]:
            j += 1
        for k in range(i, j + 1):
            rangos[k] = (i + j) / 2 + 1
        i = j + 1
    suma = sum(r for r, (_, real) in zip(rangos, ordenados, strict=True) if real)
    return round((suma - positivos * (positivos + 1) / 2) / (positivos * negativos), 4)


def _info(info) -> dict[str, object]:
    return {
        "version": info.version, "algoritmo": info.algoritmo, "sklearn_version": info.sklearn_version,
        "features": [{"columna": f.columna, "canonico": f.canonico} for f in info.features],
        "umbral": info.umbral, "metricas": info.metricas, "sha256_artefacto": info.sha256_artefacto,
        "sha256_metadatos": info.sha256_metadatos, "cargado_en": info.cargado_en,
    }  # fmt: skip
