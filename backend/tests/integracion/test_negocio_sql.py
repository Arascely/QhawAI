"""M2/M3 contra PostgreSQL real: índices parciales, FOR UPDATE, advisory lock, idempotencia."""

import threading
import uuid

import pytest
from qhawai.adaptadores.salida.pagos import FakePago
from qhawai.adaptadores.salida.sql.repo_negocio import (
    BloqueoPostgres,
    NotificacionesSQL,
    PagosSQL,
    PlanesSQL,
    SuscripcionesSQL,
)
from qhawai.adaptadores.salida.sql.repo_usuarios import UsuariosSQL
from qhawai.aplicacion.casos_uso.suscripciones import ServicioPagos
from qhawai.dominio.entidades import Usuario
from qhawai.dominio.errores import Conflicto
from qhawai.dominio.permisos import Rol
from qhawai.dominio.suscripcion import EstadoPago, EstadoSuscripcion, Suscripcion

from tests.fabricas import contenedor_prueba

pytestmark = pytest.mark.integracion


@pytest.fixture(scope="module")
def entorno(bd_migrada):
    c = contenedor_prueba()
    planes, suscripciones = PlanesSQL(bd_migrada), SuscripcionesSQL(bd_migrada)
    pagos = PagosSQL(bd_migrada, suscripciones, planes)
    fake = FakePago("secreto", "http://api")
    servicio = ServicioPagos(pagos, planes, {"fake": fake}, "fake", c.reloj)
    servicio._suscripciones_de = lambda uid: [
        s for s in suscripciones.listar() if s.usuario_id == uid
    ]
    return c, bd_migrada, planes, suscripciones, pagos, fake, servicio


def _usuario(motor, email):
    u = Usuario(uuid.uuid4(), email, "$argon2id$x", Rol.AGRICULTOR, "N")
    return UsuariosSQL(motor).crear(u)


def test_una_sola_pendiente_por_usuario(entorno):
    c, motor, planes, suscripciones, *_ = entorno
    u = _usuario(motor, "pend@q.pe")
    plan = planes.por_codigo("agri_basico")
    suscripciones.crear(
        Suscripcion(
            uuid.uuid4(),
            u.id,
            plan.id,
            EstadoSuscripcion.PENDIENTE,
            c.reloj.ahora(),
            frozenset({"050101"}),
        )
    )
    with pytest.raises(Conflicto):
        suscripciones.crear(
            Suscripcion(uuid.uuid4(), u.id, plan.id, EstadoSuscripcion.PENDIENTE, c.reloj.ahora())
        )


def test_webhooks_concurrentes_extienden_una_sola_vez(entorno):
    c, motor, planes, suscripciones, pagos, fake, servicio = entorno
    u = _usuario(motor, "conc@q.pe")
    plan = planes.por_codigo("agri_basico")
    s = Suscripcion(
        uuid.uuid4(),
        u.id,
        plan.id,
        EstadoSuscripcion.PENDIENTE,
        c.reloj.ahora(),
        frozenset({"050101"}),
    )
    suscripciones.crear(s)
    pago, _ = servicio.iniciar(s, plan)
    _, id_pago, _ = fake.simular(pagos.por_id(pago.id), "aprobar", c.reloj.ahora())
    webhooks = [fake.webhook_firmado(id_pago, c.reloj.ahora()) for _ in range(5)]
    hilos = [
        threading.Thread(target=servicio.procesar_webhook, args=("fake", h, d, "payment", b))
        for h, d, b in webhooks
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    final = suscripciones.por_id(s.id)
    assert final.estado is EstadoSuscripcion.ACTIVA
    assert (final.fin_en - final.inicio_en).days == 30  # no se extendió 5 veces
    assert pagos.por_id(pago.id).estado is EstadoPago.APROBADO


def test_evento_duplicado(entorno):
    *_, pagos, _, _ = entorno
    from qhawai.aplicacion.puertos_negocio import EventoWebhook

    evento = EventoWebhook("fake", "dup-1", "payment", "1", True, "a" * 64, {"x": 1})
    assert pagos.registrar_evento(evento) is True
    assert pagos.registrar_evento(evento) is False


def test_advisory_lock_exclusivo(entorno):
    motor = entorno[1]
    bloqueo = BloqueoPostgres(motor)
    with bloqueo.intentar("job") as primero, BloqueoPostgres(motor).intentar("job") as segundo:
        assert primero is True and segundo is False


def test_notificacion_idempotente(entorno):
    motor = entorno[1]
    u = _usuario(motor, "noti@q.pe")
    repo = NotificacionesSQL(motor)
    assert repo.registrar(
        u.id, "sms", "alerta_zona", "c" * 64, {"ubigeo": "050101"}, "enviada", None
    )
    assert not repo.registrar(
        u.id, "sms", "alerta_zona", "c" * 64, {"ubigeo": "050101"}, "enviada", None
    )
    assert repo.listar(u.id, 10, 0)[0]["canal"] == "sms"
