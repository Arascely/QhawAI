"""Convierte los resultados oficiales del modelo al formato que lee el frontend.

Entrada:  ml-service/models/resultados_modelo.json   (exportado del notebook; fuera de git)
          db/seed/estaciones.csv                     (nombres, provincia, distrito, coordenadas)
Salida:   frontend/src/data/resultados.json          (versionado; lo importa frontend/src/data/fuente.ts)

Convenciones del archivo de entrada (supuesto S-13, verificado abajo):
  - En `predicciones`, `anio`/`mes` es el mes t (datos), `spi3` es el SPI-3 de t y
    `clase_real` es la sequía observada en t+1. Por eso el mes objetivo es t+1.
  - En `pronostico_ene2026`, `anio`/`mes` ya es el mes objetivo (enero 2026).

Uso (desde la raíz del repo):  .venv/Scripts/python scripts/convertir_resultados.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import unicodedata
from datetime import date
from itertools import pairwise
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "ml-service" / "models" / "resultados_modelo.json"
ESTACIONES = RAIZ / "db" / "seed" / "estaciones.csv"
SALIDA = RAIZ / "frontend" / "src" / "data" / "resultados.json"

# Límite inferior del nivel «medio» del semáforo (convención de la interfaz, no del modelo).
UMBRAL_MEDIO = 0.25

# Nombre en el JSON → (id, nombre en la app, tipo)
MODELOS = {
    "persistencia (referencia)": ("persistencia", "Persistencia", "referencia"),
    "clase mayoritaria (referencia)": ("mayoritaria", "Clase mayoritaria", "referencia"),
    "regresion logistica": ("logistica", "Regresión logística", "silabo"),
    "arbol de decision": ("arbol", "Árbol de decisión", "silabo"),
    "random forest": ("random_forest", "Random Forest", "extension"),
}
METRICAS = {
    "Exactitud": "exactitud", "Error": "error", "Exactitud balanceada": "exactitudBalanceada",
    "Precisión": "precision", "Recall": "recall", "F1": "f1", "ROC-AUC": "rocAuc", "Log-loss": "logLoss",
}


def sin_tildes(texto: str) -> str:
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c)).lower().strip()


def mes_texto(anio: int, mes: int) -> str:
    return f"{anio}-{mes:02d}"


def siguiente(anio: int, mes: int) -> tuple[int, int]:
    return (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def curva_roc(reales: list[int], probabilidades: list[float]) -> tuple[list[list[float]], float]:
    """Puntos (FPR, TPR) para cada umbral distinto y el área bajo la curva (trapecios)."""
    positivos = sum(reales)
    negativos = len(reales) - positivos
    puntos = [[0.0, 0.0]]
    for corte in sorted(set(probabilidades), reverse=True):
        vp = sum(1 for r, p in zip(reales, probabilidades, strict=True) if p >= corte and r == 1)
        fp = sum(1 for r, p in zip(reales, probabilidades, strict=True) if p >= corte and r == 0)
        puntos.append([round(fp / negativos, 4), round(vp / positivos, 4)])
    area = sum((x2 - x1) * (y1 + y2) / 2 for (x1, y1), (x2, y2) in pairwise(puntos))
    return puntos, area


def main() -> None:
    crudo = ENTRADA.read_bytes()
    datos = json.loads(crudo)

    with ESTACIONES.open(encoding="utf-8") as f:
        estaciones = [
            {"codigo": r["codigo"], "nombre": r["nombre"], "provincia": r["provincia"], "distrito": r["distrito"],
             "lat": float(r["latitud"]), "lon": float(r["longitud"]), "altitud": int(r["altitud_m"]), "activa": True}
            for r in csv.DictReader(f)
        ]
    codigos = {e["codigo"] for e in estaciones}
    if codigos != {e["codigo"] for e in datos["estaciones"]}:
        raise SystemExit("Las estaciones del JSON no coinciden con db/seed/estaciones.csv")

    # Modelos y métricas por conjunto
    modelos: dict[str, dict] = {}
    for fila in datos["metricas"]:
        clave = sin_tildes(fila["Modelo"])
        if clave not in MODELOS:
            raise SystemExit(f"Modelo desconocido en el JSON: {fila['Modelo']}")
        ident, nombre, tipo = MODELOS[clave]
        modelo = modelos.setdefault(ident, {"id": ident, "nombre": nombre, "tipo": tipo, "metricas": {}})
        conjunto = sin_tildes(fila["Conjunto"])
        modelo["metricas"][conjunto] = {METRICAS[k]: v for k, v in fila.items() if k in METRICAS and v is not None}
    final = MODELOS[sin_tildes(datos["modelo_final"])][0]

    # Predicciones del modelo final: mes t → mes objetivo t+1
    filas = sorted(datos["predicciones"], key=lambda p: (p["codigo"], p["anio"], p["mes"]))
    spi_por_mes = {(p["codigo"], p["anio"], p["mes"]): p["spi3"] for p in filas}
    incoherentes = 0
    predicciones = []
    for p in filas:
        anio, mes = siguiente(p["anio"], p["mes"])
        spi_siguiente = spi_por_mes.get((p["codigo"], anio, mes))
        if spi_siguiente is not None and (spi_siguiente <= -1) != bool(p["clase_real"]):
            incoherentes += 1
        predicciones.append({
            "codigo": p["codigo"], "mesObjetivo": mes_texto(anio, mes), "probabilidad": p["prob_sequia"],
            "observado": bool(p["clase_real"]), "spi3": round(p["spi3"], 3),
            "conjunto": sin_tildes(p["conjunto"]),
        })
    if incoherentes:
        raise SystemExit(f"S-13 no se cumple: {incoherentes} filas con clase_real ≠ (SPI-3 de t+1 ≤ −1)")
    for p in datos["pronostico_ene2026"]:
        predicciones.append({
            "codigo": p["codigo"], "mesObjetivo": mes_texto(p["anio"], p["mes"]), "probabilidad": p["prob_sequia"],
            "observado": None, "spi3": round(p["spi3"], 3), "conjunto": "pronostico",
        })

    # Curva ROC del modelo final en prueba (comprobación contra el ROC-AUC del notebook)
    prueba = [p for p in predicciones if p["conjunto"] == "prueba"]
    roc, area = curva_roc([int(p["observado"]) for p in prueba], [p["probabilidad"] for p in prueba])
    esperado = modelos[final]["metricas"]["prueba"]["rocAuc"]
    if abs(area - esperado) > 0.01:
        raise SystemExit(f"ROC-AUC recalculado {area:.4f} no coincide con el del notebook {esperado}")

    m = datos["matriz_confusion_prueba"]
    salida = {
        "esDemo": False,
        "origen": {"archivo": ENTRADA.name, "sha256": hashlib.sha256(crudo).hexdigest(),
                   "convertidoEl": date.today().isoformat()},
        "proyecto": datos["proyecto"],
        "fuente": datos["fuente"],
        "objetivo": datos["objetivo"],
        "modeloFinal": final,
        "umbral": datos["umbral"],
        "umbralMedio": UMBRAL_MEDIO,
        "variables": datos["variables"],
        "division": datos["division"],
        "estaciones": estaciones,
        "modelos": list(modelos.values()),
        "matrizPrueba": [m["VN"], m["FP"], m["FN"], m["VP"]],
        "rocPrueba": roc,
        "predicciones": predicciones,
    }
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{SALIDA.relative_to(RAIZ)}: {len(modelos)} modelos, {len(predicciones)} predicciones, "
          f"ROC-AUC final {area:.4f} (notebook {esperado}), {SALIDA.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
