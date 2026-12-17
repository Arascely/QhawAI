"""Ciclo mensual: CSV SENAMHI → mensual → SPI fijo → verificación → predicción t+1 (+ escenarios)."""

from datetime import date
from pathlib import Path

import pytest
from qhawai.adaptadores.entrada.lector_senamhi import leer_csv_senamhi
from qhawai.dominio.errores import ErrorValidacion
from qhawai_features.mes import Mes

from tests.fabricas import cargar, contenedor_prueba, csv_sintetico, preparar_modelos

CSV_WAYLLAPAMPA = (
    Path(__file__).parents[1] / "fixtures" / "senamhi_wayllapampa_2026-02.csv"
).read_bytes()


# ───────────── Lector del CSV de SENAMHI ─────────────


def test_lee_metadatos_de_la_primera_linea_y_no_del_nombre_del_archivo():
    lectura = leer_csv_senamhi(CSV_WAYLLAPAMPA)
    assert (lectura.codigo, lectura.nombre, lectura.periodo) == (
        "000664",
        "WAYLLAPAMPA",
        Mes(2026, 2),
    )


def test_wayllapampa_febrero_2026_con_s_d():
    lectura = leer_csv_senamhi(CSV_WAYLLAPAMPA)
    filas = lectura.lectura.filas
    assert lectura.lectura.filas_leidas == 28 and len(filas) == 28 and not lectura.lectura.rechazos
    assert lectura.lectura.valores_nulos == 2  # S/D en precipitación los días 2 y 3
    assert [f.fecha.day for f in filas if f.dia.precipitacion_mm is None] == [2, 3]
    dia3 = next(f for f in filas if f.fecha == date(2026, 2, 3)).dia
    assert (dia3.temp_max_c, dia3.temp_min_c, dia3.humedad_rel) == (None, None, None)
    dia1 = filas[0].dia
    assert (dia1.precipitacion_mm, dia1.temp_max_c, dia1.temp_min_c, dia1.humedad_rel) == (
        1.3,
        20.3,
        13.0,
        80.4,
    )


def test_menos888_es_cero_y_s_d_es_nulo():
    csv = (
        "Estación: X - Código: 664 - Periodo: 2026-02\n"
        "AÑO / MES / DÍA,TEMPERATURA MÁXIMA (°C),TEMPERATURA MÍNIMA (°C),HUMEDAD RELATIVA (%),PRECIPITACIÓN (mm/día)\n"
        "2026-02-01,20,10,80,-888\n2026-02-02,20,10,80,S/D\n"
    ).encode()
    lectura = leer_csv_senamhi(csv)
    assert lectura.codigo == "000664"
    assert [f.dia.precipitacion_mm for f in lectura.lectura.filas] == [0.0, None]
    assert lectura.menos888 == 1


def test_menos888_es_cero_solo_en_la_lluvia():
    """-888 es traza de lluvia: en temperatura y humedad es nulo (no 0 °C ni 0 %)."""
    csv = (
        "Estación: X - Código: 664 - Periodo: 2026-02\n"
        "AÑO / MES / DÍA,TEMPERATURA MÁXIMA (°C),TEMPERATURA MÍNIMA (°C),HUMEDAD RELATIVA (%),PRECIPITACIÓN (mm/día)\n"
        "2026-02-01,-888,-888,-888,-888\n"
    ).encode()
    lectura = leer_csv_senamhi(csv)
    dia = lectura.lectura.filas[0].dia
    assert not lectura.lectura.rechazos
    assert dia.precipitacion_mm == 0.0
    assert (dia.temp_max_c, dia.temp_min_c, dia.humedad_rel) == (None, None, None)
    assert lectura.menos888 == 1
    assert lectura.sin_dato == {"tmax": 1, "tmin": 1, "humedad": 1}


