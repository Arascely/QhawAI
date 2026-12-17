"""Endpoints de consulta y operación del bloque 4 (acceso por plan, caché HTTP, ENSO)."""

import pytest
from fastapi.testclient import TestClient
from qhawai.adaptadores.entrada.api.app import crear_app
from qhawai.dominio.permisos import Rol

from tests.fabricas import (
    cabecera,
    cargar,
    contenedor_prueba,
    crear_usuario,
    csv_sintetico,
    preparar_modelos,
)


@pytest.fixture(scope="module")
def entorno():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c))
    cliente = TestClient(crear_app(c), raise_server_exceptions=False)
    usuarios = {
        "owner": crear_usuario(c, "owner@q.pe", rol=Rol.OWNER),
        "basico": crear_usuario(c, "basico@q.pe", plan="agri_basico"),
        "pro": crear_usuario(c, "pro@q.pe", plan="agri_pro"),
        "empresa": crear_usuario(c, "emp@q.pe", rol=Rol.EMPRESA, plan="empresa"),
        "gratis": crear_usuario(c, "gratis@q.pe"),
    }
    return c, cliente, {k: cabecera(c, u) for k, u in usuarios.items()}


def test_estaciones_geojson_publico_con_etag(entorno):
    _, cliente, _ = entorno
    r = cliente.get("/estaciones")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    assert (
        r.headers["cache-control"].startswith("public") and "s-maxage" in r.headers["cache-control"]
    )
    datos = r.json()
    assert len(datos["features"]) == 12
    pred = datos["features"][0]["properties"]["ultima_prediccion"]
    assert {
        "probabilidad_modelo",
        "riesgo_ajustado",
        "ajuste_enso_aplicado",
        "nivel_riesgo",
    } <= set(pred)
    r304 = cliente.get("/estaciones", headers={"If-None-Match": r.headers["etag"]})
    assert r304.status_code == 304 and r304.content == b""


def test_spi_publico_limitado_a_12_meses(entorno):
    _, cliente, h = entorno
    assert len(cliente.get("/estaciones/1/spi").json()["puntos"]) == 12
    assert cliente.get("/estaciones/999/spi").status_code == 404
    assert cliente.get("/estaciones/1/spi?escala=4").status_code == 422
    completo = cliente.get(
        "/estaciones/1/spi/historico?desde=2000-01&hasta=2010-12", headers=h["empresa"]
    )
    assert completo.status_code == 200 and len(completo.json()["puntos"]) == 132
    assert completo.headers["cache-control"] == "private, no-store"
    assert cliente.get("/estaciones/1/spi/historico").status_code == 401
    assert cliente.get("/estaciones/1/spi/historico", headers=h["gratis"]).status_code == 403
    invertido = cliente.get(
        "/estaciones/1/spi/historico?desde=2010-01&hasta=2000-01", headers=h["owner"]
    )
    assert invertido.status_code == 422


def test_historial_solo_de_la_propia_zona(entorno):
    c, cliente, h = entorno
    propia = next(
        e.id for e in c.repos.estaciones.listar_activas() if e.distrito_ubigeo == "050101"
    )
    ajena = next(e.id for e in c.repos.estaciones.listar_activas() if e.distrito_ubigeo != "050101")
    assert cliente.get(f"/predicciones/{propia}", headers=h["basico"]).status_code == 200
    assert cliente.get(f"/predicciones/{ajena}", headers=h["basico"]).status_code == 403
    assert cliente.get(f"/predicciones/{ajena}", headers=h["empresa"]).status_code == 200


def test_ranura_segun_plan(entorno):
    c, cliente, h = entorno
    propia = next(
        e.id for e in c.repos.estaciones.listar_activas() if e.distrito_ubigeo == "050101"
    )
    basico = cliente.get(f"/predicciones/{propia}", headers=h["basico"]).json()
    pro = cliente.get(f"/predicciones/{propia}", headers=h["pro"]).json()
    assert basico["ranura"] == "estandar" and pro["ranura"] == "mejor"
    assert basico["predicciones"][0]["modelo_version"] == "ejemplo-arbol"
    assert pro["predicciones"][0]["modelo_version"] == "ejemplo-logistica"


def test_predicciones_publicas(entorno):
    _, cliente, _ = entorno
    datos = cliente.get("/predicciones").json()
    assert datos["fecha_objetivo"] == "2026-04" and len(datos["predicciones"]) == 12
    assert datos["ranura"] == "estandar"
    assert cliente.get("/predicciones?fecha=2026-13").status_code == 422
    assert cliente.get("/predicciones?fecha=1999-01").json()["predicciones"] == []


def test_predicciones_del_modelo_de_pago_solo_con_plan(entorno):
    _, cliente, h = entorno
    assert cliente.get("/predicciones?ranura=mejor").status_code == 403
    for plan in ("gratis", "basico"):
        r = cliente.get("/predicciones?ranura=mejor", headers=h[plan])
        assert r.status_code == 403 and r.json()["type"].endswith("plan-insuficiente")
    for plan in ("pro", "empresa", "owner"):
        r = cliente.get("/predicciones?ranura=mejor", headers=h[plan])
        assert r.status_code == 200 and r.json()["ranura"] == "mejor"
        assert r.json()["modelo_version"] == "ejemplo-logistica"
        assert "private" in r.headers["cache-control"]
    publica = cliente.get("/predicciones").json()
    assert publica["modelo_version"] == "ejemplo-arbol" and "umbral" in publica
    assert cliente.get("/predicciones?ranura=otra").status_code == 422


