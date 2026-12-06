from qhawai.dominio.permisos import Rol

from tests.fabricas import CONTRASENA, cabecera, crear_usuario


def test_flujo_registro_verificacion_login_refresh_logout(cliente, c):
    r = cliente.post(
        "/auth/registro",
        json={
            "email": "ana@ejemplo.pe",
            "password": CONTRASENA,
            "nombre": "Ana",
            "rol": "agricultor",
        },
    )
    assert r.status_code == 202
    token_verif = c.notificador.ultimo("verificar_email").variables["token"]
    assert cliente.post("/auth/verificar-email", json={"token": token_verif}).status_code == 204

    r = cliente.post("/auth/token", data={"username": "ana@ejemplo.pe", "password": CONTRASENA})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, no-store"
    cookie = r.headers["set-cookie"]
    assert (
        "httponly" in cookie.lower()
        and "samesite=strict" in cookie.lower()
        and "path=/auth" in cookie.lower()
    )
    access = r.json()["access_token"]

    perfil = cliente.get("/cuenta", headers={"Authorization": f"Bearer {access}"})
    assert perfil.status_code == 200 and perfil.json()["email_verificado"] is True

    assert cliente.post("/auth/refresh").status_code == 422  # falta X-Requested-With
    r2 = cliente.post("/auth/refresh", headers={"X-Requested-With": "qhawai"})
    assert r2.status_code == 200 and r2.json()["access_token"] != access

    assert cliente.post("/auth/logout").status_code == 204
    assert cliente.post("/auth/refresh", headers={"X-Requested-With": "qhawai"}).status_code == 401


def test_registro_misma_respuesta_si_existe(cliente, c):
    crear_usuario(c, "ya@ejemplo.pe")
    cuerpo = {"email": "ya@ejemplo.pe", "password": CONTRASENA, "nombre": "X", "rol": "empresa"}
    nuevo = {**cuerpo, "email": "nuevo@ejemplo.pe"}
    r1, r2 = cliente.post("/auth/registro", json=cuerpo), cliente.post("/auth/registro", json=nuevo)
    assert r1.status_code == r2.status_code == 202 and r1.json() == r2.json()


def test_registro_owner_rechazado(cliente):
    r = cliente.post(
        "/auth/registro",
        json={"email": "o@ejemplo.pe", "password": CONTRASENA, "nombre": "O", "rol": "owner"},
    )
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


def test_login_invalido_es_generico(cliente, c):
    crear_usuario(c, "a@ejemplo.pe")
    r1 = cliente.post(
        "/auth/token", data={"username": "a@ejemplo.pe", "password": "incorrecta-1234"}
    )
    r2 = cliente.post(
        "/auth/token", data={"username": "nadie@ejemplo.pe", "password": "incorrecta-1234"}
    )
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"]
    assert r1.headers["www-authenticate"] == "Bearer"


def test_token_basura_401(cliente):
    assert cliente.get("/cuenta", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_actualizar_perfil(cliente, c):
    u = crear_usuario(c, "a@ejemplo.pe")
    r = cliente.patch(
        "/cuenta", json={"telefono": "+51987654321", "canal_alertas": "sms"}, headers=cabecera(c, u)
    )
    assert r.status_code == 200 and r.json()["telefono"] == "+51987654321"
    assert (
        cliente.patch("/cuenta", json={"telefono": "987"}, headers=cabecera(c, u)).status_code
        == 422
    )


def test_api_keys_via_http(cliente, c):
    u = crear_usuario(c, "e@empresa.pe", rol=Rol.EMPRESA, plan="empresa")
    r = cliente.post("/cuenta/api-keys", json={"nombre": "erp"}, headers=cabecera(c, u))
    assert r.status_code == 201
    clave = r.json()["clave"]
    listado = cliente.get("/cuenta/api-keys", headers=cabecera(c, u)).json()
    assert "clave" not in listado[0]
    # La API key autentica rutas que exigen scopes del plan
    assert cliente.get("/cuenta", headers={"X-API-Key": clave}).status_code == 200
    assert cliente.get("/cuenta", headers={"X-API-Key": "qk_falsa"}).status_code == 401
    kid = r.json()["id"]
    assert cliente.delete(f"/cuenta/api-keys/{kid}", headers=cabecera(c, u)).status_code == 204


def test_agricultor_sin_scope_api_403(cliente, c):
    u = crear_usuario(c, "a@ejemplo.pe", plan="agri_basico")
    assert cliente.get("/cuenta/api-keys", headers=cabecera(c, u)).status_code == 403


def test_cabeceras_de_seguridad_y_rate_limit(cliente):
    r = cliente.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "ratelimit-limit" in r.headers and "x-request-id" in r.headers


def test_rate_limit_visitante(cliente, c):
    c.limitador._reloj = lambda: 1000.0  # reloj congelado
    codigos = [cliente.get("/health").status_code for _ in range(61)]
    assert codigos[:60] == [200] * 60 and codigos[60] == 429
