"""ServicioAuth con adaptadores en memoria (CU-10…CU-14)."""

import pytest
from qhawai.dominio.errores import (
    Conflicto,
    DemasiadasSolicitudes,
    ErrorValidacion,
    NoAutenticado,
    Prohibido,
)
from qhawai.dominio.permisos import Rol

from tests.fabricas import CONTRASENA, asignar_plan, contenedor_prueba, crear_usuario


@pytest.fixture
def c():
    return contenedor_prueba()


def test_registro_envia_verificacion_y_no_da_permisos_hasta_verificar(c):
    c.auth.registrar("Ana@Ejemplo.pe", CONTRASENA, "Ana", "agricultor", "1.1.1.1")
    usuario = c.auth.usuarios.por_email("ana@ejemplo.pe")
    assert usuario and not usuario.email_verificado
    assert c.auth.principal_de(usuario).scopes == {"cuenta"}
    mensaje = c.notificador.ultimo("verificar_email")
    c.auth.verificar_email(mensaje.variables["token"])
    assert c.auth.usuarios.por_email("ana@ejemplo.pe").email_verificado


def test_registro_duplicado_no_revela_y_avisa(c):
    crear_usuario(c, "ana@ejemplo.pe")
    c.auth.registrar("ana@ejemplo.pe", CONTRASENA, "Ana", "agricultor", "1.1.1.1")  # sin excepción
    assert c.notificador.ultimo("ya_tienes_cuenta").destino == "ana@ejemplo.pe"


@pytest.mark.parametrize(
    ("rol", "contrasena"),
    [("owner", CONTRASENA), ("agricultor", "corta"), ("agricultor", "ayacucho2026")],
)
def test_registro_invalido(c, rol, contrasena):
    with pytest.raises(ErrorValidacion):
        c.auth.registrar("x@ejemplo.pe", contrasena, "X", rol, "1.1.1.1")


def test_registro_limitado_por_ip(c):
    for i in range(5):
        c.auth.registrar(f"u{i}@ejemplo.pe", CONTRASENA, "U", "agricultor", "9.9.9.9")
    with pytest.raises(DemasiadasSolicitudes):
        c.auth.registrar("u6@ejemplo.pe", CONTRASENA, "U", "agricultor", "9.9.9.9")


def test_token_de_verificacion_un_solo_uso_y_vence(c):
    c.auth.registrar("b@ejemplo.pe", CONTRASENA, "B", "empresa", "1.1.1.1")
    tok = c.notificador.ultimo("verificar_email").variables["token"]
    c.auth.verificar_email(tok)
    with pytest.raises(ErrorValidacion):
        c.auth.verificar_email(tok)
    c.auth.registrar("c@ejemplo.pe", CONTRASENA, "C", "empresa", "1.1.1.1")
    tok2 = c.notificador.ultimo("verificar_email").variables["token"]
    c.reloj.avanzar(hours=25)
    with pytest.raises(ErrorValidacion):
        c.auth.verificar_email(tok2)


def test_login_y_scopes_segun_plan(c):
    u = crear_usuario(c, "pro@ejemplo.pe", plan="agri_pro")
    sesion = c.auth.iniciar_sesion("PRO@ejemplo.pe", CONTRASENA, "1.1.1.1")
    assert "modelo:mejor" in sesion.scope and "zonas:propias" in sesion.scope
    assert c.tokens.validar(sesion.access_token).zonas == {"050101"}
    assert sesion.principal.usuario_id == u.id


def test_login_invalido_y_limite(c):
    crear_usuario(c, "a@ejemplo.pe")
    for _ in range(5):
        with pytest.raises(NoAutenticado):
            c.auth.iniciar_sesion("a@ejemplo.pe", "incorrecta-123456", "2.2.2.2")
    with pytest.raises(DemasiadasSolicitudes):
        c.auth.iniciar_sesion("a@ejemplo.pe", CONTRASENA, "2.2.2.2")


