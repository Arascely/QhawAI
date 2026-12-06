"""Geometrías de Ayacucho: generación provisional y grilla de interpolación (M5).

- `geografia_provisional()` crea provincias por Voronoi a partir de las capitales, recortadas a un
  contorno aproximado del departamento. Es **solo para desarrollo** (no es límite oficial) y se
  reemplaza con `db/geo/cargar_limites.sh` (INEI). Se marca `provisional=true` en `fuente_geografica`.
- `generar_grilla()` sirve para ambos casos (provisional u oficial).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely import MultiPoint, MultiPolygon, Point, Polygon, box, voronoi_polygons
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

# Contorno aproximado del departamento de Ayacucho (lon, lat). PROVISIONAL.
CONTORNO_AYACUCHO_APROX: list[tuple[float, float]] = [
    (-74.40, -12.10), (-73.95, -12.15), (-73.55, -12.45), (-73.40, -12.80), (-73.55, -13.30),
    (-73.45, -13.75), (-73.35, -14.20), (-73.20, -14.70), (-72.95, -15.10), (-73.05, -15.40),
    (-73.40, -15.55), (-73.75, -15.35), (-74.10, -15.05), (-74.45, -14.80), (-74.95, -14.75),
    (-75.15, -14.40), (-75.05, -14.00), (-74.65, -13.55), (-74.75, -13.10), (-74.60, -12.60),
]  # fmt: skip

# (ubigeo provincia, nombre provincia, capital, lat, lon). Coordenadas aproximadas.
CAPITALES_PROVINCIA: list[tuple[str, str, str, float, float]] = [
    ("0501", "Huamanga", "Ayacucho", -13.16, -74.22),
    ("0502", "Cangallo", "Cangallo", -13.63, -74.14),
    ("0503", "Huanca Sancos", "Sancos", -13.92, -74.33),
    ("0504", "Huanta", "Huanta", -12.94, -74.25),
    ("0505", "La Mar", "San Miguel", -13.01, -73.98),
    ("0506", "Lucanas", "Puquio", -14.70, -74.13),
    ("0507", "Parinacochas", "Coracora", -15.02, -73.78),
    ("0508", "Páucar del Sara Sara", "Pausa", -15.28, -73.34),
    ("0509", "Sucre", "Querobamba", -14.01, -73.84),
    ("0510", "Víctor Fajardo", "Huancapi", -13.75, -74.07),
    ("0511", "Vilcas Huamán", "Vilcas Huamán", -13.65, -73.95),
]

KM_POR_GRADO = 111.32


@dataclass(frozen=True, slots=True)
class Zona:
    ubigeo: str
    nombre: str
    geom: MultiPolygon
    provincia_ubigeo: str | None = None

    @property
    def punto_interior(self) -> Point:
        return self.geom.representative_point()


@dataclass(frozen=True, slots=True)
class Celda:
    fila: int
    columna: int
    lon: float
    lat: float
    geom: Polygon
    distrito_ubigeo: str | None


def area_km2(geom: BaseGeometry) -> float:
    """Área aproximada en km² (proyección equirectangular local). Suficiente para ponderar."""
    lat_media = geom.centroid.y
    return geom.area * KM_POR_GRADO**2 * math.cos(math.radians(lat_media))


def _multi(geom: BaseGeometry) -> MultiPolygon:
    if isinstance(geom, MultiPolygon):
        return geom
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    partes = [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
    return MultiPolygon(partes)


def geografia_provisional() -> tuple[Polygon, list[Zona], list[Zona]]:
    """Devuelve (departamento, provincias, distritos). Un distrito capital por provincia."""
    departamento = Polygon(CONTORNO_AYACUCHO_APROX)
    capitales = MultiPoint([(lon, lat) for _, _, _, lat, lon in CAPITALES_PROVINCIA])
    celdas = voronoi_polygons(capitales, extend_to=departamento.buffer(1))
    provincias: list[Zona] = []
    distritos: list[Zona] = []
    for ubigeo, nombre, capital, lat, lon in CAPITALES_PROVINCIA:
        punto = Point(lon, lat)
        region = next(c for c in celdas.geoms if c.contains(punto))
        geom = _multi(region.intersection(departamento))
        provincias.append(Zona(ubigeo, nombre, geom))
        distritos.append(Zona(f"{ubigeo}01", capital, geom, provincia_ubigeo=ubigeo))
    return departamento, provincias, distritos


def generar_grilla(
    departamento: BaseGeometry, distritos: list[Zona], resolucion: float
) -> list[Celda]:
    """Celdas cuadradas de `resolucion` grados cuyo centro cae dentro del departamento."""
    min_lon, min_lat, max_lon, max_lat = departamento.bounds
    columnas = math.ceil((max_lon - min_lon) / resolucion)
    filas = math.ceil((max_lat - min_lat) / resolucion)
    celdas: list[Celda] = []
    for fila in range(filas):
        lat = max_lat - (fila + 0.5) * resolucion  # fila 0 = norte
        for columna in range(columnas):
            lon = min_lon + (columna + 0.5) * resolucion
            centro = Point(lon, lat)
            if not departamento.contains(centro):
                continue
            distrito = next((d.ubigeo for d in distritos if d.geom.contains(centro)), None)
            if distrito is None and distritos:
                # Centro justo en un borde: se asigna al distrito más cercano.
                distrito = min(distritos, key=lambda d: d.geom.distance(centro)).ubigeo
            geom = box(
                lon - resolucion / 2,
                lat - resolucion / 2,
                lon + resolucion / 2,
                lat + resolucion / 2,
            )
            celdas.append(Celda(fila, columna, round(lon, 5), round(lat, 5), geom, distrito))
    return celdas


def departamento_desde_zonas(zonas: list[Zona]) -> BaseGeometry:
    return unary_union([z.geom for z in zonas])
