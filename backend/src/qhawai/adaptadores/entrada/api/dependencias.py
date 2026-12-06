"""Dependencias FastAPI: contenedor, principal (JWT o API key) y verificación de scopes."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer

from qhawai.adaptadores.entrada.api.red import ip_cliente
from qhawai.adaptadores.salida.seguridad import TokenInvalido
from qhawai.contenedor import Contenedor
from qhawai.dominio.errores import DemasiadasSolicitudes, NoAutenticado, Prohibido
from qhawai.dominio.permisos import Principal, Scope

ESQUEMA_BEARER = OAuth2PasswordBearer(
    tokenUrl="/auth/token",
    auto_error=False,
    scopes={str(s): str(s) for s in Scope},
)
ESQUEMA_API_KEY = APIKeyHeader(name="X-API-Key", auto_error=False)


def contenedor(request: Request) -> Contenedor:
    return request.app.state.contenedor


def ip(request: Request, c: Contenedor = Depends(contenedor)) -> str:
    return ip_cliente(request, c.config.proxies_confiables)


def principal_opcional(
    request: Request,
    token: str | None = Depends(ESQUEMA_BEARER),
    api_key: str | None = Depends(ESQUEMA_API_KEY),
    c: Contenedor = Depends(contenedor),
) -> Principal | None:
    if token:
        try:
            principal = c.tokens.validar(token)
        except TokenInvalido as error:
            raise NoAutenticado("token inválido o expirado") from error
    elif api_key:
        principal = c.auth.autenticar_api_key(api_key)
    else:
        principal = None
    request.state.principal = principal
    _aplicar_limite(request, principal, c)
    return principal


def _aplicar_limite(request: Request, principal: Principal | None, c: Contenedor) -> None:
    """Rate limiting por API key, usuario o IP según el plan (M6 §4, RNF-20)."""
    if principal is None:
        clave, limite = f"ip:{ip_cliente(request, c.config.proxies_confiables)}", 60
    else:
        plan = c.auth.plan_de(principal.usuario_id) if principal.plan != "owner" else None
        limite = 1200 if plan is None else plan.limite_rpm
        prefijo = "key" if principal.via_api_key else "usr"
        clave = f"{prefijo}:{principal.usuario_id}"
    resultado = c.limitador.consumir(clave, limite, 60)
    request.state.limite = resultado
    if not resultado.permitido:
        raise DemasiadasSolicitudes("límite de solicitudes superado", resultado.reinicio_s)


def requiere(*scopes: Scope, alguno: bool = False) -> Callable[..., Principal]:
    """Exige autenticación y los scopes indicados (todos, o `alguno` de ellos)."""

    def verificar(principal: Principal | None = Depends(principal_opcional)) -> Principal:
        if principal is None:
            raise NoAutenticado("se requiere autenticación")
        tiene = [principal.tiene(s) for s in scopes]
        if scopes and not (any(tiene) if alguno else all(tiene)):
            raise Prohibido(f"falta el permiso: {' o '.join(str(s) for s in scopes)}")
        return principal

    verificar.qhawai_scopes = tuple(str(s) for s in scopes)  # type: ignore[attr-defined]
    return verificar


def publica(principal: Principal | None = Depends(principal_opcional)) -> Principal | None:
    """Marca una ruta como pública (sin scopes). Igual aplica el rate limiting."""
    return principal


publica.qhawai_publica = True  # type: ignore[attr-defined]
