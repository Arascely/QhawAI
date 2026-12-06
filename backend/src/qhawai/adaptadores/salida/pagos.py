"""Adaptadores de PagoPort: FakePago (por defecto) y MercadoPagoSandbox (M3).

Ambos usan el MISMO esquema de firma de webhooks de Mercado Pago (HMAC-SHA256 sobre el
manifiesto `id:{data.id};request-id:{x-request-id};ts:{ts};`), así las pruebas recorren el
mismo código de verificación que producción.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from collections.abc import Mapping
from datetime import datetime

import httpx

from qhawai.aplicacion.puertos_negocio import EstadoPagoProveedor, Preferencia
from qhawai.dominio.errores import ErrorServicioExterno, ServicioNoDisponible
from qhawai.dominio.suscripcion import Pago, Plan

VENTANA_S = 300


def _manifiesto(data_id: str, request_id: str, ts: str) -> str:
    data_id = data_id.lower() if data_id.isalnum() else data_id
    return f"id:{data_id};request-id:{request_id};ts:{ts};"


def firmar(secreto: str, data_id: str, request_id: str, ts: str) -> str:
    return hmac.new(
        secreto.encode(), _manifiesto(data_id, request_id, ts).encode(), hashlib.sha256
    ).hexdigest()


def verificar_firma_mp(
    secreto: str,
    cabeceras: Mapping[str, str],
    data_id: str,
    ahora: datetime,
    ventana_s: int = VENTANA_S,
) -> bool:
    if not secreto:
        return False
    firma = cabeceras.get("x-signature", "")
    request_id = cabeceras.get("x-request-id", "")
    partes = dict(p.strip().split("=", 1) for p in firma.split(",") if "=" in p)
    ts, v1 = partes.get("ts", ""), partes.get("v1", "")
    if not (ts.isdigit() and v1 and request_id and data_id):
        return False
    segundos = int(ts) / 1000 if int(ts) > 10**11 else int(ts)  # MP puede enviar ms
    if abs(ahora.timestamp() - segundos) > ventana_s:
        return False  # protección contra reenvíos
    return hmac.compare_digest(firmar(secreto, data_id, request_id, ts), v1)


class FakePago:
    """Proveedor simulado en memoria (solo ENTORNO dev/test). Un proceso = un estado."""

    nombre = "fake"

    def __init__(self, secreto: str, url_publica_api: str) -> None:
        self.secreto = secreto
        self.url_publica_api = url_publica_api.rstrip("/")
        self.pagos: dict[str, EstadoPagoProveedor] = {}

    def crear_preferencia(self, pago: Pago, plan: Plan) -> Preferencia:
        return Preferencia(
            f"fakepref_{uuid.uuid4().hex[:12]}", f"{self.url_publica_api}/dev/pagos/{pago.id}"
        )

    def verificar_firma(self, cabeceras: Mapping[str, str], data_id: str, ahora: datetime) -> bool:
        return verificar_firma_mp(self.secreto, cabeceras, data_id, ahora)

    def consultar_pago(self, id_pago_proveedor: str) -> EstadoPagoProveedor:
        try:
            return self.pagos[id_pago_proveedor]
        except KeyError as error:
            raise ErrorServicioExterno("pago simulado inexistente") from error

    def simular(
        self, pago: Pago, resultado: str, ahora: datetime, monto_centimos: int | None = None
    ) -> tuple[dict[str, str], str, bytes]:
        """Cambia el estado simulado y devuelve un webhook firmado (cabeceras, data.id, cuerpo)."""
        estados = {"aprobar": "approved", "rechazar": "rejected", "reembolsar": "refunded"}
        id_pago = pago.id_pago_proveedor or f"fake{uuid.uuid4().hex[:16]}"
        self.pagos[id_pago] = EstadoPagoProveedor(
            id_pago, estados[resultado], str(pago.referencia_externa),
            pago.monto_centimos if monto_centimos is None else monto_centimos, pago.moneda,
        )  # fmt: skip
        return self.webhook_firmado(id_pago, ahora)

    def webhook_firmado(self, id_pago: str, ahora: datetime) -> tuple[dict[str, str], str, bytes]:
        request_id = uuid.uuid4().hex
        ts = str(int(ahora.timestamp()))
        cabeceras = {
            "x-request-id": request_id,
            "x-signature": f"ts={ts},v1={firmar(self.secreto, id_pago, request_id, ts)}",
        }
        cuerpo = json.dumps(
            {"type": "payment", "action": "payment.updated", "data": {"id": id_pago}}
        ).encode()
        return cabeceras, id_pago, cuerpo


class MercadoPagoSandbox:
    """Checkout Pro de Mercado Pago con credenciales de PRUEBA (interfaz lista; M3)."""

    nombre = "mercadopago"
    API = "https://api.mercadopago.com"

    def __init__(
        self, access_token: str, secreto_webhook: str, url_publica_api: str, url_frontend: str,
        cliente: httpx.Client | None = None,
    ) -> None:  # fmt: skip
        self.secreto_webhook = secreto_webhook
        self.url_publica_api = url_publica_api.rstrip("/")
        self.url_frontend = url_frontend.rstrip("/")
        self._http = cliente or httpx.Client(
            base_url=self.API, timeout=5.0, headers={"Authorization": f"Bearer {access_token}"}
        )

    def _solicitar(self, metodo: str, ruta: str, **kwargs: object) -> dict:
        try:
            respuesta = self._http.request(metodo, ruta, **kwargs)  # type: ignore[arg-type]
        except httpx.TransportError as error:
            raise ServicioNoDisponible("Mercado Pago no responde") from error
        if respuesta.status_code >= 500:
            raise ServicioNoDisponible("Mercado Pago devolvió un error temporal")
        if respuesta.status_code >= 400:
            raise ErrorServicioExterno(
                f"Mercado Pago rechazó la solicitud ({respuesta.status_code})"
            )
        return respuesta.json()

    def crear_preferencia(self, pago: Pago, plan: Plan) -> Preferencia:
        # Sin `payer`: no se envían datos personales al proveedor (RNF-25).
        cuerpo = {
            "items": [{
                "id": plan.codigo, "title": f"QhawAI — {plan.nombre} (30 días)", "quantity": 1,
                "currency_id": plan.moneda, "unit_price": round(plan.precio_centimos / 100, 2),
            }],
            "external_reference": str(pago.referencia_externa),
            "notification_url": f"{self.url_publica_api}/webhooks/mercadopago",
            "back_urls": {e: f"{self.url_frontend}/pagos/{pago.id}?estado={e}" for e in ("success", "failure", "pending")},
            "auto_return": "approved",
        }  # fmt: skip
        datos = self._solicitar(
            "POST",
            "/checkout/preferences",
            json=cuerpo,
            headers={"X-Idempotency-Key": str(pago.id)},
        )
        return Preferencia(datos["id"], datos.get("sandbox_init_point") or datos["init_point"])

    def verificar_firma(self, cabeceras: Mapping[str, str], data_id: str, ahora: datetime) -> bool:
        return verificar_firma_mp(self.secreto_webhook, cabeceras, data_id, ahora)

    def consultar_pago(self, id_pago_proveedor: str) -> EstadoPagoProveedor:
        if not id_pago_proveedor.isdigit():
            raise ErrorServicioExterno("id de pago inválido")
        d = self._solicitar("GET", f"/v1/payments/{id_pago_proveedor}")
        return EstadoPagoProveedor(
            str(d["id"]), d["status"], str(d.get("external_reference") or ""),
            round(float(d["transaction_amount"]) * 100), d.get("currency_id", "PEN"), d.get("status_detail"),
        )  # fmt: skip


def ahora_ts() -> int:  # pragma: no cover - utilidad para scripts manuales
    return int(time.time())
