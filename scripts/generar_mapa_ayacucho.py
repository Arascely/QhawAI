"""Genera `frontend/src/data/mapa-ayacucho.json` a partir de los límites oficiales del INEI.

Entrada (en `db/geo/fuentes/`, fuera de git; hashes en `db/geo/fuentes.sha256`):
  - Lim_Departamental.geojson: contorno de Ayacucho y departamentos vecinos.
  - Lim_Distrital.geojson: distritos; las provincias se obtienen uniendo sus distritos.

Salida: trazos SVG ya proyectados y simplificados (unos pocos KB en lugar de 6 MB).
Proyección equirectangular con corrección cos(latitud media): suficiente a escala departamental.

Uso (desde la raíz del repo):  .venv/Scripts/python scripts/generar_mapa_ayacucho.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

from shapely.geometry import Point, box, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

RAIZ = Path(__file__).resolve().parent.parent
FUENTES = RAIZ / "db" / "geo" / "fuentes"
SALIDA = RAIZ / "frontend" / "src" / "data" / "mapa-ayacucho.json"

DEPARTAMENTO = "AYACUCHO"
ANCHO = 600  # ancho del lienzo SVG
PROPORCION = 1.0  # ancho / alto del lienzo (Ayacucho es alargado de norte a sur)
MARGEN_GRADOS = 0.12  # aire alrededor de Ayacucho
TOLERANCIA_GRADOS = 0.004  # simplificación (~400 m), invisible a este tamaño


def verificar_hash(archivo: Path) -> None:
    """Comprueba el archivo contra `db/geo/fuentes.sha256` antes de usarlo."""
    esperados = {}
    for linea in (FUENTES.parent / "fuentes.sha256").read_text(encoding="utf-8").splitlines():
        if linea.strip():
            valor, nombre = linea.split(maxsplit=1)
            esperados[nombre.lstrip("*")] = valor
    real = hashlib.sha256(archivo.read_bytes()).hexdigest()
    if esperados.get(archivo.name) != real:
        raise SystemExit(f"SHA-256 de {archivo.name} no coincide con db/geo/fuentes.sha256")


def leer(nombre: str) -> list[dict]:
    archivo = FUENTES / nombre
    verificar_hash(archivo)
    return json.loads(archivo.read_text(encoding="utf-8"))["features"]


def titulo(nombre: str) -> str:
    """'VILCAS HUAMAN' → 'Vilcas Huamán'; 'PAUCAR DEL SARA SARA' → 'Páucar del Sara Sara'."""
    tildes = {"HUAMAN": "Huamán", "VICTOR": "Víctor", "PAUCAR": "Páucar", "APURIMAC": "Apurímac", "JUNIN": "Junín"}
    palabras = nombre.replace("FAFARDO", "FAJARDO").split()  # errata en algunos distritos del INEI
    return " ".join(
        tildes.get(p, p.lower() if i > 0 and p in {"DE", "DEL"} else p.capitalize()) for i, p in enumerate(palabras)
    )


def main() -> None:
    departamentos = {f["properties"]["NOMBDEP"]: shape(f["geometry"]) for f in leer("Lim_Departamental.geojson")}
    ayacucho = departamentos[DEPARTAMENTO]

    # Ventana visible: Ayacucho con margen, ensanchada a la proporción del lienzo.
    oeste, sur, este, norte = ayacucho.bounds
    oeste, sur, este, norte = oeste - MARGEN_GRADOS, sur - MARGEN_GRADOS, este + MARGEN_GRADOS, norte + MARGEN_GRADOS
    coseno = math.cos(math.radians((norte + sur) / 2))
    alto_grados = norte - sur
    ancho_grados = alto_grados * PROPORCION / coseno
    centro = (oeste + este) / 2
    oeste, este = centro - ancho_grados / 2, centro + ancho_grados / 2
    escala = ANCHO / (ancho_grados * coseno)  # px por grado de latitud
    alto = round(alto_grados * escala)
    ventana = box(oeste, sur, este, norte)

    def xy(lon: float, lat: float) -> tuple[float, float]:
        return round((lon - oeste) * escala * coseno, 1), round((norte - lat) * escala, 1)

    def trazo(geom: BaseGeometry) -> str:
        geom = geom.simplify(TOLERANCIA_GRADOS, preserve_topology=True)
        poligonos = getattr(geom, "geoms", [geom])
        partes = []
        for p in poligonos:
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            for anillo in [p.exterior, *p.interiors]:
                puntos = [xy(*c[:2]) for c in anillo.coords[:-1]]
                partes.append("M" + "L".join(f"{x:g} {y:g}" for x, y in puntos) + "Z")
        return "".join(partes)

    def etiqueta(geom: BaseGeometry) -> list[float]:
        return list(xy(*geom.representative_point().coords[0]))

    # Estaciones (seed) para que los nombres de provincia no queden debajo de los pines.
    with (RAIZ / "db" / "seed" / "estaciones.csv").open(encoding="utf-8") as f:
        estaciones = [(float(r["longitud"]), float(r["latitud"])) for r in csv.DictReader(f)]

    def etiqueta_libre(geom: BaseGeometry) -> list[float]:
        """Punto interior lejos del borde y de las estaciones (búsqueda en grilla de 0.02°)."""
        o, s, e, n = geom.bounds
        borde = geom.boundary
        mejor, puntaje = geom.representative_point(), -1.0
        for i in range(int((e - o) / 0.02) + 1):
            for j in range(int((n - s) / 0.02) + 1):
                p = Point(o + i * 0.02, s + j * 0.02)
                if geom.contains(p):
                    # El texto es ancho: una estación a un costado estorba menos que una encima o debajo.
                    cerca = min(math.hypot((p.x - x) * 0.35, p.y - y) for x, y in estaciones)
                    valor = min(p.distance(borde), cerca)
                    if valor > puntaje:
                        mejor, puntaje = p, valor
        return list(xy(mejor.x, mejor.y))

    # Provincias de Ayacucho: unión de sus distritos.
    por_provincia: dict[str, list[BaseGeometry]] = {}
    for f in leer("Lim_Distrital.geojson"):
        p = f["properties"]
        if p["NOMBDEP"] == DEPARTAMENTO:
            por_provincia.setdefault(p["NOMBPROV"].replace("FAFARDO", "FAJARDO"), []).append(shape(f["geometry"]).buffer(0))
    provincias = [
        {"nombre": titulo(n), "d": trazo(g), "etiqueta": etiqueta_libre(g)}
        for n, g in sorted((n, unary_union(gs)) for n, gs in por_provincia.items())
    ]

    vecinos = []
    for nombre, geom in sorted(departamentos.items()):
        recorte = geom.intersection(ventana)
        if nombre == DEPARTAMENTO or recorte.is_empty or recorte.area < 0.02:
            continue
        vecinos.append({"nombre": titulo(nombre), "d": trazo(recorte), "etiqueta": etiqueta(recorte)})

    datos = {
        "fuente": "INEI, límites departamentales y distritales (vía GEO GPS Perú)",
        "vista": {"ancho": ANCHO, "alto": alto, "oeste": round(oeste, 5), "norte": round(norte, 5),
                  "escala": round(escala, 4), "coseno": round(coseno, 6)},
        "departamento": trazo(ayacucho),
        "provincias": provincias,
        "vecinos": vecinos,
    }
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{SALIDA.relative_to(RAIZ)}: {len(provincias)} provincias, {len(vecinos)} vecinos, "
          f"{SALIDA.stat().st_size / 1024:.0f} KB, lienzo {ANCHO}×{alto}")


if __name__ == "__main__":
    main()