def test_mapa_publico(entorno):
    _, cliente, _ = entorno
    prov = cliente.get("/mapa/provincias")
    assert prov.status_code == 200 and "s-maxage=3600" in prov.headers["cache-control"]
    assert len(prov.json()["features"]) == 11
    grilla = cliente.get("/mapa/grilla").json()
    assert grilla["metadatos"]["metodo"].startswith("IDW")
    assert {f["properties"]["confianza"] for f in grilla["features"]} <= {"alta", "media", "baja"}
    matriz = cliente.get("/mapa/grilla?formato=matriz").json()
    assert matriz["paso"] == 0.1


def test_mapa_distritos_filtrado_por_zonas(entorno):
    _, cliente, h = entorno
    assert cliente.get("/mapa/distritos").status_code == 401
    assert cliente.get("/mapa/distritos", headers=h["gratis"]).status_code == 403
    basico = cliente.get("/mapa/distritos", headers=h["basico"])
    assert [f["properties"]["ubigeo"] for f in basico.json()["features"]] == ["050101"]
    assert basico.headers["cache-control"] == "private, no-store"
    assert len(cliente.get("/mapa/distritos", headers=h["empresa"]).json()["features"]) == 11


def test_detalle_zona(entorno):
    _, cliente, h = entorno
    r = cliente.get("/zonas/050101", headers=h["pro"])
    assert r.status_code == 200
    assert r.json()["zona"]["confianza"] in ("alta", "media", "baja")
    assert len(r.json()["estaciones_cercanas"]) == 3
    assert cliente.get("/zonas/050401", headers=h["pro"]).status_code == 403
    assert cliente.get("/zonas/999999", headers=h["owner"]).status_code == 422
    assert cliente.get("/zonas/050101/historial", headers=h["basico"]).json()["puntos"]


def test_catalogo_zonas(entorno):
    _, cliente, _ = entorno
    r = cliente.get("/zonas")
    assert len(r.json()) == 11 and r.headers["cache-control"].startswith("public")


def test_admin_requiere_owner(entorno):
    _, cliente, h = entorno
    assert cliente.post("/admin/predicciones/generar", headers=h["empresa"]).status_code == 403
    archivo = {"archivo": ("x.csv", b"estacion_codigo,fecha,precipitacion_mm\n", "text/csv")}
    assert cliente.post("/admin/datos", files=archivo, headers=h["pro"]).status_code == 403


def test_admin_carga_y_duplicado(entorno):
    _, cliente, h = entorno
    contenido = b"estacion_codigo,fecha,precipitacion_mm\n000663,2026-03-30,3.0\n"
    archivo = {"archivo": ("parcial.csv", contenido, "text/csv")}
    r = cliente.post("/admin/datos", files=archivo, headers=h["owner"])
    assert r.status_code == 200 and r.json()["filas_actualizadas"] == 1
    duplicado = cliente.post("/admin/datos", files=archivo, headers=h["owner"])
    assert (
        duplicado.status_code == 409 and duplicado.json()["carga_id_previa"] == r.json()["carga_id"]
    )
    invalido = cliente.post(
        "/admin/datos", files={"archivo": ("m.csv", b"a,b\n1,2\n", "text/csv")}, headers=h["owner"]
    )
    assert invalido.status_code == 422


def test_admin_archivo_demasiado_grande(entorno):
    c, cliente, h = entorno
    archivo = {"archivo": ("g.csv", b"x" * (c.reglas.max_bytes_csv + 1), "text/csv")}
    assert cliente.post("/admin/datos", files=archivo, headers=h["owner"]).status_code == 413


def test_admin_enso_y_publico(entorno):
    _, cliente, h = entorno
    r = cliente.put(
        "/admin/enso/2026-04",
        json={"condicion": "nino_fuerte", "valor_icen": 1.9},
        headers=h["owner"],
    )
    assert r.status_code == 200 and r.json()["predicciones_actualizadas"] >= 12
    pred = cliente.get("/predicciones").json()
    assert pred["enso"]["condicion"] == "nino_fuerte"
    assert all(p["ajuste_enso_aplicado"] for p in pred["predicciones"])
    assert cliente.get("/enso?desde=2026-01&hasta=2026-12").json()[0]["condicion"] == "nino_fuerte"
    assert (
        cliente.put(
            "/admin/enso/2026-04", json={"condicion": "la_nina"}, headers=h["owner"]
        ).status_code
        == 422
    )
    assert cliente.delete("/admin/enso/2026-04", headers=h["owner"]).status_code == 200
    assert cliente.delete("/admin/enso/2026-04", headers=h["owner"]).status_code == 404


def test_admin_generar_y_precalcular(entorno):
    _, cliente, h = entorno
    r = cliente.post("/admin/predicciones/generar", headers=h["owner"])
    assert r.status_code == 200 and {x["ranura"] for x in r.json()["por_ranura"]} == {
        "estandar",
        "mejor",
    }
    r = cliente.post(
        "/admin/mapa/precalcular", json={"fecha_objetivo": "2026-04"}, headers=h["owner"]
    )
    assert r.status_code == 200 and r.json()["capas"] == 8
