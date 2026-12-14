"""RNF-05: reglas de la arquitectura hexagonal, comprobadas leyendo los imports (sin ejecutar código).

    dominio      → solo biblioteca estándar, el propio dominio y `qhawai_features.mes`
    aplicacion   → dominio + puertos; nunca adaptadores ni frameworks (los adaptadores implementan los puertos)
    shared       → no conoce al backend ni al ml-service
Se revisan también los imports dentro de funciones (los perezosos cuentan igual).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
QHAWAI = RAIZ / "backend" / "src" / "qhawai"
SHARED = RAIZ / "shared" / "qhawai_features" / "src" / "qhawai_features"

# Infraestructura: web, BD, caché, HTTP, validación, seguridad, ciencia de datos, archivos, jobs.
FRAMEWORKS = (
    "fastapi", "starlette", "uvicorn", "sqlalchemy", "alembic", "psycopg", "geoalchemy2",
    "redis", "httpx", "requests", "pydantic", "pydantic_settings", "argon2", "jwt",
    "scipy", "numpy", "pandas", "sklearn", "joblib", "openpyxl", "reportlab", "apscheduler",
)  # fmt: skip
CAPAS_EXTERNAS = ("qhawai.adaptadores", "qhawai.modulos", "qhawai.config", "qhawai.main")

REGLAS: dict[str, tuple[Path, tuple[str, ...]]] = {
    "dominio": (QHAWAI / "dominio", FRAMEWORKS + CAPAS_EXTERNAS + ("qhawai.aplicacion",)),
    "aplicacion": (QHAWAI / "aplicacion", FRAMEWORKS + CAPAS_EXTERNAS),
    "shared": (SHARED, ("qhawai", "qhawai_ml")),
}


def _modulo(archivo: Path, raiz_paquete: Path, paquete: str) -> str:
    partes = archivo.relative_to(raiz_paquete).with_suffix("").parts
    return ".".join((paquete, *[p for p in partes if p != "__init__"]))


def _imports(archivo: Path, modulo: str) -> list[tuple[int, str]]:
    """(línea, módulo importado) con los imports relativos resueltos a nombre absoluto."""
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    encontrados = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            encontrados += [(nodo.lineno, alias.name) for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom):
            if nodo.level:  # from .x import y → relativo al paquete del archivo
                # En un __init__.py, «.» es el propio paquete: se cuenta como un nivel más.
                partes = modulo.split(".") + (["__init__"] if archivo.name == "__init__.py" else [])
                base = partes[: -nodo.level]
                nombre = ".".join([*base, nodo.module] if nodo.module else base)
            else:
                nombre = nodo.module or ""
            encontrados.append((nodo.lineno, nombre))
    return encontrados


def _prohibido(nombre: str, prohibidos: tuple[str, ...]) -> bool:
    return any(nombre == p or nombre.startswith(p + ".") for p in prohibidos)


@pytest.mark.parametrize("capa", list(REGLAS))
def test_capa_sin_dependencias_prohibidas(capa):
    carpeta, prohibidos = REGLAS[capa]
    paquete = "qhawai_features" if capa == "shared" else f"qhawai.{capa}"
    archivos = sorted(carpeta.rglob("*.py"))
    assert archivos, f"no se encontraron módulos en {carpeta}"
    violaciones = [
        f"{archivo.relative_to(RAIZ)}:{linea} importa {nombre}"
        for archivo in archivos
        for linea, nombre in _imports(archivo, _modulo(archivo, carpeta, paquete))
        if _prohibido(nombre, prohibidos)
    ]
    assert not violaciones, "\n".join(violaciones)


def test_la_regla_detecta_violaciones(tmp_path):
    """Control de la propia prueba: un import prohibido (directo, perezoso o relativo) se detecta."""
    (tmp_path / "malo.py").write_text(
        "import sqlalchemy\ndef f():\n    from ..adaptadores import x\n", encoding="utf-8"
    )
    nombres = [n for _, n in _imports(tmp_path / "malo.py", "qhawai.dominio.malo")]
    assert nombres == ["sqlalchemy", "qhawai.adaptadores"]
    assert all(_prohibido(n, REGLAS["dominio"][1]) for n in nombres)
