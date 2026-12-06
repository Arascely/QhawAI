"""Seed idempotente: planes, geografía (provisional si no hay oficial), estaciones y owner.

Se ejecuta con `qhawai seed` (el servicio `migrador` de docker compose lo llama tras migrar).
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
from pathlib import Path

from sqlalchemy import Connection, func, select, text
from sqlalchemy.dialects.postgresql import insert

from qhawai.adaptadores.salida.geografia import (
    CONTORNO_AYACUCHO_APROX,
    Zona,
    area_km2,
    generar_grilla,
    geografia_provisional,
)
from qhawai.adaptadores.salida.sql import tablas as t

log = logging.getLogger(__name__)

RAIZ_SEED = Path(__file__).resolve().parents[5] / "db" / "seed"


def ruta_seed(nombre: str) -> Path:
    """Busca db/seed tanto en el repo como en la imagen Docker (/app/db/seed)."""
    for base in (RAIZ_SEED, Path("/app/db/seed")):
        if (base / nombre).exists():
            return base / nombre
    raise FileNotFoundError(nombre)


def sembrar_planes(conn: Connection, ruta: Path) -> int:
    planes = json.loads(ruta.read_text(encoding="utf-8"))
    for p in planes:
        stmt = insert(t.plan).values(**p)
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["codigo"], set_={k: stmt.excluded[k] for k in p if k != "codigo"}
            )
        )
    return len(planes)


def _wkt(geom) -> object:
    return func.ST_GeomFromText(geom.wkt, 4326)


def _insertar_zona(conn: Connection, tabla, zona: Zona) -> None:
    valores = {
        "ubigeo": zona.ubigeo,
        "nombre": zona.nombre,
        "geom": _wkt(zona.geom),
        "geom_simplificada": func.ST_Multi(
            func.ST_SimplifyPreserveTopology(_wkt(zona.geom), 0.001)
        ),
        "punto_interior": _wkt(zona.punto_interior),
        "area_km2": round(area_km2(zona.geom), 2),
    }
    if zona.provincia_ubigeo:
        valores["provincia_ubigeo"] = zona.provincia_ubigeo
    conn.execute(insert(tabla).values(**valores).on_conflict_do_nothing())


def sembrar_geografia_provisional(conn: Connection, resolucion: float) -> bool:
    """Carga geografía provisional solo si la tabla `distrito` está vacía. Devuelve si cargó."""
    if conn.execute(select(func.count()).select_from(t.distrito)).scalar_one() > 0:
        return False
    departamento, provincias, distritos = geografia_provisional()
    for zona in provincias:
        _insertar_zona(conn, t.provincia, zona)
    for zona in distritos:
        _insertar_zona(conn, t.distrito, zona)
    sembrar_grilla(conn, departamento, distritos, resolucion)
    conn.execute(
        insert(t.fuente_geografica).values(
            nombre="PROVISIONAL — Voronoi de capitales sobre contorno aproximado",
            sha256=hashlib.sha256(str(CONTORNO_AYACUCHO_APROX).encode()).hexdigest(),
            licencia="Generado por QhawAI; no es límite oficial",
            crs_origen="EPSG:4326",
            provisional=True,
        )
    )
    log.warning("Geografía PROVISIONAL cargada. Reemplázala con db/geo/cargar_limites.sh (INEI).")
    return True


def sembrar_grilla(conn: Connection, departamento, distritos: list[Zona], resolucion: float) -> int:
    conn.execute(t.celda_grilla.delete())
    celdas = generar_grilla(departamento, distritos, resolucion)
    for i, c in enumerate(celdas, start=1):
        conn.execute(
            insert(t.celda_grilla).values(
                id=i,
                fila=c.fila,
                columna=c.columna,
                lon=c.lon,
                lat=c.lat,
                geom=_wkt(c.geom),
                distrito_ubigeo=c.distrito_ubigeo,
                resolucion=resolucion,
            )
        )
    return len(celdas)


def sembrar_estaciones(conn: Connection, ruta: Path) -> int:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    for f in filas:
        valores = {
            "codigo": f["codigo"].strip(),
            "nombre": f["nombre"].strip(),
            "provincia": f["provincia"].strip(),
            "distrito": f["distrito"].strip(),
            "latitud": float(f["latitud"]),
            "longitud": float(f["longitud"]),
            "altitud_m": float(f["altitud_m"]),
        }
        stmt = insert(t.estacion).values(**valores)
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["codigo"],
                set_={k: stmt.excluded[k] for k in valores if k != "codigo"},
            )
        )
    # Distrito que contiene a cada estación (para zonas y alertas).
    conn.execute(
        text(
            """
            UPDATE estacion e SET distrito_ubigeo = d.ubigeo
            FROM distrito d
            WHERE ST_Contains(d.geom, ST_SetSRID(ST_MakePoint(e.longitud, e.latitud), 4326))
            """
        )
    )
    return len(filas)


def ejecutar_seed(conn: Connection, resolucion: float) -> dict[str, object]:
    resumen: dict[str, object] = {}
    resumen["planes"] = sembrar_planes(conn, ruta_seed("planes.json"))
    resumen["geografia_provisional"] = sembrar_geografia_provisional(conn, resolucion)
    resumen["estaciones"] = sembrar_estaciones(conn, ruta_seed("estaciones.csv"))
    return resumen
