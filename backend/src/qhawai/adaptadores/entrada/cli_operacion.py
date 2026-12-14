"""Comandos operativos que dependen de los casos de uso."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path

COMANDOS: dict[str, Callable[[argparse.Namespace], int]] = {}


def _comando(nombre: str):
    def registrar(
        funcion: Callable[[argparse.Namespace], int],
    ) -> Callable[[argparse.Namespace], int]:
        COMANDOS[nombre] = funcion
        return funcion

    return registrar


def _contenedor():
    from qhawai.config import obtener_configuracion
    from qhawai.contenedor import crear_contenedor

    return crear_contenedor(obtener_configuracion())


@_comando("cargar-csv")
def cmd_cargar_csv(args: argparse.Namespace) -> int:
    """Carga un CSV diario (igual que POST /admin/datos)."""
    from qhawai.adaptadores.entrada.lector_csv import leer_csv

    c = _contenedor()
    contenido = Path(args.archivo).read_bytes()
    lectura = leer_csv(
        contenido,
        args.estacion,
        c.reglas.periodo_util_inicio,
        date.today(),
        menos888_como_cero=c.config.valor_888 == "cero",
    )
    print(
        json.dumps(
            c.cargar_datos(contenido, Path(args.archivo).name, lectura, None), ensure_ascii=False
        )
    )
    return 0


@_comando("importar-parametros-spi")
def cmd_importar_parametros(args: argparse.Namespace) -> int:
    """Carga los parámetros gamma FIJOS exportados por el notebook (spi_params.json)."""
    from qhawai.aplicacion.casos_uso.pipeline import importar_parametros_spi

    c = _contenedor()
    datos = json.loads(Path(args.archivo).read_text(encoding="utf-8"))
    print(json.dumps(importar_parametros_spi(c.repos.estaciones, c.repos.mediciones, datos)))
    return 0


@_comando("importar-historico")
def cmd_importar_historico(args: argparse.Namespace) -> int:
    """Siembra el histórico diario 1993-2025 desde el Excel de SENAMHI (origen = historico)."""
    from qhawai.adaptadores.entrada.lector_historico import leer_excel_senamhi

    c = _contenedor()
    ruta = Path(args.archivo)
    codigos = [e.codigo for e in c.repos.estaciones.listar_activas()]
    lectura = leer_excel_senamhi(ruta, codigos, args.desde, args.hasta)
    resumen = c.cargar_datos(
        ruta.read_bytes(), ruta.name, lectura, None, origen="historico", generar=False
    )
    meses = sum(
        1 for e in c.repos.estaciones.listar_activas()
        for v in c.repos.mediciones.mensual(e.id).values() if v is not None
    )  # fmt: skip
    resumen["meses_validos"] = meses  # control del notebook: 4295 en 1993-2025
    print(json.dumps(resumen, ensure_ascii=False))
    return 0


@_comando("regenerar-grilla")
def cmd_regenerar_grilla(_: argparse.Namespace) -> int:
    """Regenera la grilla de interpolación a partir de los distritos cargados en PostGIS."""
    from shapely import wkt
    from sqlalchemy import func, select

    from qhawai.adaptadores.entrada.seed import sembrar_grilla
    from qhawai.adaptadores.salida.geografia import Zona, _multi, departamento_desde_zonas
    from qhawai.adaptadores.salida.sql import tablas as t

    c = _contenedor()
    with c.motor.begin() as conn:
        filas = conn.execute(
            select(
                t.distrito.c.ubigeo,
                t.distrito.c.nombre,
                func.ST_AsText(t.distrito.c.geom).label("wkt"),
            )
        ).all()
        distritos = [Zona(f.ubigeo, f.nombre, _multi(wkt.loads(f.wkt))) for f in filas]
        n = sembrar_grilla(
            conn, departamento_desde_zonas(distritos), distritos, c.config.grilla_resolucion
        )
    print(f"{n} celdas generadas")
    return 0


@_comando("worker")
def cmd_worker(_: argparse.Namespace) -> int:
    """Ejecuta los jobs programados (vencimientos, conciliación, limpieza)."""
    from qhawai.adaptadores.entrada.worker import ejecutar_worker

    ejecutar_worker(_contenedor())
    return 0


@_comando("demo")
def cmd_demo(args: argparse.Namespace) -> int:
    """Registra y activa los modelos de ejemplo y carga datos SINTÉTICOS (solo desarrollo)."""
    from qhawai.adaptadores.entrada.datos_sinteticos import generar_csv
    from qhawai.adaptadores.entrada.lector_csv import leer_csv

    c = _contenedor()
    if not c.config.es_dev:
        print("El comando demo solo se permite con ENTORNO=dev o test")
        return 2
    import os

    for ranura, prefijo in (("estandar", "MODELO_ESTANDAR"), ("mejor", "MODELO_MEJOR")):
        version = os.environ.get(f"{prefijo}_VERSION")
        if version and c.repos.modelos.por_version(version) is None:
            c.modelos_servicio.registrar(
                version,
                os.environ[f"{prefijo}_SHA256"],
                os.environ[f"{prefijo}_METADATOS_SHA256"],
                None,
            )
        if version:
            c.modelos_servicio.activar(version, ranura, None, regenerar=False)
    codigos = [e.codigo for e in c.repos.estaciones.listar_activas()]
    contenido = generar_csv(codigos, hasta=date(args.hasta_anio, args.hasta_mes, 28))
    from qhawai.adaptadores.entrada.datos_sinteticos import parametros_sinteticos
    from qhawai.aplicacion.casos_uso.pipeline import importar_parametros_spi

    importar_parametros_spi(
        c.repos.estaciones, c.repos.mediciones, parametros_sinteticos(contenido)
    )
    lectura = leer_csv(contenido, None, c.reglas.periodo_util_inicio, date.today())
    print(
        json.dumps(
            c.cargar_datos(contenido, "demo-sintetico.csv", lectura, None), ensure_ascii=False
        )
    )
    return 0


def registrar(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("cargar-csv", help="Carga un CSV diario de SENAMHI")
    p.add_argument("archivo")
    p.add_argument("--estacion", help="Código si el CSV no trae la columna estacion_codigo")
    p = sub.add_parser("importar-parametros-spi", help="Parámetros gamma fijos del notebook")
    p.add_argument("archivo", help="ml-service/models/spi_params.json")
    p = sub.add_parser("importar-historico", help="Histórico diario SENAMHI (Excel) 1993-2025")
    p.add_argument("archivo", help="INF METEOROLOGICA DIARIA - 16209.xlsx")
    p.add_argument("--desde", type=int, default=1993)
    p.add_argument("--hasta", type=int, default=2025)
    sub.add_parser("regenerar-grilla", help="Regenera la grilla tras cargar límites oficiales")
    sub.add_parser("worker", help="Jobs programados (APScheduler)")
    p = sub.add_parser("demo", help="Modelos de ejemplo + datos sintéticos (solo dev)")
    p.add_argument("--hasta-anio", type=int, default=date.today().year)
    p.add_argument("--hasta-mes", type=int, default=max(1, date.today().month - 1))
