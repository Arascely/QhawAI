"""Errores del servicio de inferencia; cada uno se traduce a problem+json con su `tipo`."""

from __future__ import annotations


class ErrorML(Exception):
    estado_http = 400
    tipo = "error"

    def __init__(self, mensaje: str, errores: list[dict] | None = None) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.errores = errores or []


class ModeloNoEncontrado(ErrorML):
    estado_http, tipo = 404, "modelo-no-encontrado"


class HashNoCoincide(ErrorML):
    estado_http, tipo = 422, "hash-no-coincide"


class MetadatosInvalidos(ErrorML):
    estado_http, tipo = 422, "metadatos-invalidos"


class SklearnIncompatible(ErrorML):
    estado_http, tipo = 422, "sklearn-incompatible"


class ArtefactoInvalido(ErrorML):
    estado_http, tipo = 422, "artefacto-invalido"


class FeaturesInvalidas(ErrorML):
    estado_http, tipo = 422, "features-invalidas"


class SinModelo(ErrorML):
    estado_http, tipo = 503, "sin-modelo"


class NoAutorizado(ErrorML):
    estado_http, tipo = 401, "no-autorizado"