def test_login_usuario_inexistente(c):
    with pytest.raises(NoAutenticado):
        c.auth.iniciar_sesion("nadie@ejemplo.pe", CONTRASENA, "1.1.1.1")


def test_refresh_rota_y_detecta_reuso(c):
    crear_usuario(c, "a@ejemplo.pe")
    s1 = c.auth.iniciar_sesion("a@ejemplo.pe", CONTRASENA, "1.1.1.1")
    s2 = c.auth.renovar(s1.refresh_token)
    assert s2.refresh_token != s1.refresh_token
    with pytest.raises(NoAutenticado):
        c.auth.renovar(s1.refresh_token)  # reuso → revoca familia
    with pytest.raises(NoAutenticado):
        c.auth.renovar(s2.refresh_token)  # también quedó revocado


def test_refresh_refleja_cambio_de_plan(c):
    u = crear_usuario(c, "a@ejemplo.pe")
    s1 = c.auth.iniciar_sesion("a@ejemplo.pe", CONTRASENA, "1.1.1.1")
    assert s1.scope == "cuenta"
    asignar_plan(c, u, "agri_basico")
    assert "alertas" in c.auth.renovar(s1.refresh_token).scope


def test_refresh_vencido_y_logout(c):
    crear_usuario(c, "a@ejemplo.pe")
    s = c.auth.iniciar_sesion("a@ejemplo.pe", CONTRASENA, "1.1.1.1")
    c.auth.cerrar_sesion(s.refresh_token)
    with pytest.raises(NoAutenticado):
        c.auth.renovar(s.refresh_token)
    s2 = c.auth.iniciar_sesion("a@ejemplo.pe", CONTRASENA, "1.1.1.1")
    c.reloj.avanzar(days=31)
    with pytest.raises(NoAutenticado):
        c.auth.renovar(s2.refresh_token)


def test_api_keys(c):
    u = crear_usuario(c, "e@empresa.pe", rol=Rol.EMPRESA, plan="empresa")
    principal = c.auth.principal_de(u)
    registro, clave = c.auth.crear_api_key(principal, "integración")
    assert clave.startswith("qk_") and registro.prefijo == clave[:11]
    assert registro.sha256_clave != clave
    via_key = c.auth.autenticar_api_key(clave)
    assert via_key.via_api_key and "zonas:todas" in via_key.scopes and "api" not in via_key.scopes
    for i in range(4):
        c.auth.crear_api_key(principal, f"k{i}")
    with pytest.raises(Conflicto):
        c.auth.crear_api_key(principal, "sexta")
    c.auth.revocar_api_key(principal, registro.id)
    with pytest.raises(NoAutenticado):
        c.auth.autenticar_api_key(clave)


def test_api_key_requiere_plan_vigente(c):
    u = crear_usuario(c, "e@empresa.pe", rol=Rol.EMPRESA, plan="empresa")
    _, clave = c.auth.crear_api_key(c.auth.principal_de(u), "k")
    del c.extras["planes_memoria"].asignados[u.id]  # vence el plan
    with pytest.raises(Prohibido):
        c.auth.autenticar_api_key(clave)


def test_agricultor_no_puede_crear_api_key(c):
    u = crear_usuario(c, "a@ejemplo.pe", plan="agri_pro")
    with pytest.raises(Prohibido):
        c.auth.crear_api_key(c.auth.principal_de(u), "k")


def test_actualizar_perfil(c):
    u = crear_usuario(c, "a@ejemplo.pe")
    actualizado = c.auth.actualizar_perfil(u.id, telefono="+51987654321", canal_alertas="sms")
    assert actualizado.telefono_e164 == "+51987654321" and actualizado.canal_alertas == "sms"
    with pytest.raises(ErrorValidacion):
        c.auth.actualizar_perfil(u.id, canal_alertas="paloma")
