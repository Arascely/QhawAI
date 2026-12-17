"""API del ml-service (contrato: specs/openapi/ml-service.yaml)."""

from __future__ import annotations

import hmac
import logging
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from qhawai_ml.config import ConfiguracionML
from qhawai_ml.errores import ErrorML, FeaturesInvalidas, NoAutorizado, SinModelo
from qhawai_ml.servicio import ModeloCargado, ServicioModelo

log = logging.getLogger("qhawai_ml")
PATRON_MES = r"^\d{4}-(0[1-9]|1[0-2])$"
PATRON_SHA = r"^[0-9a-f]{64}$"


class Instancia(BaseModel):
    estacion_id: int = Field(ge=1)
    fecha_base: str = Field(pattern=PATRON_MES)
    features: dict[str, float]


class SolicitudPrediccion(BaseModel):
    instancias: list[Instancia] = Field(min_length=1, max_length=100)


class FilaEntrenamiento(BaseModel):
    anio: int = Field(ge=1993, le=2200)
    variables: dict[str, float | None]
    sequia_t1: int = Field(ge=0, le=1)


class SolicitudEntrenamiento(BaseModel):
    version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")
    variables: list[str] = Field(min_length=1, max_length=50)
    filas: list[FilaEntrenamiento] = Field(min_length=10, max_length=50_000)
    # None = se elige la familia con mejor F1 en validación (procedimiento del notebook).
    familia: Literal["logistica", "arbol", "random_forest"] | None = None


class SolicitudRecarga(BaseModel):
    version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")
    sha256_artefacto: str = Field(pattern=PATRON_SHA)
    sha256_metadatos: str = Field(pattern=PATRON_SHA)


def _mes_siguiente(texto: str) -> str:
    anio, mes = int(texto[:4]), int(texto[5:7])
    return f"{anio + mes // 12:04d}-{mes % 12 + 1:02d}"


def _info(m: ModeloCargado) -> dict:
    md = m.metadatos
    return {
        "version": md.version,
        "algoritmo": md.algoritmo,
        "sklearn_version": md.sklearn_version,
        "features": [{"columna": f.columna, "canonico": f.canonico} for f in md.features],
        "umbral": md.umbral,
        "mes_ciclico": md.mes_ciclico,
        "metricas": md.metricas,
        "sha256_artefacto": m.sha256_artefacto,
        "sha256_metadatos": m.sha256_metadatos,
        "entrenado_en": md.entrenado_en,
        "cargado_en": m.cargado_en,
    }


def _problema(estado: int, tipo: str, titulo: str, errores: list | None = None) -> JSONResponse:
    cuerpo = {"type": f"/errores/{tipo}", "title": titulo, "status": estado, "detail": titulo}
    if errores:
        cuerpo["errores"] = errores
    return JSONResponse(cuerpo, status_code=estado, media_type="application/problem+json")


def crear_app(
    servicio: ServicioModelo | None = None, config: ConfiguracionML | None = None
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config = config or ConfiguracionML()
    servicio = servicio or ServicioModelo(config.modelos_dir, config.sklearn_version)
    app = FastAPI(title="QhawAI ML Service", version="0.2.0")
    app.state.servicio = servicio

    if servicio.actual is None and config.modelo_version:
        try:
            servicio.cargar(
                config.modelo_version,
                config.modelo_sha256 or "",
                config.modelo_metadatos_sha256 or "",
            )
        except ErrorML as error:
            # Arranca igual, en estado "sin_modelo": nunca carga un artefacto no verificado.
            log.error("no se cargó el modelo inicial %s: %s", config.modelo_version, error.mensaje)

    @app.exception_handler(ErrorML)
    async def _error_ml(_: Request, error: ErrorML) -> JSONResponse:
        return _problema(error.estado_http, error.tipo, error.mensaje, error.errores)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        errores = [
            {"campo": ".".join(str(p) for p in e["loc"][1:]), "mensaje": e["msg"]}
            for e in error.errors()
        ]
        return _problema(422, "validacion", "solicitud inválida", errores)

    @app.get("/health")
    def salud() -> dict:
        actual = servicio.actual
        return {
            "estado": "ok" if actual else "sin_modelo",
            "modelo_cargado": actual.metadatos.version if actual else None,
        }

    @app.get("/model/info")
    def info() -> dict:
        if servicio.actual is None:
            raise SinModelo("no hay modelo cargado")
        return _info(servicio.actual)

    @app.post("/predict")
    def predecir(solicitud: SolicitudPrediccion) -> dict:
        instancias = [i.model_dump() for i in solicitud.instancias]
        modelo, probabilidades = servicio.predecir(instancias)
        umbral = modelo.metadatos.umbral
        return {
            "modelo_version": modelo.metadatos.version,
            "sha256_artefacto": modelo.sha256_artefacto,
            "umbral": umbral,
            "predicciones": [
                {
                    "estacion_id": i["estacion_id"],
                    "fecha_base": i["fecha_base"],
                    "fecha_objetivo": _mes_siguiente(i["fecha_base"]),
                    "probabilidad": p,
                    "es_sequia": p >= umbral,
                }
                for i, p in zip(instancias, probabilidades, strict=True)
            ],
        }

    def verificar_token(x_token_interno: Annotated[str | None, Header()] = None) -> None:
        # Dependencia: se evalúa antes de validar el cuerpo (el token es lo primero, SEG-10).
        if not x_token_interno or not hmac.compare_digest(x_token_interno, config.ml_token_interno):
            raise NoAutorizado("falta o es incorrecto X-Token-Interno")

    @app.post("/model/reload", dependencies=[Depends(verificar_token)])
    def recargar(solicitud: SolicitudRecarga) -> dict:
        modelo = servicio.cargar(
            solicitud.version, solicitud.sha256_artefacto, solicitud.sha256_metadatos
        )
        return _info(modelo)

    @app.post("/model/train", dependencies=[Depends(verificar_token)])
    def entrenar_modelo(solicitud: SolicitudEntrenamiento) -> dict:
        """Entrena un candidato con el procedimiento del notebook. NO lo activa: lo decide el backend."""
        from qhawai_ml.entrenamiento import Fila, entrenar

        filas = []
        for i, f in enumerate(solicitud.filas):
            faltan = [v for v in solicitud.variables if v not in f.variables]
            if faltan:
                raise FeaturesInvalidas(f"a la fila {i} le faltan variables", [
                    {"campo": f"filas.{i}.variables.{v}", "mensaje": "falta"} for v in faltan])  # fmt: skip
            filas.append(Fila(f.anio, f.variables, f.sequia_t1))  # type: ignore[arg-type]
        actual = servicio.actual
        mismo = actual is not None and list(actual.metadatos.canonicas) == solicitud.variables
        try:
            return entrenar(
                filas, solicitud.variables, solicitud.version, servicio.modelos_dir,
                actual.estimador if mismo else None,  # type: ignore[union-attr]
                actual.metadatos.umbral if mismo else None,  # type: ignore[union-attr]
                familia=solicitud.familia,
            )  # fmt: skip
        except ValueError as error:
            raise FeaturesInvalidas(str(error)) from error

    return app
