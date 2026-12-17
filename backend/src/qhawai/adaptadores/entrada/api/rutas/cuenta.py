"""Rutas /auth y /cuenta (M1)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Header, Request, Response
from pydantic import BaseModel, EmailStr, Field

from qhawai.adaptadores.entrada.api.dependencias import contenedor, ip, publica, requiere
from qhawai.aplicacion.casos_uso.auth import Sesion
from qhawai.contenedor import Contenedor
from qhawai.dominio.errores import ErrorValidacion
from qhawai.dominio.permisos import Principal, Scope

router = APIRouter()
COOKIE_REFRESH = "qhawai_refresh"


# ── Esquemas ──
class Registro(BaseModel):
    email: EmailStr = Field(max_length=160)
    password: str = Field(min_length=12, max_length=128)
    nombre: str = Field(min_length=1, max_length=120)
    rol: Literal["agricultor", "empresa"]
    turnstile_token: str | None = Field(default=None, max_length=2048)


class TokenVerificacion(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class SolicitudReenvio(BaseModel):
    email: EmailStr


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - tipo de token, no un secreto
    expires_in: int
    scope: str


class Perfil(BaseModel):
    id: uuid.UUID
    email: str
    nombre: str
    rol: str
    telefono: str | None
    canal_alertas: str
    email_verificado: bool
    plan: str
    scopes: list[str]
    zonas: list[str]


class PerfilActualizacion(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    telefono: str | None = Field(default=None, pattern=r"^\+[1-9][0-9]{7,14}$")
    canal_alertas: Literal["sms", "whatsapp"] | None = None


class NuevaApiKey(BaseModel):
    nombre: str = Field(min_length=1, max_length=60)
    expira_en: datetime | None = None


class ApiKeySalida(BaseModel):
    id: uuid.UUID
    nombre: str
    prefijo: str
    creada_en: datetime
    ultimo_uso_en: datetime | None
    expira_en: datetime | None
    revocada_en: datetime | None


class ApiKeyCreada(ApiKeySalida):
    clave: str


# ── Auxiliares ──
def _responder_sesion(sesion: Sesion, respuesta: Response, c: Contenedor) -> Token:
    respuesta.set_cookie(
        COOKIE_REFRESH,
        sesion.refresh_token,
        max_age=c.config.refresh_dias * 86400,
        httponly=True,
        secure=c.config.entorno != "test",
        samesite="strict",
        path="/auth",
    )
    respuesta.headers["Cache-Control"] = "private, no-store"
    return Token(
        access_token=sesion.access_token, expires_in=sesion.expira_en_s, scope=sesion.scope
    )


def _perfil(c: Contenedor, usuario_id: uuid.UUID) -> Perfil:
    usuario, principal = c.auth.perfil(usuario_id)
    return Perfil(
        id=usuario.id,
        email=usuario.email,
        nombre=usuario.nombre,
        rol=usuario.rol.value,
        telefono=usuario.telefono_e164,
        canal_alertas=usuario.canal_alertas,
        email_verificado=usuario.email_verificado,
        plan=principal.plan,
        scopes=sorted(principal.scopes),
        zonas=sorted(principal.zonas),
    )


# ── /auth ──
@router.post("/auth/registro", status_code=202, tags=["auth"], dependencies=[Depends(publica)])
def registrarse(
    datos: Registro, c: Contenedor = Depends(contenedor), ip_cliente: str = Depends(ip)
) -> dict:
    c.auth.registrar(
        datos.email, datos.password, datos.nombre, datos.rol, ip_cliente, datos.turnstile_token
    )
    return {"detalle": "Si el email es válido, recibirás un mensaje para verificar tu cuenta."}


@router.post(
    "/auth/verificar-email", status_code=204, tags=["auth"], dependencies=[Depends(publica)]
)
def verificar_email(datos: TokenVerificacion, c: Contenedor = Depends(contenedor)) -> Response:
    c.auth.verificar_email(datos.token)
    return Response(status_code=204)


@router.post(
    "/auth/reenviar-verificacion", status_code=202, tags=["auth"], dependencies=[Depends(publica)]
)
def reenviar_verificacion(datos: SolicitudReenvio, c: Contenedor = Depends(contenedor)) -> dict:
    c.auth.reenviar_verificacion(datos.email)
    return {"detalle": "Si corresponde, se reenvió el mensaje de verificación."}


@router.post("/auth/token", response_model=Token, tags=["auth"], dependencies=[Depends(publica)])
def iniciar_sesion(
    respuesta: Response,
    username: Annotated[str, Form(max_length=160)],
    password: Annotated[str, Form(max_length=128)],
    cf_turnstile_response: Annotated[
        str | None, Form(alias="cf-turnstile-response", max_length=2048)
    ] = None,
    c: Contenedor = Depends(contenedor),
    ip_cliente: str = Depends(ip),
) -> Token:
    sesion = c.auth.iniciar_sesion(username, password, ip_cliente, cf_turnstile_response)
    return _responder_sesion(sesion, respuesta, c)


@router.post("/auth/refresh", response_model=Token, tags=["auth"], dependencies=[Depends(publica)])
def renovar_sesion(
    request: Request,
    respuesta: Response,
    x_requested_with: Annotated[str | None, Header()] = None,
    c: Contenedor = Depends(contenedor),
) -> Token:
    if x_requested_with != "qhawai":  # protección CSRF adicional a SameSite=Strict
        raise ErrorValidacion("falta la cabecera X-Requested-With: qhawai")
    sesion = c.auth.renovar(request.cookies.get(COOKIE_REFRESH))
    return _responder_sesion(sesion, respuesta, c)


@router.post("/auth/logout", status_code=204, tags=["auth"], dependencies=[Depends(publica)])
def cerrar_sesion(request: Request, c: Contenedor = Depends(contenedor)) -> Response:
    c.auth.cerrar_sesion(request.cookies.get(COOKIE_REFRESH))
    respuesta = Response(status_code=204)
    respuesta.delete_cookie(COOKIE_REFRESH, path="/auth")
    return respuesta


# ── /cuenta ──
@router.get("/cuenta", response_model=Perfil, tags=["cuenta"])
def obtener_cuenta(
    principal: Principal = Depends(requiere(Scope.CUENTA)), c: Contenedor = Depends(contenedor)
) -> Perfil:
    return _perfil(c, principal.usuario_id)


@router.patch("/cuenta", response_model=Perfil, tags=["cuenta"])
def actualizar_cuenta(
    datos: PerfilActualizacion,
    principal: Principal = Depends(requiere(Scope.CUENTA)),
    c: Contenedor = Depends(contenedor),
) -> Perfil:
    campos = datos.model_fields_set
    c.auth.actualizar_perfil(
        principal.usuario_id,
        nombre=datos.nombre,
        telefono=datos.telefono,
        canal_alertas=datos.canal_alertas,
        borrar_telefono="telefono" in campos and datos.telefono is None,
    )
    return _perfil(c, principal.usuario_id)


@router.get("/cuenta/api-keys", response_model=list[ApiKeySalida], tags=["cuenta"])
def listar_api_keys(
    principal: Principal = Depends(requiere(Scope.API)), c: Contenedor = Depends(contenedor)
) -> list[ApiKeySalida]:
    return [ApiKeySalida(**_dict_key(k)) for k in c.auth.listar_api_keys(principal)]


@router.post("/cuenta/api-keys", response_model=ApiKeyCreada, status_code=201, tags=["cuenta"])
def crear_api_key(
    datos: NuevaApiKey,
    principal: Principal = Depends(requiere(Scope.API)),
    c: Contenedor = Depends(contenedor),
) -> ApiKeyCreada:
    registro, clave = c.auth.crear_api_key(principal, datos.nombre, datos.expira_en)
    return ApiKeyCreada(**_dict_key(registro), clave=clave)


@router.delete("/cuenta/api-keys/{clave_id}", status_code=204, tags=["cuenta"])
def revocar_api_key(
    clave_id: uuid.UUID,
    principal: Principal = Depends(requiere(Scope.API)),
    c: Contenedor = Depends(contenedor),
) -> Response:
    c.auth.revocar_api_key(principal, clave_id)
    return Response(status_code=204)


def _dict_key(k) -> dict:
    return {
        "id": k.id,
        "nombre": k.nombre,
        "prefijo": k.prefijo,
        "creada_en": k.creada_en,
        "ultimo_uso_en": k.ultimo_uso_en,
        "expira_en": k.expira_en,
        "revocada_en": k.revocada_en,
    }
