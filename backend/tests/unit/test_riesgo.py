import pytest
from hypothesis import given
from hypothesis import strategies as st
from qhawai.dominio.riesgo import AjusteENSO, CondicionENSO, NivelRiesgo, nivel_riesgo
from qhawai_features.mes import Mes

ABRIL = Mes(2026, 4)
NINO = {ABRIL: CondicionENSO.NINO_MODERADO}


def test_neutral_no_ajusta():
    r = AjusteENSO().aplicar(0.6, ABRIL, {ABRIL: CondicionENSO.NEUTRAL})
    assert r.riesgo_ajustado == 0.6 and not r.aplicado and r.factor == 1.0


def test_nino_multiplica_por_115():
    r = AjusteENSO().aplicar(0.65, ABRIL, NINO)
    assert r.riesgo_ajustado == pytest.approx(0.7475) and r.aplicado and r.mes_enso == ABRIL


def test_tope_en_uno():
    assert AjusteENSO().aplicar(0.95, ABRIL, NINO).riesgo_ajustado == 1.0


def test_factor_por_intensidad():
    ajuste = AjusteENSO(factores={CondicionENSO.NINO_FUERTE: 1.3})
    assert ajuste.aplicar(0.5, ABRIL, {ABRIL: CondicionENSO.NINO_FUERTE}).riesgo_ajustado == 0.65
    assert ajuste.aplicar(0.5, ABRIL, {ABRIL: CondicionENSO.NINO_DEBIL}).riesgo_ajustado == 0.575


@pytest.mark.parametrize("factor", [0.9, 2.5])
def test_factor_fuera_de_rango(factor):
    with pytest.raises(ValueError):
        AjusteENSO(factor_por_defecto=factor)


def test_ventana_de_meses():
    registros = {Mes(2026, 2): CondicionENSO.NINO_DEBIL}
    assert AjusteENSO().condicion_efectiva(ABRIL, registros) == (
        CondicionENSO.NINO_DEBIL,
        Mes(2026, 2),
    )
    assert AjusteENSO(ventana_meses=1).condicion_efectiva(ABRIL, registros) == (
        CondicionENSO.NEUTRAL,
        None,
    )
    assert AjusteENSO().condicion_efectiva(ABRIL, {}) == (CondicionENSO.NEUTRAL, None)


def test_probabilidad_invalida():
    with pytest.raises(ValueError):
        AjusteENSO().aplicar(1.2, ABRIL, {})


@given(st.floats(0, 1), st.floats(1, 2))
def test_propiedad_riesgo_entre_p_y_1(p, f):
    r = AjusteENSO(factor_por_defecto=f).aplicar(p, ABRIL, NINO).riesgo_ajustado
    assert p <= r <= 1


@given(st.floats(0, 1))
def test_propiedad_neutral_es_identidad(p):
    assert AjusteENSO().aplicar(p, ABRIL, {}).riesgo_ajustado == pytest.approx(p, abs=1e-4)


@pytest.mark.parametrize(
    ("riesgo", "esperado"),
    [(0.1, NivelRiesgo.BAJO), (0.4, NivelRiesgo.VIGILANCIA), (0.7, NivelRiesgo.ALERTA)],
)
def test_niveles(riesgo, esperado):
    assert nivel_riesgo(riesgo, umbral=0.4, corte_alerta=0.7) is esperado
