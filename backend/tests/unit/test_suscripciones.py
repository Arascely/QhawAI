"""Suscripciones + FakePago (CU-15…CU-21) con adaptadores en memoria."""

from datetime import timedelta

import pytest
from qhawai.dominio.errores import Conflicto, ErrorValidacion, NoAutenticado, Prohibido
from qhawai.dominio.permisos import Rol
from qhawai.dominio.suscripcion import EstadoPago, EstadoSuscripcion
from qhawai_features.mes import Mes

from tests.fabricas import cargar, contenedor_prueba, crear_usuario, csv_sintetico, preparar_modelos


@pytest.fixture
def c():
    return contenedor_prueba()


def _pagar(c, checkout, resultado="aprobar", **kwargs):
    fake = c.proveedores_pago["fake"]
    pago = c.repo_pagos.por_id(checkout.pago.id)
    cabeceras, data_id, cuerpo = fake.simular(pago, resultado, c.reloj.ahora(), **kwargs)
    return c.pagos.procesar_webhook("fake", cabeceras, data_id, "payment", cuerpo), (
        cabeceras,
        data_id,
        cuerpo,
    )


def test_crear_valida_rol_zonas_y_verificacion(c):
    agricultor = crear_usuario(c, "a@q.pe")
    with pytest.raises(ErrorValidacion):
        c.suscripciones.crear(agricultor.id, "empresa", [])  # rol no permitido
    with pytest.raises(ErrorValidacion):
        c.suscripciones.crear(agricultor.id, "agri_basico", ["050101", "050201"])  # más de 1 zona
    with pytest.raises(ErrorValidacion):
        c.suscripciones.crear(agricultor.id, "agri_basico", ["059999"])  # inexistente
    sin_verificar = crear_usuario(c, "b@q.pe", verificado=False)
    with pytest.raises(Prohibido):
        c.suscripciones.crear(sin_verificar.id, "agri_basico", ["050101"])