@pytest.mark.parametrize(
    ("fila", "motivo"),
    [
        ("2026-03-01,20,10,80,1", "no pertenece al periodo"),
        ("2026-02-01,20,10,80,1", "repetida"),
        ("2026-02-05,20,10,80,999", "fuera de rango"),
        ("2026-02-06,10,20,80,1", "mínima es mayor"),
    ],
)
def test_rechaza_filas_invalidas(fila, motivo):
    csv = (
        "Estación: X - Código: 000664 - Periodo: 2026-02\n"
        "AÑO / MES / DÍA,TEMPERATURA MÁXIMA (°C),TEMPERATURA MÍNIMA (°C),HUMEDAD RELATIVA (%),PRECIPITACIÓN (mm/día)\n"
        f"2026-02-01,20,10,80,1\n{fila}\n"
    ).encode()
    rechazos = leer_csv_senamhi(csv).lectura.rechazos
    assert len(rechazos) == 1 and motivo in rechazos[0][1]


def test_sin_linea_de_metadatos():
    with pytest.raises(ErrorValidacion):
        leer_csv_senamhi(b"fecha,pp\n2026-02-01,1\n2026-02-02,1\n")


# ───────────── Flujo completo en memoria ─────────────


@pytest.fixture(scope="module")
def hasta_enero():
    """Histórico sintético hasta enero de 2026 y predicciones para febrero."""
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c, hasta=date(2026, 1, 31)))
    return c


def _estandar(c):
    return c.repos.modelos.asignaciones()["estandar"]


def test_ml_service_reiniciado_se_resincroniza_antes_de_predecir(hasta_enero):
    """Tras reiniciarse, el ml-service carga el modelo de su variable de entorno: el backend
    vuelve a cargar el asignado en la base de datos en lugar de fallar con 422/409."""
    c = hasta_enero
    predictor = c.repos.predictores["estandar"]
    predictor.version = "ejemplo-del-entorno"
    resultados = c.modelos_servicio.generar()
    assert predictor.version == _estandar(c).version
    assert any(r.generadas for r in resultados)


def test_predice_t1_y_escenarios_t2_t3(hasta_enero):
    c = hasta_enero
    modelo = _estandar(c)
    preds = c.repos.predicciones.por_fecha(Mes(2026, 2), modelo.id)
    assert len(preds) == 12 and all(p.horizonte == 1 and not p.es_escenario for p in preds)
    escenarios = c.repos.predicciones.escenarios(modelo.id)
    assert {(p.horizonte, p.fecha_objetivo) for p in escenarios} == {
        (2, Mes(2026, 3)),
        (3, Mes(2026, 4)),
    }
    assert all(p.es_escenario and p.fecha_base == Mes(2026, 1) for p in escenarios)


def test_previsualizar_no_guarda_nada(hasta_enero):
    c = hasta_enero
    lectura = leer_csv_senamhi(CSV_WAYLLAPAMPA)
    antes = c.repos.mediciones.mensual(3)
    r = c.cargar_datos.previsualizar(
        CSV_WAYLLAPAMPA, lectura.codigo, lectura.periodo, lectura.lectura
    )
    assert r["estacion"]["nombre"] == "Wayllapampa" and r["periodo"] == "2026-02"
    assert r["dias_con_lluvia_valida"] == 26 and r["dias_sin_dato"] == 2 and r["mes_valido"]
    assert r["minimo_dias_validos"] == 26  # 90 % de 28 días
    total = round(sum(f.dia.precipitacion_mm or 0 for f in lectura.lectura.filas), 1)
    assert r["precipitacion_mes_mm"] == total  # regla del notebook: suma de días válidos
    assert not r["duplicado"] and not r["reemplaza"]
    assert c.repos.mediciones.mensual(3) == antes


def test_previsualizar_estacion_desconocida(hasta_enero):
    csv = CSV_WAYLLAPAMPA.replace(b"000664", b"999999")
    lectura = leer_csv_senamhi(csv)
    with pytest.raises(ErrorValidacion):
        hasta_enero.cargar_datos.previsualizar(
            csv, lectura.codigo, lectura.periodo, lectura.lectura
        )


