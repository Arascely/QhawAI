import uuid
from datetime import UTC, datetime, timedelta

import pytest
from qhawai.dominio.errores import Conflicto
from qhawai.dominio.suscripcion import EstadoPago, EstadoSuscripcion, Pago, Suscripcion

T0 = datetime(2026, 4, 1, tzinfo=UTC)


def _s(estado=EstadoSuscripcion.PENDIENTE) -> Suscripcion:
    return Suscripcion(uuid.uuid4(), uuid.uuid4(), 2, estado, T0)


def test_activar_y_renovar_antes_y_despues_de_vencer():
    s = _s()
    s.activar_o_renovar(T0, 30)
    assert s.estado is EstadoSuscripcion.ACTIVA and s.fin_en == T0 + timedelta(days=30)
    s.activar_o_renovar(T0 + timedelta(days=10), 30)  # renovación anticipada: suma al fin
    assert s.fin_en == T0 + timedelta(days=60)
    assert s.vencer(T0 + timedelta(days=61)) and s.estado is EstadoSuscripcion.VENCIDA
    s.activar_o_renovar(T0 + timedelta(days=70), 30)  # renovación tras vencer: desde ahora
    assert s.fin_en == T0 + timedelta(days=100)


def test_no_se_activa_una_cancelada():
    s = _s()
    s.cancelar("usuario", T0)
    with pytest.raises(Conflicto):
        s.activar_o_renovar(T0, 30)


def test_vencer_solo_si_paso_el_fin():
    s = _s()
    s.activar_o_renovar(T0, 30)
    assert not s.vencer(T0 + timedelta(days=29))
    assert s.vigente(T0 + timedelta(days=29))


def test_cambio_de_zonas_una_vez_por_periodo():
    s = _s()
    s.activar_o_renovar(T0, 30)
    assert s.puede_cambiar_zonas(30)
    s.zonas_cambiadas_en = T0 + timedelta(days=1)
    assert not s.puede_cambiar_zonas(30)
    s.activar_o_renovar(T0 + timedelta(days=29), 30)  # nuevo periodo
    assert s.puede_cambiar_zonas(30)


def test_pago_transiciones_monotonas():
    p = Pago(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "fake", uuid.uuid4(), 500, T0)
    assert p.transicionar(EstadoPago.APROBADO, T0)
    assert not p.transicionar(EstadoPago.PENDIENTE, T0)  # un webhook atrasado no revierte
    assert not p.transicionar(EstadoPago.RECHAZADO, T0)
    assert p.transicionar(EstadoPago.REEMBOLSADO, T0)
    assert not p.transicionar(EstadoPago.APROBADO, T0)
