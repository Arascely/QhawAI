"""Matriz rol × plan × verificación → scopes y zonas (M1 §1)."""

import pytest
from qhawai.dominio.permisos import TODAS_LAS_ZONAS, Rol, Scope, resolver_permisos

BASICO = ["zonas_propias", "historico_completo", "alertas_sms", "alertas_whatsapp"]
PRO = [*BASICO, "modelo_mejor"]
EMPRESA = ["zonas_todas", "historico_completo", "modelo_mejor", "api_acceso", "reportes_pdf"]


@pytest.mark.parametrize(
    ("rol", "capacidades", "esperados", "zonas"),
    [
        (Rol.AGRICULTOR, [], {"cuenta"}, set()),
        (
            Rol.AGRICULTOR,
            BASICO,
            {"cuenta", "zonas:propias", "historico:completo", "alertas"},
            {"050101"},
        ),
        (
            Rol.AGRICULTOR,
            PRO,
            {"cuenta", "zonas:propias", "historico:completo", "alertas", "modelo:mejor"},
            {"050101"},
        ),
        (Rol.EMPRESA, [], {"cuenta"}, set()),
        (
            Rol.EMPRESA,
            EMPRESA,
            {"cuenta", "zonas:todas", "historico:completo", "modelo:mejor", "api", "reportes:pdf"},
            {TODAS_LAS_ZONAS},
        ),
    ],
)
def test_matriz(rol, capacidades, esperados, zonas):
    p = resolver_permisos(rol, True, capacidades, ["050101"])
    assert p.scopes == esperados
    assert p.zonas == zonas


def test_owner_tiene_todo():
    p = resolver_permisos(Rol.OWNER, False)
    assert p.scopes == {str(s) for s in Scope}
    assert p.zonas == {TODAS_LAS_ZONAS}


@pytest.mark.parametrize("rol", [Rol.AGRICULTOR, Rol.EMPRESA])
def test_sin_verificar_solo_cuenta(rol):
    p = resolver_permisos(rol, False, EMPRESA + PRO, ["050101"])
    assert p.scopes == {"cuenta"} and p.zonas == set()


def test_no_hay_escalada_de_privilegios():
    """Un agricultor con un plan Empresa (dato corrupto) no obtiene api ni reportes (SEG-18)."""
    p = resolver_permisos(Rol.AGRICULTOR, True, EMPRESA)
    assert (
        "api" not in p.scopes and "reportes:pdf" not in p.scopes and "zonas:todas" not in p.scopes
    )
    assert "datos:cargar" not in resolver_permisos(Rol.EMPRESA, True, EMPRESA).scopes
