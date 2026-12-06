"""Toda ruta declara scopes o es pública; las protegidas responden 401 sin token (SEG-08)."""

import re

from fastapi.routing import APIRoute
from qhawai.adaptadores.entrada.api.app import crear_app

from tests.fabricas import contenedor_prueba


def _marcas(dependant):
    for d in dependant.dependencies:
        if getattr(d.call, "qhawai_publica", False):
            yield ("publica", ())
        scopes = getattr(d.call, "qhawai_scopes", None)
        if scopes is not None:
            yield ("protegida", scopes)
        yield from _marcas(d)


def expandir(rutas, prefijo=""):
    """Expande los routers incluidos (FastAPI ≥ 0.16x los guarda como `_IncludedRouter`)."""
    for r in rutas:
        if isinstance(r, APIRoute):
            yield r if not prefijo else _con_prefijo(r, prefijo)
        elif hasattr(r, "original_router"):
            yield from expandir(
                r.original_router.routes, prefijo + (r.include_context.prefix or "")
            )


def _con_prefijo(r, prefijo):
    import copy

    copia = copy.copy(r)
    copia.path = prefijo + r.path
    return copia


def _rutas():
    app = crear_app(contenedor_prueba())
    return app, list(expandir(app.routes))


def test_se_registran_todas_las_rutas():
    _, rutas = _rutas()
    caminos = {r.path for r in rutas}
    assert {"/auth/token", "/cuenta", "/estaciones", "/mapa/grilla", "/admin/datos"} <= caminos
    assert len(rutas) > 25


def test_toda_ruta_declara_acceso():
    _, rutas = _rutas()
    sin_marca = [f"{sorted(r.methods)} {r.path}" for r in rutas if not list(_marcas(r.dependant))]
    assert sin_marca == []


def test_protegidas_sin_token_401():
    from fastapi.testclient import TestClient

    app, rutas = _rutas()
    cliente = TestClient(app, raise_server_exceptions=False)
    for r in rutas:
        marcas = list(_marcas(r.dependant))
        if any(m[0] == "publica" for m in marcas):
            continue
        ruta = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", r.path)
        for metodo in r.methods:
            respuesta = cliente.request(metodo, ruta)
            assert respuesta.status_code in (401, 422), (
                f"{metodo} {r.path} → {respuesta.status_code}"
            )


def test_ninguna_ruta_crea_owner():
    _, rutas = _rutas()
    assert not [r for r in rutas if "owner" in r.path]