def test_confirmar_verifica_y_predice_el_mes_siguiente(hasta_enero):
    c = hasta_enero
    modelo = _estandar(c)
    params_antes = c.repos.mediciones.parametros(3)
    lectura = leer_csv_senamhi(CSV_WAYLLAPAMPA)
    r = c.cargar_datos(
        CSV_WAYLLAPAMPA, "112069_202602.csv", lectura.lectura, None, periodo=lectura.periodo
    )
    assert r["meses_nulos"] == 0 and r["predicciones"] == "generadas"
    assert c.repos.mediciones.meses_cargados(3)[Mes(2026, 2)] == "carga"
    assert c.repos.mediciones.parametros(3) == params_antes  # SPI sin reajustar

    # Verificación: la predicción de febrero para Wayllapampa (t+1 y escenarios) tiene el real.
    assert r["predicciones_verificadas"] >= 1
    verificadas = [
        p
        for p in c.repos.predicciones.verificadas(Mes(2026, 2), Mes(2026, 2))
        if p.estacion_id == 3
    ]
    spi3 = r["spi3"]["2026-02"]
    for p in verificadas:
        assert p.sequia_real == (spi3 <= -1) and p.acierto == (p.es_sequia == p.sequia_real)

    # Predicción de marzo solo para Wayllapampa (la única con dato de febrero).
    marzo = c.repos.predicciones.por_fecha(Mes(2026, 3), modelo.id)
    assert [p.estacion_id for p in marzo] == [3] and marzo[0].fecha_base == Mes(2026, 2)

    # La misma carga otra vez → duplicado por SHA-256.
    from qhawai.dominio.errores import Conflicto

    with pytest.raises(Conflicto):
        c.cargar_datos(CSV_WAYLLAPAMPA, "otra.csv", lectura.lectura, None, periodo=lectura.periodo)


def test_desempeno_de_los_meses_nuevos(hasta_enero):
    d = hasta_enero.modelos_servicio.desempeno()
    assert d["metricas"]["n"] >= 1
    assert {"f1", "recall", "exactitud_balanceada"} <= set(d["metricas"])
    fila = next(f for f in d["filas"] if f["horizonte"] == 1)
    assert fila["estacion"] == "Wayllapampa" and fila["mes"] == "2026-02"


# ───────────── Reentrenamiento ─────────────


def test_reentrenar_activa_solo_si_f1_no_es_menor():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c, hasta=date(2026, 1, 31)))
    predictor = c.repos.predictores["estandar"]
    anterior = _estandar(c).version

    predictor.f1_candidato, predictor.f1_activo = 0.60, 0.636
    r = c.modelos_servicio.reentrenar(None)
    assert not r["activado"] and _estandar(c).version == anterior
    assert c.repos.modelos.por_version(r["version"]).metricas["prueba"]["f1"] == 0.60

    predictor.f1_candidato = 0.636  # empate: «no menor» → se activa
    r2 = c.modelos_servicio.reentrenar(None)
    assert r2["activado"] and r2["version"] != r["version"]
    assert _estandar(c).version == r2["version"]


def test_reentrenar_ranura_de_pago_usa_random_forest_y_no_toca_la_estandar():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c, hasta=date(2026, 1, 31)))
    predictor = c.repos.predictores["estandar"]
    estandar, mejor = _estandar(c).version, c.repos.modelos.asignaciones()["mejor"].version
    sin_metricas = c.modelos_servicio.reentrenar(None, "mejor")
    assert not sin_metricas["activado"] and "F1 en prueba registrado" in sin_metricas["motivo"]
    c.repos.modelos.versiones[mejor].metricas = {"f1_prueba": 0.579}  # como el registro real

    predictor.f1_candidato = 0.10  # peor que el F1 registrado del activo de «mejor» (0,579)
    r = c.modelos_servicio.reentrenar(None, "mejor")
    assert r["ranura"] == "mejor" and r["algoritmo"] == "Random Forest" and not r["activado"]
    assert c.repos.modelos.asignaciones()["mejor"].version == mejor

    predictor.f1_candidato = 0.70
    r2 = c.modelos_servicio.reentrenar(None, "mejor")
    assert r2["activado"]
    assert c.repos.modelos.asignaciones()["mejor"].version == r2["version"]
    assert _estandar(c).version == estandar  # la ranura estándar no cambia

    with pytest.raises(ErrorValidacion):
        c.modelos_servicio.reentrenar(None, "otra")


def test_dataset_de_reentrenamiento_tiene_las_17_variables():
    c = contenedor_prueba()
    preparar_modelos(c)
    cargar(c, csv_sintetico(c, hasta=date(2026, 1, 31)))
    filas = c.modelos_servicio.dataset()
    assert filas and len(filas[0].variables) == 17
    assert {f.anio for f in filas} >= {1993 + 1, 2014, 2015, 2020, 2025}
