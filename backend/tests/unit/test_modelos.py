import pytest
from qhawai.aplicacion.casos_uso.modelos import _auc, evaluar
from qhawai.dominio.errores import Conflicto, ErrorServicioExterno, ErrorValidacion, NoEncontrado
from qhawai_features.mes import Mes

from tests.fabricas import cargar, contenedor_prueba, csv_sintetico


@pytest.fixture
def c():
    return contenedor_prueba()


@pytest.mark.parametrize(
    ("version", "h1", "h2"),
    [("../x", "a" * 64, "b" * 64), ("v1", "A" * 64, "b" * 64), ("v1", "a" * 63, "b" * 64)],
)
def test_registro_invalido(c, version, h1, h2):
    with pytest.raises(ErrorValidacion):
        c.modelos_servicio.registrar(version, h1, h2, None)


def test_registro_duplicado(c):
    c.modelos_servicio.registrar("v1", "a" * 64, "b" * 64, None)
    with pytest.raises(Conflicto):
        c.modelos_servicio.registrar("v1", "a" * 64, "b" * 64, None)


def test_activar_no_registrado(c):
    with pytest.raises(NoEncontrado):
        c.modelos_servicio.activar("nada", "estandar", None)


def test_activar_asigna_ranura_y_regenera(c):
    for ranura, version in (("estandar", "ejemplo-arbol"), ("mejor", "ejemplo-logistica")):
        c.modelos_servicio.registrar(version, "a" * 64, "b" * 64, None)
        c.modelos_servicio.activar(version, ranura, None, regenerar=False)
    cargar(c, csv_sintetico(c))
    asignadas = c.repos.modelos.asignaciones()
    assert asignadas["mejor"].version == "ejemplo-logistica"
    estado = {e["ranura"]: e for e in c.modelos_servicio.estado_ranuras()}
    assert estado["estandar"]["sincronizado"] is False  # el falso informa hashes f…/e…
    v, generacion = c.modelos_servicio.activar("ejemplo-arbol", "estandar", None, regenerar=True)
    assert "estandar" in v.ranuras and generacion and generacion[0].generadas == 12


def test_activar_rechaza_artefacto_distinto(c):
    c.modelos_servicio.registrar("v1", "a" * 64, "b" * 64, None)

    def recargar_otro(version, sha1, sha2):
        from dataclasses import replace

        return replace(
            c.repos.predictores["estandar"].info(),
            version=version,
            sha256_artefacto="9" * 64,
            sha256_metadatos=sha2,
        )

    c.repos.predictores["estandar"].recargar = recargar_otro
    with pytest.raises(ErrorServicioExterno):
        c.modelos_servicio.activar("v1", "estandar", None)
    assert "estandar" not in c.repos.modelos.asignaciones()


def test_evaluar_a_mano():
    m = evaluar([(0.9, 0.5, True), (0.6, 0.5, False), (0.2, 0.5, True), (0.1, 0.5, False)])
    assert (m["vp"], m["fp"], m["fn"], m["vn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5 and m["exactitud"] == 0.5
    assert m["brier"] == pytest.approx((0.01 + 0.36 + 0.64 + 0.01) / 4, abs=1e-4)
    assert m["roc_auc"] == 0.75


def test_evaluar_sin_datos_ni_positivos():
    assert evaluar([])["n"] == 0 and evaluar([])["f1"] is None
    assert _auc([(0.3, False), (0.4, False)]) is None
    assert _auc([(0.5, True), (0.5, False)]) == 0.5  # empate


def test_metricas_por_version(c):
    for ranura, version in (("estandar", "ejemplo-arbol"), ("mejor", "ejemplo-logistica")):
        c.modelos_servicio.registrar(version, "a" * 64, "b" * 64, None)
        c.modelos_servicio.activar(version, ranura, None, regenerar=False)
    cargar(c, csv_sintetico(c))
    # Predicciones de meses pasados para tener observados: fecha_base 2025-06 → objetivo 2025-07
    c.generar_predicciones(fecha_base=Mes(2025, 6))
    r = c.modelos_servicio.metricas(Mes(2025, 1), Mes(2026, 6))
    por_version = {v["version"]: v for v in r["versiones"]}
    assert por_version["ejemplo-arbol"]["operacion"]["n"] == 12
