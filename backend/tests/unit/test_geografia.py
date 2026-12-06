from qhawai.adaptadores.salida.geografia import (
    area_km2,
    generar_grilla,
    geografia_provisional,
)
from shapely import Point


def test_once_provincias_y_un_distrito_por_provincia():
    _, provincias, distritos = geografia_provisional()
    assert len(provincias) == 11
    assert {d.ubigeo for d in distritos} == {p.ubigeo + "01" for p in provincias}
    assert all(d.ubigeo.startswith("05") for d in distritos)


def test_provincias_cubren_el_departamento_sin_solaparse():
    departamento, provincias, _ = geografia_provisional()
    union = sum(area_km2(p.geom) for p in provincias)
    assert abs(union - area_km2(departamento)) / area_km2(departamento) < 0.01


def test_area_razonable():
    """Ayacucho mide ~43 800 km²; el contorno aproximado debe estar en ese orden."""
    departamento, _, _ = geografia_provisional()
    assert 30_000 < area_km2(departamento) < 60_000


def test_grilla_dentro_del_departamento():
    departamento, _, distritos = geografia_provisional()
    celdas = generar_grilla(departamento, distritos, 0.1)
    assert 200 < len(celdas) < 600
    assert all(departamento.covers(Point(c.lon, c.lat)) for c in celdas)
    assert all(c.distrito_ubigeo for c in celdas)
    assert len({(c.fila, c.columna) for c in celdas}) == len(celdas)


def test_estaciones_seed_caen_en_algun_distrito():
    import csv

    from qhawai.adaptadores.entrada.seed import ruta_seed

    _, _, distritos = geografia_provisional()
    with ruta_seed("estaciones.csv").open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 12
    for fila in filas:
        punto = Point(float(fila["longitud"]), float(fila["latitud"]))
        assert any(d.geom.contains(punto) for d in distritos), fila["nombre"]
