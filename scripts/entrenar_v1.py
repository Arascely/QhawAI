"""Reentrena la versión v1 del modelo en Qhawai, con el MISMO procedimiento del notebook final.

Por qué: el `modelo_sequia.joblib` del notebook se guardó con scikit-learn 1.6.1 y el ml-service
exige 1.9.1 (los pickles no son portables, S-11). Este script repite el notebook con la versión
del servicio y comprueba que el resultado es el mismo antes de registrarlo.

Entradas (fuera de git):
  ml-service/entrenamiento/datos/INF METEOROLOGICA DIARIA - 16209.xlsx   histórico SENAMHI
  ml-service/models/spi_params.json       parámetros gamma del notebook (ajuste 1993-2014)
  ml-service/models/resultados_modelo.json  resultados del notebook (para comparar)
Salida:
  ml-service/models/v1.pkl + v1.json  (y sus SHA-256 en pantalla, para registrarlos)

Uso (desde la raíz):  .venv/Scripts/python scripts/entrenar_v1.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
EXCEL = RAIZ / "ml-service" / "entrenamiento" / "datos" / "INF METEOROLOGICA DIARIA - 16209.xlsx"
MODELOS = RAIZ / "ml-service" / "models"
ESTACIONES = RAIZ / "db" / "seed" / "estaciones.csv"

# Cifras de control del notebook final (sección 11, conjunto de prueba 2020-2025).
CONTROL = {"meses_validos": 4295, "filas": 3620, "algoritmo": "Árbol de decisión", "umbral": 0.55,
           "f1_prueba": 0.636, "roc_auc_prueba": 0.905}  # fmt: skip
TOLERANCIA_METRICA = 0.001
TOLERANCIA_PROBABILIDAD = 1e-3  # el JSON del notebook redondea a 4 decimales


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    from qhawai.adaptadores.entrada.lector_historico import leer_excel_senamhi
    from qhawai_features.agregacion import ConfigAgregacion, agregar_serie
    from qhawai_features.variables_modelo import (
        VARIABLES_MODELO,
        Ubicacion,
        climatologia,
        construir_variables,
        leer_parametros_spi,
        rango_series,
    )
    from qhawai_ml.entrenamiento import Fila, entrenar

    estaciones = {f["codigo"]: f for f in csv.DictReader(ESTACIONES.open(encoding="utf-8"))}
    lectura = leer_excel_senamhi(EXCEL, estaciones, 1993, 2025)
    diarios: dict[str, dict] = defaultdict(dict)
    for fila in lectura.filas:
        diarios[fila.codigo][fila.fecha] = fila.dia.precipitacion_mm
    mensual = {
        c: {m: v.precipitacion_mm for m, v in agregar_serie(d, ConfigAgregacion()).items()}
        for c, d in diarios.items()
    }
    validos = sum(v is not None for s in mensual.values() for v in s.values())
    print(f"Meses válidos: {validos} (notebook: {CONTROL['meses_validos']})")

    parametros = leer_parametros_spi(json.loads((MODELOS / "spi_params.json").read_text("utf-8")))
    ubicaciones = {
        c: Ubicacion(float(e["altitud_m"]), float(e["latitud"]), float(e["longitud"]))
        for c, e in estaciones.items()
    }
    clima = {c: climatologia(s) for c, s in mensual.items()}
    tabla = construir_variables(mensual, ubicaciones, parametros, clima, rango_series(mensual))
    completas = [f for f in tabla if f.completa and f.sequia_t1 is not None]
    print(f"Observaciones: {len(completas)} (notebook: {CONTROL['filas']})")

    filas = [Fila(f.mes.anio, f.valores, int(f.sequia_t1)) for f in completas]  # type: ignore[arg-type]
    r = entrenar(filas, VARIABLES_MODELO, "v1", MODELOS)
    prueba = r["metricas"]["prueba"]
    print(f"Modelo: {r['algoritmo']} · umbral {r['umbral']} · F1 prueba {prueba['f1']:.4f} · "
          f"ROC-AUC {prueba['roc_auc']:.4f}")  # fmt: skip

    # Probabilidades frente a las del notebook, fila por fila.
    import joblib
    import pandas as pd

    modelo = joblib.load(MODELOS / "v1.pkl")
    X = pd.DataFrame([f.valores for f in completas], columns=list(VARIABLES_MODELO))  # noqa: N806
    propias = {(f.codigo, f.mes.anio, f.mes.mes): p for f, p in zip(completas, modelo.predict_proba(X)[:, 1], strict=True)}
    notebook = json.loads((MODELOS / "resultados_modelo.json").read_text("utf-8"))["predicciones"]
    diferencias = [abs(propias[(p["codigo"], p["anio"], p["mes"])] - p["prob_sequia"]) for p in notebook]
    print(f"Probabilidades comparadas: {len(diferencias)} · diferencia máxima {max(diferencias):.2e}")

    errores = []
    if validos != CONTROL["meses_validos"] or len(completas) != CONTROL["filas"]:
        errores.append("las cifras de control de datos no coinciden")
    if r["algoritmo"] != CONTROL["algoritmo"] or r["umbral"] != CONTROL["umbral"]:
        errores.append("no se eligió el mismo modelo o umbral que el notebook")
    for clave, valor in (("f1", CONTROL["f1_prueba"]), ("roc_auc", CONTROL["roc_auc_prueba"])):
        if abs(prueba[clave] - valor) > TOLERANCIA_METRICA:
            errores.append(f"{clave} en prueba = {prueba[clave]} (notebook {valor})")
    if len(diferencias) != CONTROL["filas"] or max(diferencias) > TOLERANCIA_PROBABILIDAD:
        errores.append("las probabilidades no coinciden con las del notebook")
    if errores:
        for e in errores:
            print("ERROR:", e)
        print("v1.pkl/v1.json quedaron escritos, pero NO los registres.")
        return 1
    print("\nOK: v1 reproduce el notebook. Regístrala y actívala:")
    print(f"  MODELO_ESTANDAR_VERSION=v1\n  MODELO_ESTANDAR_SHA256={r['sha256_artefacto']}\n"
          f"  MODELO_ESTANDAR_METADATOS_SHA256={r['sha256_metadatos']}")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
