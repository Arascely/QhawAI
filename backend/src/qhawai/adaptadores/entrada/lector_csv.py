"""Lector del CSV diario de SENAMHI (formato PROVISIONAL, supuesto S-3; specs/03 §4).

Es un adaptador de entrada: si el formato real difiere, solo cambia este archivo.
Acepta `fecha` (YYYY-MM-DD) o `anio,mes,dia`; separador `,` o `;`; UTF-8 con o sin BOM.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from datetime import date

from qhawai_features.agregacion import MARCAS_NULO_POR_DEFECTO, normalizar_valor

from qhawai.aplicacion.puertos_datos import DiaMedido, FilaCSV, LecturaCSV
from qhawai.dominio.errores import ErrorValidacion

PRECIP_MAX_DIARIA_MM = 500.0
TEMP_MIN, TEMP_MAX = -30.0, 45.0


# Alias de columnas: formato QhawAI y formato del archivo SENAMHI del equipo
# (CODIGO, NOMBRE, AÑO, MES, DIA, TMAX, TMIN, HR_M, PP).
ALIAS = {
    "codigo": "estacion_codigo",
    "pp": "precipitacion_mm",
    "tmax": "temp_max_c",
    "tmin": "temp_min_c",
    "ano": "anio",
    "year": "anio",
}


def _normalizar_cabecera(nombre: str) -> str:
    limpio = nombre.strip().lower().replace("ñ", "n").replace(" ", "_")
    if re.fullmatch(r"a.?o", limpio):  # "AÑO" mal codificado (A�O, A?O)
        limpio = "ano"
    return ALIAS.get(limpio, limpio)


def leer_csv(
    contenido: bytes,
    estacion_codigo: str | None,
    desde: date,
    hoy: date,
    marcas_nulo: Iterable[str] = MARCAS_NULO_POR_DEFECTO,
    menos888_como_cero: bool = False,
) -> LecturaCSV:
    """`menos888_como_cero`: el script del equipo trata -888 como 0 (traza); ver supuesto S-12."""
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ErrorValidacion("el archivo debe estar en UTF-8") from error
    if not texto.strip():
        raise ErrorValidacion("el archivo está vacío")
    try:
        dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters=",;")
    except csv.Error:
        dialecto = csv.excel
    lector = csv.DictReader(io.StringIO(texto), dialect=dialecto)
    lector.fieldnames = [_normalizar_cabecera(c) for c in (lector.fieldnames or [])]
    cabeceras = set(lector.fieldnames)
    tiene_fecha = "fecha" in cabeceras or {"anio", "mes", "dia"} <= cabeceras
    if not tiene_fecha or "precipitacion_mm" not in cabeceras:
        raise ErrorValidacion(
            "cabeceras inválidas: se requiere precipitacion_mm y fecha (o anio, mes, dia)"
        )
    if "estacion_codigo" not in cabeceras and not estacion_codigo:
        raise ErrorValidacion("falta la columna estacion_codigo o el campo estacion_codigo")

    # -888 solo puede valer 0 en la precipitación (traza); en temperatura sigue siendo nulo.
    marcas = tuple(marcas_nulo)
    resultado = LecturaCSV()
    vistas: set[tuple[str, date]] = set()
    for numero, fila in enumerate(lector, start=2):  # la cabecera es la fila 1
        resultado.filas_leidas += 1
        try:
            codigo = (fila.get("estacion_codigo") or estacion_codigo or "").strip()
            if not codigo:
                raise ValueError("falta estacion_codigo")
            if "fecha" in cabeceras and fila.get("fecha"):
                fecha = date.fromisoformat(fila["fecha"].strip())
            else:
                fecha = date(int(fila["anio"]), int(fila["mes"]), int(fila["dia"]))
            if fecha < desde:
                raise ValueError(f"fecha anterior al periodo útil ({desde})")
            if fecha > hoy:
                raise ValueError("fecha futura")
            if (codigo, fecha) in vistas:
                raise ValueError("fecha repetida en el archivo")
            crudo = (fila.get("precipitacion_mm") or "").strip()
            if menos888_como_cero and crudo in ("-888", "-888.0", "-888.00"):
                crudo = "0"
            precip = normalizar_valor(crudo, marcas)
            if precip is not None and not 0 <= precip <= PRECIP_MAX_DIARIA_MM:
                raise ValueError(f"precipitación fuera de rango: {precip}")
            tmax = normalizar_valor(fila.get("temp_max_c"), marcas)
            tmin = normalizar_valor(fila.get("temp_min_c"), marcas)
            for t in (tmax, tmin):
                if t is not None and not TEMP_MIN <= t <= TEMP_MAX:
                    raise ValueError(f"temperatura fuera de rango: {t}")
            if tmax is not None and tmin is not None and tmin > tmax:
                raise ValueError("temp_min_c mayor que temp_max_c")
        except (ValueError, TypeError, KeyError) as error:
            resultado.rechazos.append((numero, str(error)))
            continue
        vistas.add((codigo, fecha))
        resultado.valores_nulos += precip is None
        resultado.filas.append(FilaCSV(numero, codigo, fecha, DiaMedido(precip, tmax, tmin)))
    return resultado
