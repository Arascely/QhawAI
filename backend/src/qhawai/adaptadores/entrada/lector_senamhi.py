"""Lector del CSV mensual que descarga el SENAMHI (una estación, un mes).

Formato (ejemplo en backend/tests/fixtures/senamhi_wayllapampa_2026-02.csv):

    Estación: WAYLLAPAMPA - Código: 000664 - Periodo: 2026-02          ← metadatos (no es dato)
    AÑO / MES / DÍA,TEMPERATURA MÁXIMA (°C),TEMPERATURA MÍNIMA (°C),HUMEDAD RELATIVA (%),PRECIPITACIÓN (mm/día)
    2026-02-01,20.3,13.0,80.4,1.3
    ...
    Fuente: SENAMHI / DRD * ...                                          ← pie (se ignora)
    Leyenda: * S/D = Sin Datos.

Reglas: `S/D` (o vacío) = nulo. `-888` es «traza» de lluvia: en la precipitación = 0 si
VALOR_888=cero (S-12), si no nulo; en temperatura y humedad no tiene sentido como 0 → siempre nulo.
Se rechaza la fila con fecha fuera del periodo, fecha repetida o valor fuera de rango.
El nombre del archivo NO se usa: el código sale de la línea de metadatos.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from qhawai_features.mes import Mes

from qhawai.aplicacion.puertos_datos import DiaMedido, FilaCSV, LecturaCSV
from qhawai.dominio.errores import ErrorValidacion

PRECIP_MAX_DIARIA_MM = 500.0
TEMP_MIN, TEMP_MAX = -30.0, 45.0
MARCAS_888 = ("-888", "-888.0", "-888.00")
_META = re.compile(
    r"Estaci[oó]n:\s*(?P<nombre>.+?)\s*-\s*C[oó]digo:\s*(?P<codigo>\d{1,6})\s*-\s*Periodo:\s*(?P<periodo>\d{4}-\d{2})",
    re.IGNORECASE,
)
_PIE = ("fuente:", "leyenda:")
# Columnas por su contenido (sin tildes, en minúsculas); el orden del archivo no importa.
_COLUMNAS = {
    "fecha": "ano / mes / dia",
    "tmax": "temperatura maxima",
    "tmin": "temperatura minima",
    "humedad": "humedad relativa",
    "pp": "precipitacion",
}


@dataclass(slots=True)
class LecturaSenamhi:
    codigo: str
    nombre: str
    periodo: Mes
    lectura: LecturaCSV
    menos888: int = 0  # celdas -888 de precipitación (traza → 0)
    # columna → celdas nulas (S/D, vacío o -888 fuera de la precipitación)
    sin_dato: dict[str, int] = field(default_factory=dict)


def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    ).lower()


def _valor(texto: str | None, menos888_como_cero: bool) -> tuple[float | None, bool]:
    """(valor, era_888). S/D o vacío → None."""
    limpio = (texto or "").strip()
    if limpio.upper() in ("", "S/D"):
        return None, False
    if limpio in MARCAS_888:
        return (0.0 if menos888_como_cero else None), True
    return float(limpio.replace(",", ".")), False


def leer_csv_senamhi(contenido: bytes, menos888_como_cero: bool = True) -> LecturaSenamhi:
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ErrorValidacion("el archivo debe estar en UTF-8") from error
    lineas = [ln for ln in texto.splitlines() if ln.strip()]
    if len(lineas) < 3:
        raise ErrorValidacion("el archivo está vacío o incompleto")
    meta = _META.search(lineas[0])
    if not meta:
        raise ErrorValidacion(
            "la primera línea debe ser «Estación: NOMBRE - Código: 000000 - Periodo: AAAA-MM»",
            tipo="csv-sin-metadatos",
        )
    try:
        periodo = Mes.parse(meta["periodo"])
    except ValueError as error:
        raise ErrorValidacion(f"periodo inválido: {meta['periodo']}") from error
    codigo = meta["codigo"].zfill(6)

    cuerpo = [ln for ln in lineas[1:] if not _sin_tildes(ln).startswith(_PIE)]
    lector = csv.reader(io.StringIO("\n".join(cuerpo)))
    cabecera = [_sin_tildes(c) for c in next(lector)]
    indices: dict[str, int] = {}
    for clave, texto_columna in _COLUMNAS.items():
        pos = next((i for i, c in enumerate(cabecera) if texto_columna in c), None)
        if pos is None and clave in ("fecha", "pp"):
            raise ErrorValidacion(f"falta la columna «{texto_columna}»", tipo="csv-cabecera")
        if pos is not None:
            indices[clave] = pos

    resultado = LecturaSenamhi(codigo, meta["nombre"].strip(), periodo, LecturaCSV())
    lectura = resultado.lectura
    vistas: set[date] = set()
    for numero, fila in enumerate(lector, start=3):  # línea 1 = metadatos, 2 = cabecera
        lectura.filas_leidas += 1

        def celda(clave: str, fila: list[str] = fila) -> str | None:
            pos = indices.get(clave)
            return fila[pos] if pos is not None and pos < len(fila) else None

        try:
            fecha = date.fromisoformat((celda("fecha") or "").strip())
            if Mes.de_fecha(fecha) != periodo:
                raise ValueError(f"la fecha {fecha} no pertenece al periodo {periodo}")
            if fecha in vistas:
                raise ValueError(f"fecha repetida: {fecha}")
            valores: dict[str, float | None] = {}
            for clave in ("pp", "tmax", "tmin", "humedad"):
                es_pp = clave == "pp"
                # -888 = traza de lluvia: solo la precipitación puede valer 0 por esta marca.
                valor, era_888 = _valor(celda(clave), menos888_como_cero and es_pp)
                if era_888 and es_pp:
                    resultado.menos888 += 1
                if valor is None and not (era_888 and es_pp):
                    resultado.sin_dato[clave] = resultado.sin_dato.get(clave, 0) + 1
                valores[clave] = valor
            pp, tmax, tmin, hum = (
                valores["pp"],
                valores["tmax"],
                valores["tmin"],
                valores["humedad"],
            )
            if pp is not None and not 0 <= pp <= PRECIP_MAX_DIARIA_MM:
                raise ValueError(f"precipitación fuera de rango: {pp}")
            for t in (tmax, tmin):
                if t is not None and not TEMP_MIN <= t <= TEMP_MAX:
                    raise ValueError(f"temperatura fuera de rango: {t}")
            if tmax is not None and tmin is not None and tmin > tmax:
                raise ValueError("la temperatura mínima es mayor que la máxima")
            if hum is not None and not 0 <= hum <= 100:
                raise ValueError(f"humedad fuera de rango: {hum}")
        except (ValueError, TypeError) as error:
            lectura.rechazos.append((numero, str(error)))
            continue
        vistas.add(fecha)
        lectura.valores_nulos += pp is None
        lectura.filas.append(FilaCSV(numero, codigo, fecha, DiaMedido(pp, tmax, tmin, hum)))
    return resultado