def test_flujo_pago_aprobado_da_permisos(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_pro", ["050101"])
    assert checkout.suscripcion.estado is EstadoSuscripcion.PENDIENTE
    assert checkout.checkout_url.endswith(f"/dev/pagos/{checkout.pago.id}")
    assert checkout.pago.monto_centimos == 1500
    with pytest.raises(Conflicto):
        c.suscripciones.crear(u.id, "agri_basico", ["050101"])  # ya hay una pendiente
    resultado, _ = _pagar(c, checkout)
    assert resultado == "procesado"
    s, plan = c.suscripciones.actual(u.id)
    assert s.estado is EstadoSuscripcion.ACTIVA and plan.codigo == "agri_pro"
    principal = c.auth.principal_de(c.auth.usuarios.por_id(u.id))
    assert {"modelo:mejor", "zonas:propias", "alertas"} <= principal.scopes and principal.zonas == {
        "050101"
    }


def test_webhook_duplicado_y_atrasado_son_idempotentes(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    _, webhook = _pagar(c, checkout)
    fin = c.suscripciones.actual(u.id)[0].fin_en
    assert c.pagos.procesar_webhook("fake", *webhook[:2], "payment", webhook[2]) == "duplicado"
    # Mismo pago, nuevo envío (otro request-id): no vuelve a extender la suscripción.
    fake = c.proveedores_pago["fake"]
    cabeceras, data_id, cuerpo = fake.webhook_firmado(webhook[1], c.reloj.ahora())
    assert c.pagos.procesar_webhook("fake", cabeceras, data_id, "payment", cuerpo) == "procesado"
    assert c.suscripciones.actual(u.id)[0].fin_en == fin


def test_firma_invalida(c):
    with pytest.raises(NoAutenticado):
        c.pagos.procesar_webhook(
            "fake", {"x-request-id": "r", "x-signature": "ts=1,v1=x"}, "1", "payment", b"{}"
        )


def test_monto_distinto_se_rechaza(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    _pagar(c, checkout, monto_centimos=1)
    pago = c.repo_pagos.por_id(checkout.pago.id)
    assert pago.estado is EstadoPago.RECHAZADO and pago.detalle_estado == "monto_no_coincide"
    assert c.suscripciones.actual(u.id)[0].estado is EstadoSuscripcion.PENDIENTE


def test_reembolso_cancela(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    _pagar(c, checkout)
    _pagar(c, checkout, "reembolsar")
    assert c.repo_pagos.por_id(checkout.pago.id).estado is EstadoPago.REEMBOLSADO
    assert c.suscripciones.actual(u.id) is None
    assert c.auth.principal_de(c.auth.usuarios.por_id(u.id)).scopes == {"cuenta"}


def test_cambio_de_plan_cancela_la_anterior(c):
    u = crear_usuario(c, "a@q.pe")
    _pagar(c, c.suscripciones.crear(u.id, "agri_basico", ["050101"]))
    _pagar(c, c.suscripciones.crear(u.id, "agri_pro", ["050401"]))
    activas = [
        s for s in c.suscripciones.suscripciones.listar() if s.estado is EstadoSuscripcion.ACTIVA
    ]
    assert len(activas) == 1 and c.suscripciones.actual(u.id)[1].codigo == "agri_pro"
    canceladas = c.suscripciones.suscripciones.listar("cancelada")
    assert canceladas[0].motivo_cancelacion == "cambio_plan"


def test_renovar_y_cambiar_zonas(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    _pagar(c, checkout)
    s = c.suscripciones.cambiar_zonas(u.id, checkout.suscripcion.id, ["050401"])
    assert s.zonas == {"050401"}
    with pytest.raises(Conflicto):
        c.suscripciones.cambiar_zonas(u.id, checkout.suscripcion.id, ["050501"])
    fin = c.suscripciones.actual(u.id)[0].fin_en
    renovacion = c.suscripciones.renovar(u.id, checkout.suscripcion.id)
    _pagar(c, renovacion)
    assert c.suscripciones.actual(u.id)[0].fin_en == fin + timedelta(days=30)


def test_cancelar_solo_pendiente(c):
    u = crear_usuario(c, "a@q.pe")
    checkout = c.suscripciones.crear(u.id, "agri_basico", ["050101"])
    assert (
        c.suscripciones.cancelar(u.id, checkout.suscripcion.id).estado
        is EstadoSuscripcion.CANCELADA
    )
    otra = crear_usuario(c, "b@q.pe")
    with pytest.raises(Exception):  # noqa: B017 - ajena → NoEncontrado
        c.suscripciones.cancelar(otra.id, checkout.suscripcion.id)


def test_job_vencimientos(c):
    u = crear_usuario(c, "a@q.pe")
    _pagar(c, c.suscripciones.crear(u.id, "agri_basico", ["050101"]))
    pendiente_user = crear_usuario(c, "b@q.pe")
    c.suscripciones.crear(pendiente_user.id, "agri_basico", ["050101"])
    c.reloj.avanzar(days=28)
    assert c.suscripciones.revisar_vencimientos() == {"vencidas": 0, "canceladas": 1, "avisos": 1}
    assert c.notificador.ultimo("vence_pronto").destino == "a@q.pe"
    assert c.suscripciones.revisar_vencimientos()["avisos"] == 0  # aviso único
    c.reloj.avanzar(days=3)
    assert c.suscripciones.revisar_vencimientos()["vencidas"] == 1
    assert c.auth.principal_de(c.auth.usuarios.por_id(u.id)).scopes == {"cuenta"}


def test_job_con_bloqueo_ocupado(c):
    with c.suscripciones.bloqueo.intentar("revisar_vencimientos"):
        assert c.suscripciones.revisar_vencimientos() == {"omitido": 1}


def test_alertas_a_agricultores():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c))
    # Zona con mayor riesgo para el modelo estándar en 2026-04.
    estandar = c.repos.modelos.asignaciones()["estandar"]
    zonas = sorted(
        (
            c.repos.mapa.riesgo_zona(d.ubigeo, Mes(2026, 4), estandar.id)
            for d in c.repos.geografia.distritos()
        ),
        key=lambda z: -z.riesgo_ajustado,
    )
    zona = zonas[0]
    assert zona.nivel_riesgo != "bajo"
    con_tel = crear_usuario(c, "a@q.pe", telefono="+51987654321")
    sin_tel = crear_usuario(c, "b@q.pe")
    for u in (con_tel, sin_tel):
        _pagar(c, c.suscripciones.crear(u.id, "agri_basico", [zona.ubigeo]))
    assert c.suscripciones.notificar_alertas(Mes(2026, 4)) == 1
    mensaje = c.notificador.ultimo("alerta_zona")
    assert mensaje.canal == "whatsapp" and mensaje.destino == "+51987654321"
    assert c.suscripciones.notificar_alertas(Mes(2026, 4)) == 0  # idempotente
    fallidas = [n for n in c.notificaciones.datos.values() if n["estado"] == "fallida"]
    assert fallidas[0]["error"] == "sin_telefono"


def test_metricas_de_negocio(c):
    for i, plan in enumerate(["agri_basico", "agri_pro"]):
        u = crear_usuario(c, f"u{i}@q.pe")
        _pagar(c, c.suscripciones.crear(u.id, plan, ["050101"]))
    e = crear_usuario(c, "e@q.pe", rol=Rol.EMPRESA)
    _pagar(c, c.suscripciones.crear(e.id, "empresa", []))
    m = c.suscripciones.metricas_negocio(Mes(2026, 4), Mes(2026, 4), c.repo_pagos.listar())
    assert m["suscriptores_activos"] == {"agri_basico": 1, "agri_pro": 1, "empresa": 1}
    assert m["mrr_centimos"] == 500 + 1500 + 15000
    assert m["meses"][0]["ingresos_centimos"] == 17000 and m["meses"][0]["altas"] == 3
