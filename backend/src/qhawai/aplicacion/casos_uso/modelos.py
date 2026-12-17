"""Gestión de modelos por ranura y métricas en operación (M7: CU-08, CU-09, CU-27)."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from qhawai_features.mes import Mes
from qhawai_features.variables_modelo import VARIABLES_MODELO

from qhawai.aplicacion.casos_uso.metricas_modelo import f1_prueba
from qhawai.aplicacion.casos_uso.pipeline import cargar_region, sincronizar_predictor
from qhawai.aplicacion.puertos import EstacionRepository, RelojPort
from qhawai.aplicacion.puertos_datos import (
    FilaEntrenamiento,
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
# Algoritmo que se entrena para cada ranura (ADR-37): la de pago usa Random Forest; la estándar
# elige la familia con mejor F1 en validación, como el notebook (hoy, el árbol de decisión).
FAMILIA_POR_RANURA: dict[str, str | None] = {"estandar": None, "mejor": "random_forest"}
UMBRAL_SEQUIA_SPI = -1.0
INICIO_MESES_NUEVOS = Mes(2026, 1)  # primer mes posterior al histórico 1993-2025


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

    # ─────────────── Reentrenamiento (botón del admin, nunca automático) ───────────────

    def dataset(self) -> list[FilaEntrenamiento]:
        """Filas completas (17 variables + SPI-3 real de t+1) de todas las estaciones y meses."""
        region = cargar_region(self.estaciones, self.mediciones)
        meses = sorted({m for serie in region.mensual.values() for m in serie})
        if not meses:
            return []
        filas = region.variables(meses).values()
        return [
            FilaEntrenamiento(
                f.mes.anio, {k: float(v) for k, v in f.valores.items()}, int(f.sequia_t1)
            )  # type: ignore[arg-type]
            for f in sorted(filas, key=lambda f: (f.codigo, f.mes))
            if f.completa and f.sequia_t1 is not None
        ]

    def _siguiente_version(self) -> str:
        numeros = [
            int(m[1]) for v in self.modelos.listar() if (m := re.fullmatch(r"v(\d+)", v.version))
        ]
        return f"v{max(numeros, default=0) + 1}"

    def reentrenar(
        self, usuario_id: uuid.UUID | None, ranura: str = "estandar"
    ) -> dict[str, object]:
        """Entrena un candidato para la ranura y lo activa SOLO en ella, y solo si su F1 en
        prueba (2020-2025) no es menor que el del modelo activo de esa ranura."""
        if ranura not in FAMILIA_POR_RANURA:
            raise ErrorValidacion("ranura inválida")
        filas = self.dataset()
        if not filas:
            raise ErrorValidacion("no hay datos suficientes para entrenar", tipo="sin-datos")
        activo = self.modelos.asignaciones().get(ranura)
        estandar = self.modelos.asignaciones().get("estandar")
        if estandar is not None:  # ml-estandar compara el candidato con el modelo que tenga cargado
            sincronizar_predictor(self.predictores["estandar"], self.modelos, estandar)
        version = self._siguiente_version()
        # Siempre entrena ml-estandar: es el único contenedor con el volumen de modelos escribible.
        resultado = self.predictores["estandar"].entrenar(
            version, VARIABLES_MODELO, filas, familia=FAMILIA_POR_RANURA[ranura]
        )
        candidata = self.registrar(
            version, resultado["sha256_artefacto"], resultado["sha256_metadatos"], usuario_id
        )
        metricas = {**resultado["metricas"], "activo_prueba": resultado.get("metricas_activo_prueba"),
                    "filas": resultado.get("filas")}  # fmt: skip
        self.modelos.guardar_detalle(
            version, resultado["algoritmo"], resultado["umbral"], VARIABLES_MODELO, metricas
        )
        f1_nuevo = resultado["metricas"]["prueba"]["f1"]
        if ranura == "estandar":  # ml-estandar evaluó el modelo activo con los mismos datos
            f1_activo = (resultado.get("metricas_activo_prueba") or {}).get("f1")
        else:  # en la otra ranura se usa el F1 en prueba que quedó registrado del activo
            f1_activo = f1_prueba(self.modelos.por_version(activo.version)) if activo else None
        if activo is None:
            decision, motivo = True, "no había modelo activo"
        elif f1_activo is None:
            decision = False
            motivo = ("el modelo activo usa otras variables: no se puede comparar" if ranura == "estandar"
                      else f"{activo.version} no tiene F1 en prueba registrado: no se puede comparar")  # fmt: skip
        else:
            decision = f1_nuevo >= f1_activo
            motivo = (f"F1 en prueba {f1_nuevo:.3f} ≥ {f1_activo:.3f} del activo" if decision
                      else f"F1 en prueba {f1_nuevo:.3f} < {f1_activo:.3f} del activo: se mantiene {activo.version}")  # fmt: skip
        if decision:
            self.activar(version, ranura, usuario_id, regenerar=True)
        return {
            "version": version,
            "algoritmo": resultado["algoritmo"],
            "umbral": resultado["umbral"],
            "metricas": resultado["metricas"],
            "activo_anterior": activo.version if activo else None,
            "metricas_activo_prueba": resultado.get("metricas_activo_prueba"),
            "ranura": ranura,
            "activado": decision,
            "motivo": motivo,
            "filas": resultado.get("filas"),
            "modelo": candidata.version,
        }

    # ─────────────── Desempeño real (predicho vs. observado) ───────────────

    def desempeno(
        self, desde: Mes = INICIO_MESES_NUEVOS, hasta: Mes | None = None
    ) -> dict[str, object]:
        hasta = hasta or Mes(2200, 12)
        activo = self.modelos.asignaciones().get("estandar")
        nombres = {e.id: e.nombre for e in self.estaciones.listar_activas()}
        verificadas = [
            p for p in self.predicciones.verificadas(desde, hasta)
            if activo is None or p.modelo_version_id == activo.id
        ]  # fmt: skip
        filas = [
            {"estacion_id": p.estacion_id, "estacion": nombres.get(p.estacion_id, str(p.estacion_id)),
             "fecha_base": str(p.fecha_base), "mes": str(p.fecha_objetivo), "horizonte": p.horizonte,
             "es_escenario": p.es_escenario, "probabilidad": p.probabilidad_modelo, "umbral": p.umbral,
             "predicho": p.es_sequia, "real": p.sequia_real, "spi3_real": p.spi3_real,
             "acierto": p.acierto, "modelo_version": p.modelo_version}
            for p in verificadas
        ]  # fmt: skip
        por_horizonte = {
            str(h): evaluar([(p.probabilidad_modelo, p.umbral, bool(p.sequia_real))
                             for p in verificadas if p.horizonte == h])
            for h in (1, 2, 3)
        }  # fmt: skip
        return {
            "desde": str(desde),
            "modelo_version": activo.version if activo else None,
            "metricas": por_horizonte["1"],
            "metricas_escenarios": {"2": por_horizonte["2"], "3": por_horizonte["3"]},
            "filas": filas,
        }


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
    especificidad = div(vn, vn + fp)
    balanceada = (
        round((recall + especificidad) / 2, 4)
        if recall is not None and especificidad is not None
        else None
    )
    return {
        "n": n, "vp": vp, "fp": fp, "vn": vn, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "exactitud": div(vp + vn, n), "exactitud_balanceada": balanceada,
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
