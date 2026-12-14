"""Rutas de operación del owner: carga de datos, predicciones, mapa y ENSO."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile
from pydantic import BaseModel, Field, HttpUrl
from qhawai_features.mes import Mes

from qhawai.adaptadores.entrada.api.dependencias import contenedor, requiere
from qhawai.adaptadores.entrada.lector_csv import leer_csv
from qhawai.adaptadores.entrada.lector_senamhi import leer_csv_senamhi
from qhawai.contenedor import Contenedor
from qhawai.dominio.errores import DemasiadoGrande, ErrorValidacion
from qhawai.dominio.permisos import Principal, Scope

router = APIRouter(prefix="/admin", tags=["admin"])
MesPath = Annotated[str, Path(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


class SolicitudGeneracion(BaseModel):
    fecha_base: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    estacion_ids: list[int] | None = None


class SolicitudPrecalculo(BaseModel):
    fecha_objetivo: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class EstadoENSOEntrada(BaseModel):
    condicion: Literal["neutral", "nino_debil", "nino_moderado", "nino_fuerte"]
    valor_icen: float | None = Field(default=None, ge=-5, le=5)
    fuente: str = Field(default="ICEN - ENFEN", max_length=60)
    comunicado: str | None = Field(default=None, max_length=40)
    url_fuente: HttpUrl | None = None


async def _leer_archivo(archivo: UploadFile, c: Contenedor) -> bytes:
    maximo = c.reglas.max_bytes_csv
    contenido = await archivo.read(maximo + 1)  # nunca se lee más de lo permitido
    if len(contenido) > maximo:
        raise DemasiadoGrande("el archivo supera 10 MB")
    return contenido


def _es_csv_senamhi(contenido: bytes) -> bool:
    """El CSV mensual de SENAMHI empieza con «Estación: … - Código: … - Periodo: …»."""
    primera = contenido[:300].decode("utf-8-sig", errors="ignore").lstrip().splitlines()[:1]
    return bool(primera) and primera[0].lower().startswith(("estación:", "estacion:"))


@router.post("/datos/previsualizar")
async def previsualizar_csv(
    archivo: Annotated[UploadFile, File()],
    _: Principal = Depends(requiere(Scope.DATOS_CARGAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    """Resumen del CSV mensual de SENAMHI antes de confirmar. No guarda nada."""
    contenido = await _leer_archivo(archivo, c)
    s = leer_csv_senamhi(contenido, c.config.valor_888 == "cero")
    resumen = c.cargar_datos.previsualizar(contenido, s.codigo, s.periodo, s.lectura)
    return {
        **resumen,
        "nombre_en_archivo": s.nombre,
        "valores_888": s.menos888,
        "sin_dato": s.sin_dato,
    }


@router.post("/datos")
async def cargar_datos(
    archivo: Annotated[UploadFile, File()],
    estacion_codigo: Annotated[str | None, Form(max_length=20)] = None,
    principal: Principal = Depends(requiere(Scope.DATOS_CARGAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    """Confirma la carga. CSV mensual de SENAMHI (una estación) o CSV diario genérico (varias)."""
    contenido = await _leer_archivo(archivo, c)
    nombre = archivo.filename or "datos.csv"
    if _es_csv_senamhi(contenido):
        s = leer_csv_senamhi(contenido, c.config.valor_888 == "cero")
        return c.cargar_datos(contenido, nombre, s.lectura, principal.usuario_id, periodo=s.periodo)
    lectura = leer_csv(
        contenido,
        estacion_codigo,
        c.reglas.periodo_util_inicio,
        c.reloj.ahora().date(),
        menos888_como_cero=c.config.valor_888 == "cero",
    )
    return c.cargar_datos(contenido, nombre, lectura, principal.usuario_id)


@router.post("/predicciones/generar")
def generar_predicciones(
    datos: SolicitudGeneracion | None = None,
    _: Principal = Depends(requiere(Scope.DATOS_CARGAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    datos = datos or SolicitudGeneracion()
    resultados = c.generar_predicciones(
        estacion_ids=datos.estacion_ids,
        fecha_base=Mes.parse(datos.fecha_base) if datos.fecha_base else None,
    )
    return {
        "por_ranura": [
            {
                "ranura": r.ranura,
                "modelo_version": r.modelo_version,
                "generadas": r.generadas,
                "escenarios": r.escenarios,
                "omitidas": r.omitidas,
            }
            for r in resultados
        ]
    }


@router.post("/mapa/precalcular")
def precalcular_mapa(
    datos: SolicitudPrecalculo | None = None,
    _: Principal = Depends(requiere(Scope.DATOS_CARGAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    if datos and datos.fecha_objetivo:
        fechas = [Mes.parse(datos.fecha_objetivo)]
    else:
        asignado = c.consultas.modelo_de("estandar")
        ultima = c.repos.predicciones.ultima_fecha_objetivo(asignado.id) if asignado else None
        if ultima is None:
            raise ErrorValidacion("no hay predicciones para precalcular")
        fechas = [ultima]
    capas = sum(c.precalcular_mapa(f) for f in fechas)
    c.invalidar()
    return {"fechas": [str(f) for f in fechas], "capas": capas}


@router.put("/enso/{mes}")
def registrar_enso(
    mes: MesPath,
    datos: EstadoENSOEntrada,
    principal: Principal = Depends(requiere(Scope.ENSO)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    valores = datos.model_dump()
    valores["url_fuente"] = str(datos.url_fuente) if datos.url_fuente else None
    return c.registrar_enso.guardar(Mes.parse(mes), valores, principal.usuario_id)


@router.delete("/enso/{mes}")
def eliminar_enso(
    mes: MesPath, _: Principal = Depends(requiere(Scope.ENSO)), c: Contenedor = Depends(contenedor)
) -> dict:
    return c.registrar_enso.eliminar(Mes.parse(mes))


__all__ = ["date", "router"]
