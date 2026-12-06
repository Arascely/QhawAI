"""Suscripciones, pagos, alertas a agricultores y métricas de negocio (M2, M3)."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from qhawai_features.mes import Mes

from qhawai.aplicacion.puertos import Mensaje, NotificacionPort, RelojPort, UsuarioRepository
from qhawai.aplicacion.puertos_datos import GeografiaRepository, MapaRepository, ModeloRepository
from qhawai.aplicacion.puertos_negocio import (
    BloqueoPort,
    EventoWebhook,
    NotificacionRepository,
    PagoPort,
    PagoRepository,
    PlanRepository,
    SuscripcionRepository,
)
from qhawai.dominio.entidades import PlanActivo
from qhawai.dominio.errores import (
    Conflicto,
    ErrorValidacion,
    NoAutenticado,
    NoEncontrado,
    Prohibido,
    ServicioNoDisponible,
)
from qhawai.dominio.suscripcion import (
    ESTADO_PROVEEDOR,
    EstadoPago,
    EstadoSuscripcion,
    Pago,
    Plan,
    Suscripcion,
)

log = logging.getLogger("qhawai.suscripciones")

HORAS_PENDIENTE = 48
DIAS_AVISO = 3


@dataclass(frozen=True, slots=True)
class Checkout:
    suscripcion: Suscripcion
    pago: Pago
    checkout_url: str


# ══════════════════════════════ Pagos (M3) ══════════════════════════════


@dataclass
class ServicioPagos:
    pagos: PagoRepository
    planes: PlanRepository
    proveedores: Mapping[str, PagoPort]
    proveedor_activo: str
    reloj: RelojPort
    al_cambiar_permisos: Callable[[uuid.UUID], None] = lambda _: None

    def iniciar(self, suscripcion: Suscripcion, plan: Plan) -> tuple[Pago, str]:
        pago = Pago(
            id=uuid.uuid4(),
            suscripcion_id=suscripcion.id,
            usuario_id=suscripcion.usuario_id,
            proveedor=self.proveedor_activo,
            referencia_externa=uuid.uuid4(),
            monto_centimos=plan.precio_centimos,  # el monto lo fija el servidor (SEG-32)
            creado_en=self.reloj.ahora(),
            moneda=plan.moneda,
        )
        preferencia = self.proveedores[self.proveedor_activo].crear_preferencia(pago, plan)
        pago.id_preferencia = preferencia.id
        self.pagos.crear(pago)
        return pago, preferencia.checkout_url

    def procesar_webhook(
        self,
        proveedor: str,
        cabeceras: Mapping[str, str],
        data_id: str,
        tipo: str | None,
        cuerpo: bytes,
    ) -> str:
        puerto = self.proveedores.get(proveedor)
        if puerto is None:
            raise NoEncontrado("proveedor de pagos no habilitado")
        id_solicitud = cabeceras.get("x-request-id", "")[:80]
        sha_cuerpo = hashlib.sha256(cuerpo).hexdigest()
        if not id_solicitud or not puerto.verificar_firma(cabeceras, data_id, self.reloj.ahora()):
            # No se guarda contenido no autenticado; solo su hash (M3 §7).
            log.warning("webhook %s con firma inválida (sha256 %s)", proveedor, sha_cuerpo)
            raise NoAutenticado("firma de webhook inválida", tipo="firma-invalida")
        try:
            contenido = json.loads(cuerpo or b"{}")
        except ValueError:
            contenido = None
        evento = EventoWebhook(proveedor, id_solicitud, tipo, data_id, True, sha_cuerpo, contenido)
        if not self.pagos.registrar_evento(evento):
            return "duplicado"
        try:
            resultado = self._aplicar(puerto, data_id) if tipo in (None, "payment") else "ignorado"
        except ServicioNoDisponible as error:
            self.pagos.cerrar_evento(proveedor, id_solicitud, "error", str(error))
            raise
        self.pagos.cerrar_evento(proveedor, id_solicitud, resultado)
        return resultado

    def _aplicar(self, puerto: PagoPort, data_id: str) -> str:
        estado = puerto.consultar_pago(data_id)  # nunca se confía en el cuerpo del webhook (SEG-31)
        pago = self.pagos.por_referencia(estado.referencia_externa)
        if pago is None:
            return "ignorado"
        nuevo = ESTADO_PROVEEDOR.get(estado.estado)
        if nuevo is None:
            return "procesado"
        ahora = self.reloj.ahora()

        def transicion(p: Pago, s: Suscripcion, plan: Plan) -> list[Suscripcion]:
            if p.id_pago_proveedor and p.id_pago_proveedor != estado.id:
                return []  # otro pago del proveedor para la misma referencia: se ignora
            p.id_pago_proveedor = estado.id
            otras: list[Suscripcion] = []
            if nuevo is EstadoPago.APROBADO:
                if estado.monto_centimos != p.monto_centimos or estado.moneda != p.moneda:
                    p.transicionar(EstadoPago.RECHAZADO, ahora, "monto_no_coincide")
                    log.error("pago %s con monto/moneda distintos: %s", p.id, estado)
                    return []
                if (
                    p.transicionar(EstadoPago.APROBADO, ahora, estado.detalle)
                    and p.aplicado_en is None
                ):
                    s.activar_o_renovar(ahora, plan.periodo_dias)
                    p.aplicado_en = ahora
                    otras = self._cancelar_anterior(s, ahora)
            elif nuevo is EstadoPago.REEMBOLSADO:
                if p.transicionar(EstadoPago.REEMBOLSADO, ahora, estado.detalle):
                    s.cancelar("reembolso", ahora)
            else:
                p.transicionar(nuevo, ahora, estado.detalle)
            return otras

        pago = self.pagos.transicionar(pago.id, transicion)
        self.al_cambiar_permisos(pago.usuario_id)
        return "procesado"

    def _cancelar_anterior(self, nueva: Suscripcion, ahora: datetime) -> list[Suscripcion]:
        """Cambio de plan: la activa anterior pasa a cancelada sin prorrateo (M2 §2)."""
        from qhawai.dominio.suscripcion import EstadoSuscripcion

        canceladas = []
        for s in self._suscripciones_de(nueva.usuario_id):
            if s.id != nueva.id and s.estado is EstadoSuscripcion.ACTIVA:
                s.cancelar("cambio_plan", ahora)
                canceladas.append(s)
        return canceladas

    _suscripciones_de: Callable[[uuid.UUID], list[Suscripcion]] = field(default=lambda _: [])

    def conciliar(self) -> int:
        """Job: consulta al proveedor los pagos pendientes de más de 15 min (webhooks perdidos)."""
        procesados = 0
        for pago in self.pagos.pendientes_antes_de(self.reloj.ahora() - timedelta(minutes=15)):
            if pago.id_pago_proveedor:
                try:
                    self._aplicar(self.proveedores[pago.proveedor], pago.id_pago_proveedor)
                    procesados += 1
                except Exception as error:
                    log.warning("no se pudo conciliar el pago %s: %s", pago.id, error)
        return procesados


# ══════════════════════════════ Suscripciones (M2) ══════════════════════════════


@dataclass
class ServicioSuscripciones:
    planes: PlanRepository
    suscripciones: SuscripcionRepository
    usuarios: UsuarioRepository
    geografia: GeografiaRepository
    pagos: ServicioPagos
    notificaciones: NotificacionRepository
    notificador: NotificacionPort
    modelos: ModeloRepository
    mapa: MapaRepository
    bloqueo: BloqueoPort
    reloj: RelojPort
    corte_alerta: float = 0.7

    def __post_init__(self) -> None:
        self.pagos._suscripciones_de = lambda uid: [
            s for s in self.suscripciones.listar() if s.usuario_id == uid
        ]

    # ── Consultas ──
    def listar_planes(self) -> list[Plan]:
        return [p for p in self.planes.listar()]

    def actual(self, usuario_id: uuid.UUID) -> tuple[Suscripcion, Plan] | None:
        s = self.suscripciones.actual(usuario_id)
        return (s, self.planes.por_id(s.plan_id)) if s else None  # type: ignore[return-value]

    def plan_activo(self, usuario_id: uuid.UUID, ahora: datetime) -> PlanActivo | None:
        """Implementa PlanActivoRepository para la autenticación (M1)."""
        s = self.suscripciones.actual(usuario_id)
        if s is None or not s.vigente(ahora):
            return None
        plan = self.planes.por_id(s.plan_id)
        if plan is None:
            return None
        return PlanActivo(
            plan.codigo, plan.capacidades, s.zonas, plan.limite_rpm, plan.limite_diario_api
        )

    # ── Comandos ──
    def crear(self, usuario_id: uuid.UUID, codigo_plan: str, zonas: list[str]) -> Checkout:
        usuario = self.usuarios.por_id(usuario_id)
        if usuario is None:
            raise NoEncontrado("usuario inexistente")
        if not usuario.email_verificado:
            raise Prohibido("verifica tu email antes de suscribirte", tipo="email-no-verificado")
        plan = self.planes.por_codigo(codigo_plan)
        if plan is None or not plan.es_pago:
            raise ErrorValidacion("plan inexistente o gratuito")
        if usuario.rol.value not in plan.roles_permitidos:
            raise ErrorValidacion(
                f"el plan {plan.nombre} no está disponible para el rol {usuario.rol.value}"
            )
        zonas_validas = self._validar_zonas(plan, zonas)
        suscripcion = Suscripcion(
            uuid.uuid4(),
            usuario_id,
            plan.id,
            EstadoSuscripcion.PENDIENTE,
            self.reloj.ahora(),
            zonas_validas,
        )
        self.suscripciones.crear(suscripcion)
        pago, url = self.pagos.iniciar(suscripcion, plan)
        return Checkout(suscripcion, pago, url)

    def renovar(self, usuario_id: uuid.UUID, suscripcion_id: uuid.UUID) -> Checkout:
        s = self._propia(usuario_id, suscripcion_id)
        if s.estado not in (EstadoSuscripcion.ACTIVA, EstadoSuscripcion.VENCIDA):
            raise Conflicto("solo se renuevan suscripciones activas o vencidas")
        plan = self.planes.por_id(s.plan_id)
        pago, url = self.pagos.iniciar(s, plan)  # type: ignore[arg-type]
        return Checkout(s, pago, url)

    def cambiar_zonas(
        self, usuario_id: uuid.UUID, suscripcion_id: uuid.UUID, zonas: list[str]
    ) -> Suscripcion:
        s = self._propia(usuario_id, suscripcion_id)
        plan = self.planes.por_id(s.plan_id)
        if s.estado is not EstadoSuscripcion.ACTIVA:
            raise Conflicto("solo se cambian zonas de una suscripción activa")
        if not s.puede_cambiar_zonas(plan.periodo_dias):  # type: ignore[union-attr]
            raise Conflicto("ya cambiaste tus zonas en este periodo", tipo="cambio-zonas-agotado")
        s.zonas = self._validar_zonas(plan, zonas)  # type: ignore[arg-type]
        s.zonas_cambiadas_en = self.reloj.ahora()
        self.suscripciones.guardar(s)
        return s

    def cancelar(self, usuario_id: uuid.UUID, suscripcion_id: uuid.UUID) -> Suscripcion:
        s = self._propia(usuario_id, suscripcion_id)
        if s.estado is not EstadoSuscripcion.PENDIENTE:
            raise Conflicto("solo se cancelan suscripciones pendientes")
        s.cancelar("usuario", self.reloj.ahora())
        self.suscripciones.guardar(s)
        return s

    # ── Jobs (M2 §3) ──
    def revisar_vencimientos(self) -> dict[str, int]:
        with self.bloqueo.intentar("revisar_vencimientos") as obtenido:
            if not obtenido:
                return {"omitido": 1}
            ahora = self.reloj.ahora()
            vencidas = canceladas = avisos = 0
            for s in self.suscripciones.listar():
                if s.vencer(ahora):
                    vencidas += 1
                    self.suscripciones.guardar(s)
                elif s.estado is EstadoSuscripcion.PENDIENTE and s.creada_en <= ahora - timedelta(
                    hours=HORAS_PENDIENTE
                ):
                    s.cancelar("pago_no_recibido", ahora)
                    canceladas += 1
                    self.suscripciones.guardar(s)
                elif (
                    s.vigente(ahora) and s.aviso_vencimiento_en is None
                    and s.fin_en and s.fin_en - ahora <= timedelta(days=DIAS_AVISO)
                ):  # fmt: skip
                    usuario = self.usuarios.por_id(s.usuario_id)
                    if usuario:
                        self.notificador.enviar(
                            Mensaje("email", usuario.email, "vence_pronto", {"fin_en": s.fin_en})
                        )
                    s.aviso_vencimiento_en = ahora
                    avisos += 1
                    self.suscripciones.guardar(s)
            return {"vencidas": vencidas, "canceladas": canceladas, "avisos": avisos}

    def notificar_alertas(self, fecha_objetivo: Mes) -> int:
        """Tras cada precálculo del mapa: alerta a agricultores con zonas en vigilancia/alerta."""
        asignaciones = self.modelos.asignaciones()
        enviadas = 0
        for s in self.suscripciones.listar(EstadoSuscripcion.ACTIVA.value):
            plan = self.planes.por_id(s.plan_id)
            if plan is None or not plan.tiene_alertas or not s.vigente(self.reloj.ahora()):
                continue
            modelo = asignaciones.get(
                "mejor" if "modelo_mejor" in plan.capacidades else "estandar"
            ) or asignaciones.get("estandar")
            usuario = self.usuarios.por_id(s.usuario_id)
            if modelo is None or usuario is None:
                continue
            for ubigeo in sorted(s.zonas):
                zona = self.mapa.riesgo_zona(ubigeo, fecha_objetivo, modelo.id)
                if zona is None or zona.nivel_riesgo == "bajo":
                    continue
                clave = hashlib.sha256(
                    f"{s.id}|{ubigeo}|{fecha_objetivo}|{zona.nivel_riesgo}".encode()
                ).hexdigest()
                if self.notificaciones.existe(clave):
                    continue
                referencia = {
                    "ubigeo": ubigeo,
                    "fecha_objetivo": str(fecha_objetivo),
                    "nivel": zona.nivel_riesgo,
                }
                if not usuario.telefono_e164:
                    self.notificaciones.registrar(
                        usuario.id,
                        usuario.canal_alertas,
                        "alerta_zona",
                        clave,
                        referencia,
                        "fallida",
                        "sin_telefono",
                    )
                    continue
                ok = self.notificador.enviar(
                    Mensaje(usuario.canal_alertas, usuario.telefono_e164, "alerta_zona", {
                        "zona": zona.nombre or ubigeo, "nivel": zona.nivel_riesgo,
                        "riesgo": round(zona.riesgo_ajustado * 100), "mes": str(fecha_objetivo),
                        "enso": zona.ajuste_enso_aplicado,
                    })
                )  # fmt: skip
                self.notificaciones.registrar(usuario.id, usuario.canal_alertas, "alerta_zona", clave, referencia,
                                              "enviada" if ok else "fallida", None if ok else "envio")  # fmt: skip
                enviadas += ok
        return enviadas

    def metricas_negocio(self, desde: Mes, hasta: Mes, pagos: list[Pago]) -> dict[str, object]:
        ahora = self.reloj.ahora()
        planes = {p.id: p for p in self.planes.listar()}
        todas = self.suscripciones.listar()
        activas = [s for s in todas if s.vigente(ahora)]
        meses = []
        mes = desde
        while mes <= hasta:
            en_mes = lambda f, m=mes: f is not None and Mes.de_fecha(f) == m  # noqa: E731
            aprobados = [
                p for p in pagos if p.estado is EstadoPago.APROBADO and en_mes(p.aplicado_en)
            ]
            reembolsados = [
                p for p in pagos if p.estado is EstadoPago.REEMBOLSADO and en_mes(p.actualizado_en)
            ]
            creados = [p for p in pagos if en_mes(p.creado_en)]
            altas = sum(1 for s in todas if en_mes(s.inicio_en))
            vencidas = sum(
                1 for s in todas if s.estado is EstadoSuscripcion.VENCIDA and en_mes(s.fin_en)
            )
            cancelaciones = sum(
                1
                for s in todas
                if en_mes(s.cancelada_en) and s.motivo_cancelacion != "pago_no_recibido"
            )
            inicio_mes = datetime(mes.anio, mes.mes, 1, tzinfo=ahora.tzinfo)
            activas_inicio = sum(
                1
                for s in todas
                if s.inicio_en and s.inicio_en < inicio_mes and (s.fin_en or ahora) >= inicio_mes
            )
            meses.append({
                "mes": str(mes),
                "ingresos_centimos": sum(p.monto_centimos for p in aprobados) - sum(p.monto_centimos for p in reembolsados),
                "altas": altas,
                "renovaciones": max(0, len(aprobados) - altas),
                "vencidas": vencidas,
                "cancelaciones": cancelaciones,
                "churn": round((vencidas + cancelaciones) / activas_inicio, 4) if activas_inicio else None,
                "conversion_pago": round(len([p for p in creados if p.estado is not EstadoPago.PENDIENTE and p.aplicado_en]) / len(creados), 4) if creados else None,
            })  # fmt: skip
            mes = mes.siguiente()
        return {
            "suscriptores_activos": dict(Counter(planes[s.plan_id].codigo for s in activas)),
            "mrr_centimos": sum(planes[s.plan_id].precio_centimos for s in activas),
            "meses": meses,
        }

    # ── Auxiliares ──
    def _propia(self, usuario_id: uuid.UUID, suscripcion_id: uuid.UUID) -> Suscripcion:
        s = self.suscripciones.por_id(suscripcion_id)
        if s is None or s.usuario_id != usuario_id:
            raise NoEncontrado("suscripción inexistente")
        return s

    def _validar_zonas(self, plan: Plan, zonas: list[str]) -> frozenset[str]:
        if plan.todas_las_zonas:
            return frozenset()
        validas = {d.ubigeo for d in self.geografia.distritos()}
        pedidas = frozenset(zonas)
        if not pedidas or len(pedidas) > (plan.max_zonas or 0):
            raise ErrorValidacion(f"el plan {plan.nombre} permite {plan.max_zonas} zona(s)")
        desconocidas = pedidas - validas
        if desconocidas:
            raise ErrorValidacion(f"distritos inexistentes: {', '.join(sorted(desconocidas))}")
        return pedidas
