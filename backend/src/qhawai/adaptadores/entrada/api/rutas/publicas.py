"""Rutas de consulta: estaciones, SPI, predicciones, mapa, zonas y ENSO (núcleo, M4, M5)."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import Response
from qhawai_features.mes import Mes

from qhawai.adaptadores.entrada.api.cache_http import (
    PRIVADO,
    PUBLICO_CATALOGO,
    PUBLICO_DATOS,
    PUBLICO_MAPA,
    respuesta_json,
)
from qhawai.adaptadores.entrada.api.dependencias import contenedor, publica, requiere
from qhawai.contenedor import Contenedor
from qhawai.dominio.errores import ErrorValidacion, NoEncontrado, Prohibido
from qhawai.dominio.permisos import Principal, Scope

router = APIRouter()
GEOJSON = "application/geo+json"
PATRON_MES = r"^\d{4}-(0[1-9]|1[0-2])$"
UBIGEO = Annotated[str, Path(pattern=r"^05[0-9]{4}$")]
MesQuery = Annotated[str | None, Query(pattern=PATRON_MES)]


def _mes(texto: str | None) -> Mes | None:
    if texto is None:
        return None
    try:
        return Mes.parse(texto)
    except ValueError as error:
        raise ErrorValidacion(str(error)) from error


def _ranura(principal: Principal) -> str:
    return "mejor" if principal.ve_modelo_mejor else "estandar"


def _zona_permitida(principal: Principal, ubigeo: str | None) -> None:
    if ubigeo is None or not principal.puede_ver_zona(ubigeo):
        raise Prohibido("la zona no pertenece a tu suscripción", tipo="zona-no-permitida")


# ── Estaciones y SPI ──
@router.get("/estaciones", tags=["estaciones"], dependencies=[Depends(publica)])
def listar_estaciones(request: Request, c: Contenedor = Depends(contenedor)) -> Response:
    return respuesta_json(request, c.consultas.estaciones_geojson(), PUBLICO_DATOS, GEOJSON)


@router.get("/estaciones/{estacion_id}/spi", tags=["estaciones"], dependencies=[Depends(publica)])
def serie_spi_publica(
    request: Request,
    estacion_id: int,
    escala: Annotated[Literal[3, 6], Query()] = 3,
    c: Contenedor = Depends(contenedor),
) -> Response:
    texto = c.consultas.serie_spi(estacion_id, escala, None, None, publica=True)
    return respuesta_json(request, texto, PUBLICO_DATOS)


@router.get("/estaciones/{estacion_id}/spi/historico", tags=["estaciones"])
def serie_spi_completa(
    request: Request,
    estacion_id: int,
    escala: Annotated[Literal[3, 6], Query()] = 3,
    desde: MesQuery = None,
    hasta: MesQuery = None,
    principal: Principal = Depends(requiere(Scope.HISTORICO)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    estacion = c.repos.estaciones.por_id(estacion_id)
    if estacion is None:
        raise NoEncontrado("estación inexistente")
    _zona_permitida(principal, estacion.distrito_ubigeo)
    texto = c.consultas.serie_spi(estacion_id, escala, _mes(desde), _mes(hasta), publica=False)
    return respuesta_json(request, texto, PRIVADO)


# ── Predicciones ──
@router.get("/predicciones", tags=["predicciones"], dependencies=[Depends(publica)])
def predicciones_mes(
    request: Request,
    fecha: MesQuery = None,
    ranura: Annotated[Literal["estandar", "mejor"], Query()] = "estandar",
    principal: Principal | None = Depends(publica),
    c: Contenedor = Depends(contenedor),
) -> Response:
    """Pronóstico del mes. `estandar` es público (cacheable en el CDN); `mejor` (Random Forest)
    exige un plan con la capacidad modelo_mejor y la respuesta es privada."""
    if ranura == "mejor":
        if principal is None or not principal.ve_modelo_mejor:
            raise Prohibido(
                "el modelo Random Forest requiere el plan Agricultor Pro o Empresa",
                tipo="plan-insuficiente",
            )
        return respuesta_json(request, c.consultas.predicciones_mes(_mes(fecha), "mejor"), PRIVADO)
    return respuesta_json(
        request, c.consultas.predicciones_mes(_mes(fecha), "estandar"), PUBLICO_DATOS
    )


@router.get("/predicciones/{estacion_id}", tags=["predicciones"])
def historial_predicciones(
    request: Request,
    estacion_id: int,
    limite: Annotated[int, Query(ge=1, le=240)] = 24,
    principal: Principal = Depends(requiere(Scope.HISTORICO)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    estacion = c.repos.estaciones.por_id(estacion_id)
    if estacion is None:
        raise NoEncontrado("estación inexistente")
    _zona_permitida(principal, estacion.distrito_ubigeo)
    return respuesta_json(
        request, c.consultas.historial_estacion(estacion_id, _ranura(principal), limite), PRIVADO
    )


@router.get("/desempeno", tags=["predicciones"], dependencies=[Depends(publica)])
def desempeno_real(
    request: Request, desde: MesQuery = None, c: Contenedor = Depends(contenedor)
) -> Response:
    """Predicho vs. real en los meses nuevos (desde 2026-01) con F1, recall y exactitud balanceada."""
    datos = c.modelos_servicio.desempeno(_mes(desde)) if desde else c.modelos_servicio.desempeno()
    return respuesta_json(
        request, json.dumps(datos, ensure_ascii=False, default=str), PUBLICO_DATOS
    )


# ── Mapa ──
@router.get("/mapa/provincias", tags=["mapa"], dependencies=[Depends(publica)])
def mapa_provincias(
    request: Request, fecha: MesQuery = None, c: Contenedor = Depends(contenedor)
) -> Response:
    return respuesta_json(
        request, c.consultas.capa("provincias", _mes(fecha)), PUBLICO_MAPA, GEOJSON
    )


@router.get("/mapa/grilla", tags=["mapa"], dependencies=[Depends(publica)])
def mapa_grilla(
    request: Request,
    fecha: MesQuery = None,
    formato: Literal["geojson", "matriz"] = "geojson",
    c: Contenedor = Depends(contenedor),
) -> Response:
    tipo = "grilla_geojson" if formato == "geojson" else "grilla_matriz"
    media = GEOJSON if formato == "geojson" else "application/json"
    return respuesta_json(request, c.consultas.capa(tipo, _mes(fecha)), PUBLICO_MAPA, media)


@router.get("/mapa/distritos", tags=["mapa"])
def mapa_distritos(
    request: Request,
    fecha: MesQuery = None,
    principal: Principal = Depends(requiere(Scope.ZONAS_PROPIAS, Scope.ZONAS_TODAS, alguno=True)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    capa = c.consultas.distritos_permitidos(_mes(fecha), _ranura(principal), principal.zonas)
    return respuesta_json(request, capa, PRIVADO, GEOJSON)


# ── Zonas ──
@router.get("/zonas", tags=["zonas"], dependencies=[Depends(publica)])
def catalogo_zonas(request: Request, c: Contenedor = Depends(contenedor)) -> Response:
    return respuesta_json(request, c.consultas.catalogo_zonas(), PUBLICO_CATALOGO)


@router.get("/zonas/{ubigeo}", tags=["zonas"])
def detalle_zona(
    request: Request,
    ubigeo: UBIGEO,
    fecha: MesQuery = None,
    principal: Principal = Depends(requiere(Scope.ZONAS_PROPIAS, Scope.ZONAS_TODAS, alguno=True)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    _zona_permitida(principal, ubigeo)
    return respuesta_json(
        request, c.consultas.detalle_zona(ubigeo, _mes(fecha), _ranura(principal)), PRIVADO
    )


@router.get("/zonas/{ubigeo}/historial", tags=["zonas"])
def historial_zona(
    request: Request,
    ubigeo: UBIGEO,
    desde: MesQuery = None,
    hasta: MesQuery = None,
    principal: Principal = Depends(requiere(Scope.HISTORICO)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    _zona_permitida(principal, ubigeo)
    datos = c.consultas.historial_zona(ubigeo, _ranura(principal), _mes(desde), _mes(hasta))
    return respuesta_json(request, datos, PRIVADO)


# ── ENSO ──
@router.get("/enso", tags=["enso"], dependencies=[Depends(publica)])
def estados_enso(
    request: Request,
    desde: MesQuery = None,
    hasta: MesQuery = None,
    c: Contenedor = Depends(contenedor),
) -> Response:
    return respuesta_json(
        request, c.consultas.estados_enso(_mes(desde), _mes(hasta)), PUBLICO_DATOS
    )


__all__ = ["json", "router"]
