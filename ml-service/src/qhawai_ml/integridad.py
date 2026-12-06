"""Verificación de integridad y rutas seguras (SEG-01…SEG-03).

Nunca se deserializa un archivo cuyo SHA-256 no coincida con el registrado: `joblib.load`
puede ejecutar código arbitrario si el pickle fue manipulado.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from pathlib import Path

from qhawai_ml.errores import HashNoCoincide, ModeloNoEncontrado

PATRON_VERSION = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
PATRON_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def sha256_archivo(ruta: Path, bloque: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as archivo:
        while trozo := archivo.read(bloque):
            h.update(trozo)
    return h.hexdigest()


def ruta_segura(directorio: Path, version: str, extension: str) -> Path:
    """Ruta `directorio/version.extension` garantizando que no escapa del directorio."""
    if not PATRON_VERSION.fullmatch(version) or version in {".", ".."}:
        raise ModeloNoEncontrado(f"nombre de versión inválido: {version!r}")
    base = directorio.resolve()
    ruta = directorio / f"{version}{extension}"
    if ruta.is_symlink():
        raise ModeloNoEncontrado("no se aceptan enlaces simbólicos")
    resuelta = ruta.resolve()
    if resuelta.parent != base:
        raise ModeloNoEncontrado("la ruta sale del directorio de modelos")
    if not resuelta.is_file():
        raise ModeloNoEncontrado(f"no existe {ruta.name}")
    return resuelta


def verificar_hash(ruta: Path, esperado: str) -> str:
    esperado = (esperado or "").strip().lower()
    if not PATRON_SHA256.fullmatch(esperado):
        raise HashNoCoincide(f"hash esperado inválido para {ruta.name}")
    real = sha256_archivo(ruta)
    if not hmac.compare_digest(real, esperado):
        raise HashNoCoincide(f"el SHA-256 de {ruta.name} no coincide con el registrado")
    return real
