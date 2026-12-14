"""Lector del histórico diario de SENAMHI (Exp. 2026-0016209) en Excel, para sembrar 1993-2025.

Columnas: CODIGO, NOBRE (sic), AÑO, MES, DIA, TMAX, TMIN, HR_M, PP. Reglas del notebook / Power BI:
`S/D` = nulo; en la lluvia, `-888` (traza) y negativos = 0; en temperatura y humedad, `-888` = nulo;
código con 6 dígitos; filas duplicadas → se queda la primera.
Solo se leen las estaciones registradas y los años `desde`…`hasta`.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path

from qhawai.aplicacion.puertos_datos import DiaMedido, FilaCSV, LecturaCSV


def _numero(valor: object) -> float | None:
    texto = "" if valor is None else str(valor).strip()
    if texto.upper() in ("", "S/D", "NONE"):
        return None
    return float(texto.replace(",", "."))


def _medida(valor: object) -> float | None:
    """Temperatura o humedad: la marca -888 es «traza de lluvia» y aquí no significa 0 → nulo."""
    numero = _numero(valor)
    return None if numero == -888 else numero


def leer_excel_senamhi(
    ruta: Path, codigos: Iterable[str], desde: int = 1993, hasta: int = 2025
) -> LecturaCSV:
    import openpyxl

    buscados = set(codigos)
    lectura = LecturaCSV()
    vistas: set[tuple[str, date]] = set()
    libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    try:
        filas = libro.worksheets[0].iter_rows(min_row=2, max_col=9, values_only=True)
        for numero, (codigo, _nombre, anio, mes, dia, tmax, tmin, hum, pp) in enumerate(
            filas, start=2
        ):
            if codigo is None:
                continue
            codigo = str(codigo).strip().zfill(6)
            if codigo not in buscados or not desde <= int(anio) <= hasta:
                continue
            lectura.filas_leidas += 1
            try:
                fecha = date(int(anio), int(mes), int(dia))
                lluvia = _numero(pp)
                if lluvia is not None and lluvia < 0:  # -888 (traza) y negativos → 0
                    lluvia = 0.0
                humedad = _medida(hum)
                dato = DiaMedido(
                    lluvia, _medida(tmax), _medida(tmin),
                    humedad if humedad is not None and 0 <= humedad <= 100 else None,
                )  # fmt: skip
            except (ValueError, TypeError) as error:
                lectura.rechazos.append((numero, str(error)))
                continue
            if (codigo, fecha) in vistas:
                continue
            vistas.add((codigo, fecha))
            lectura.valores_nulos += lluvia is None
            lectura.filas.append(FilaCSV(numero, codigo, fecha, dato))
    finally:
        libro.close()
    return lectura
