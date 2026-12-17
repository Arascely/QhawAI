"""Cliente HTTP del ml-service (implementa PredictorPort). Contrato: specs/openapi/ml-service.yaml."""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

import httpx
from qhawai_features.mes import Mes

from qhawai.aplicacion.puertos_datos import (
    FeatureModelo,
    FilaEntrenamiento,
    InfoModelo,
    Instancia,
    RespuestaInferencia,
    ResultadoInferencia,
)
from qhawai.dominio.errores import ErrorServicioExterno, ServicioNoDisponible

log = logging.getLogger("qhawai.ml")
LOTE_MAXIMO = 100
TIMEOUT_ENTRENAMIENTO_S = 600.0


class ClienteMLHttp:
    def __init__(
        self,
        url_base: str,
        token_interno: str,
        timeout_s: float = 5.0,
        reintentos: int = 2,
        cliente: httpx.Client | None = None,
    ) -> None:
        self.token_interno = token_interno
        self.reintentos = reintentos
        # `cliente` permite inyectar un httpx.Client (p. ej. el TestClient del ml-service en pruebas).
        self._http = cliente or httpx.Client(base_url=url_base, timeout=timeout_s)

    def _solicitar(self, metodo: str, ruta: str, **kwargs: object) -> httpx.Response:
        ultimo_error: Exception | None = None
        for intento in range(self.reintentos + 1):
            try:
                respuesta = self._http.request(metodo, ruta, **kwargs)  # type: ignore[arg-type]
            except httpx.TransportError as error:  # timeout, conexión rechazada…
                ultimo_error = error
            else:
                if respuesta.status_code < 500:
                    return respuesta
                ultimo_error = httpx.HTTPStatusError(
                    "5xx", request=respuesta.request, response=respuesta
                )
            if intento < self.reintentos:
                time.sleep(0.2 * 2**intento)  # backoff exponencial
        log.warning("ml-service no disponible en %s: %s", ruta, ultimo_error)
        raise ServicioNoDisponible("el ml-service no responde", tipo="ml-no-disponible")

    @staticmethod
    def _verificar(respuesta: httpx.Response) -> dict:
        if respuesta.status_code >= 400:
            try:
                detalle = respuesta.json()
            except ValueError:
                detalle = {"title": respuesta.text[:200]}
            raise ErrorServicioExterno(
                detalle.get("detail") or detalle.get("title") or "error del ml-service",
                tipo=str(detalle.get("type", "/errores/ml")).rsplit("/", 1)[-1],
                estado_ml=respuesta.status_code,
            )
        return respuesta.json()

    def predecir(self, instancias: Sequence[Instancia]) -> RespuestaInferencia:
        resultados: list[ResultadoInferencia] = []
        version, umbral, sha = "", 0.5, ""
        for i in range(0, len(instancias), LOTE_MAXIMO):
            lote = instancias[i : i + LOTE_MAXIMO]
            cuerpo = {
                "instancias": [
                    {
                        "estacion_id": x.estacion_id,
                        "fecha_base": str(x.fecha_base),
                        "features": dict(x.features),
                    }
                    for x in lote
                ]
            }
            datos = self._verificar(self._solicitar("POST", "/predict", json=cuerpo))
            version, umbral, sha = (
                datos["modelo_version"],
                datos["umbral"],
                datos.get("sha256_artefacto", ""),
            )
            resultados += [
                ResultadoInferencia(
                    p["estacion_id"], Mes.parse(p["fecha_base"]), p["probabilidad"], p["es_sequia"]
                )
                for p in datos["predicciones"]
            ]
        return RespuestaInferencia(version, umbral, resultados, sha)

    def info(self) -> InfoModelo:
        return _info(self._verificar(self._solicitar("GET", "/model/info")))

    def recargar(self, version: str, sha256_artefacto: str, sha256_metadatos: str) -> InfoModelo:
        respuesta = self._solicitar(
            "POST",
            "/model/reload",
            json={
                "version": version,
                "sha256_artefacto": sha256_artefacto,
                "sha256_metadatos": sha256_metadatos,
            },
            headers={"X-Token-Interno": self.token_interno},
        )
        return _info(self._verificar(respuesta))

    def entrenar(
        self,
        version: str,
        variables: Sequence[str],
        filas: Sequence[FilaEntrenamiento],
        familia: str | None = None,
    ) -> dict:
        """Entrenar tarda más que predecir (≈1 min con Random Forest): timeout propio, sin reintentos."""
        cuerpo = {
            "version": version,
            "variables": list(variables),
            "filas": [
                {"anio": f.anio, "variables": dict(f.variables), "sequia_t1": f.sequia_t1}
                for f in filas
            ],
            "familia": familia,
        }
        try:
            respuesta = self._http.post(
                "/model/train", json=cuerpo, headers={"X-Token-Interno": self.token_interno},
                timeout=TIMEOUT_ENTRENAMIENTO_S,
            )  # fmt: skip
        except httpx.TransportError as error:
            raise ServicioNoDisponible(
                "el ml-service no responde", tipo="ml-no-disponible"
            ) from error
        return self._verificar(respuesta)


def _info(d: dict) -> InfoModelo:
    return InfoModelo(
        version=d["version"],
        algoritmo=d["algoritmo"],
        features=tuple(FeatureModelo(f["columna"], f["canonico"]) for f in d["features"]),
        umbral=d["umbral"],
        sha256_artefacto=d["sha256_artefacto"],
        sha256_metadatos=d["sha256_metadatos"],
        sklearn_version=d.get("sklearn_version", ""),
        mes_ciclico=d.get("mes_ciclico", "t"),
        metricas=d.get("metricas") or {},
        cargado_en=d.get("cargado_en", ""),
    )
