"""Genera `frontend/src/data/ayacucho-limites.json` a partir de los límites oficiales del INEI.

Entrada (en `db/geo/fuentes/`, fuera de git; hashes en `db/geo/fuentes.sha256`):
  - Lim_Departamental.geojson: contorno del departamento de Ayacucho.
  - Lim_Distrital.geojson: distritos; las 11 provincias se obtienen uniendo sus distritos.

Salida: GeoJSON (WGS84, lon/lat) simplificado, para dibujarlo sobre el mapa Leaflet del frontend.

Uso (desde la raíz del repo):  .venv/Scripts/python scripts/generar_mapa_ayacucho.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

RAIZ = Path(__file__).resolve().parent.parent
FUENTES = RAIZ / "db" / "geo" / "fuentes"
SALIDA = RAIZ / "frontend" / "src" / "data" / "ayacucho-limites.json"

DEPARTAMENTO = "AYACUCHO"
TOLERANCIA_GRADOS = 0.002  # simplificación (~200 m): no se nota hasta zoom 11
DECIMALES = 5  # ~1 m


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
    tildes = {"HUAMAN": "Huamán", "VICTOR": "Víctor", "PAUCAR": "Páucar"}
    palabras = nombre.replace("FAFARDO", "FAJARDO").split()  # errata en algunos distritos del INEI
    return " ".join(
        tildes.get(p, p.lower() if i > 0 and p in {"DE", "DEL"} else p.capitalize()) for i, p in enumerate(palabras)
    )


def redondear(coordenadas: list) -> list:
    if isinstance(coordenadas[0], (int, float)):
        return [round(coordenadas[0], DECIMALES), round(coordenadas[1], DECIMALES)]
    return [redondear(c) for c in coordenadas]


def entidad(geom: BaseGeometry, propiedades: dict) -> dict:
    geometria = mapping(geom.simplify(TOLERANCIA_GRADOS, preserve_topology=True))
    return {"type": "Feature", "properties": propiedades,
            "geometry": {"type": geometria["type"], "coordinates": redondear(geometria["coordinates"])}}


def main() -> None:
    departamento = next(shape(f["geometry"]) for f in leer("Lim_Departamental.geojson")
                        if f["properties"]["NOMBDEP"] == DEPARTAMENTO)

    por_provincia: dict[str, list[BaseGeometry]] = {}
    for f in leer("Lim_Distrital.geojson"):
        p = f["properties"]
        if p["NOMBDEP"] == DEPARTAMENTO:
            por_provincia.setdefault(titulo(p["NOMBPROV"]), []).append(shape(f["geometry"]).buffer(0))

    entidades = [entidad(departamento, {"tipo": "departamento", "nombre": "Ayacucho"})]
    entidades += [entidad(unary_union(gs), {"tipo": "provincia", "nombre": n}) for n, gs in sorted(por_provincia.items())]
    datos = {"type": "FeatureCollection",
             "fuente": "INEI, límites departamentales y distritales (vía GEO GPS Perú)",
             "features": entidades}
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{SALIDA.relative_to(RAIZ)}: departamento + {len(por_provincia)} provincias, "
          f"{SALIDA.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
