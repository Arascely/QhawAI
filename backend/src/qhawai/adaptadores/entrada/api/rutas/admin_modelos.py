"""Rutas de gestión de modelos del owner (M7)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from qhawai_features.mes import Mes

from qhawai.adaptadores.entrada.api.dependencias import contenedor, requiere
from qhawai.contenedor import Contenedor
from qhawai.dominio.permisos import Principal, Scope

router = APIRouter(prefix="/admin", tags=["admin"])
PATRON_SHA = r"^[0-9a-f]{64}$"


class RegistroModelo(BaseModel):
    version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")
    sha256_artefacto: str = Field(pattern=PATRON_SHA)
    sha256_metadatos: str = Field(pattern=PATRON_SHA)


def _version(v) -> dict:
    return {
        "version": v.version, "sha256_artefacto": v.sha256_artefacto, "sha256_metadatos": v.sha256_metadatos,
        "estado": v.estado, "ranuras": list(v.ranuras), "algoritmo": v.algoritmo,
        "features": [{"columna": f.columna, "canonico": f.canonico} for f in v.features] or None,
        "umbral": v.umbral, "metricas": v.metricas, "registrado_en": v.registrado_en,
    }  # fmt: skip


@router.get("/modelos")
def listar_modelos(
    _: Principal = Depends(requiere(Scope.MODELOS_GESTIONAR)), c: Contenedor = Depends(contenedor)
) -> list[dict]:
    return [_version(v) for v in c.modelos_servicio.listar()]


@router.post("/modelos", status_code=201)
def registrar_modelo(
    datos: RegistroModelo,
    principal: Principal = Depends(requiere(Scope.MODELOS_GESTIONAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    v = c.modelos_servicio.registrar(
        datos.version, datos.sha256_artefacto, datos.sha256_metadatos, principal.usuario_id
    )
    return _version(v)


@router.post("/modelos/{version}/activar")
def activar_modelo(
    version: Annotated[str, Path(pattern=r"^[A-Za-z0-9._-]{1,40}$")],
    ranura: Annotated[Literal["estandar", "mejor"], Query()],
    regenerar: bool = True,
    principal: Principal = Depends(requiere(Scope.MODELOS_GESTIONAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    v, generacion = c.modelos_servicio.activar(version, ranura, principal.usuario_id, regenerar)
    return {
        "modelo": _version(v),
        "ranura": ranura,
        "generacion": None if generacion is None else [
            {"ranura": r.ranura, "modelo_version": r.modelo_version, "generadas": r.generadas, "omitidas": r.omitidas}
            for r in generacion
        ],
    }  # fmt: skip


@router.post("/modelos/reentrenar")
def reentrenar_modelo(
    ranura: Annotated[Literal["estandar", "mejor"], Query()] = "estandar",
    principal: Principal = Depends(requiere(Scope.MODELOS_GESTIONAR)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    """Botón del admin (nunca automático): entrena un candidato para la ranura (estandar: el
    mejor en validación; mejor: Random Forest) y lo activa solo si su F1 en prueba 2020-2025 no
    es menor que el del modelo activo de esa ranura."""
    return c.modelos_servicio.reentrenar(principal.usuario_id, ranura)


@router.get("/modelo")
def estado_ranuras(
    _: Principal = Depends(requiere(Scope.MODELOS_GESTIONAR)), c: Contenedor = Depends(contenedor)
) -> list[dict]:
    return c.modelos_servicio.estado_ranuras()


@router.get("/modelos/metricas")
def metricas_modelos(
    desde: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
    hasta: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
    _: Principal = Depends(requiere(Scope.MODELOS_METRICAS)),
    c: Contenedor = Depends(contenedor),
) -> dict:
    fin = Mes.parse(hasta) if hasta else Mes.de_fecha(date.today())
    inicio = Mes.parse(desde) if desde else fin.anterior(119)
    return c.modelos_servicio.metricas(inicio, fin)
