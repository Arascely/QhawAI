"""Errores de dominio. Los adaptadores de entrada los traducen a HTTP (problem+json)."""

from __future__ import annotations


class ErrorDominio(Exception):
    codigo = "error-dominio"
    estado_http = 400

    def __init__(self, mensaje: str = "", **extra: object) -> None:
        super().__init__(mensaje or self.__class__.__doc__ or self.codigo)
        self.mensaje = mensaje or (self.__class__.__doc__ or self.codigo).strip()
        self.extra = extra


class ErrorValidacion(ErrorDominio):
    """Datos inválidos."""

    codigo = "validacion"
    estado_http = 422


class NoEncontrado(ErrorDominio):
    """Recurso inexistente."""

    codigo = "no-encontrado"
    estado_http = 404


class Conflicto(ErrorDominio):
    """Conflicto con el estado actual."""

    codigo = "conflicto"
    estado_http = 409


class NoAutenticado(ErrorDominio):
    """Credenciales inválidas o ausentes."""

    codigo = "no-autenticado"
    estado_http = 401


class Prohibido(ErrorDominio):
    """No tiene permiso para esta operación."""

    codigo = "prohibido"
    estado_http = 403


class DemasiadasSolicitudes(ErrorDominio):
    """Límite de solicitudes superado."""

    codigo = "demasiadas-solicitudes"
    estado_http = 429

    def __init__(self, mensaje: str = "", reintentar_en: int = 60) -> None:
        super().__init__(mensaje, reintentar_en=reintentar_en)
        self.reintentar_en = reintentar_en


class ServicioNoDisponible(ErrorDominio):
    """Un servicio externo no responde."""

    codigo = "servicio-no-disponible"
    estado_http = 503


class ErrorServicioExterno(ErrorDominio):
    """Un servicio externo rechazó la solicitud."""

    codigo = "error-servicio-externo"
    estado_http = 502


class DemasiadoGrande(ErrorDominio):
    """El contenido supera el tamaño permitido."""

    codigo = "demasiado-grande"
    estado_http = 413
