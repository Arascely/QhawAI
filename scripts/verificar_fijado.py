"""Falla si alguna action no está fijada por SHA o alguna imagen no está fijada por digest.

SEG-22 (actions por SHA de 40 caracteres) y SEG-23 (imágenes por @sha256:).
Uso: python scripts/verificar_fijado.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
SHA_ACTION = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
IMAGEN_LOCAL = re.compile(r"^qhawai/[\w.-]+:[\w.-]+$")  # imágenes que construye el propio compose


def _acciones(nodo: object) -> list[str]:
    if isinstance(nodo, dict):
        return [v for k, v in nodo.items() if k == "uses" and isinstance(v, str)] + [
            a for v in nodo.values() for a in _acciones(v)
        ]
    if isinstance(nodo, list):
        return [a for v in nodo for a in _acciones(v)]
    return []


def main() -> int:
    errores: list[str] = []
    for flujo in sorted((RAIZ / ".github" / "workflows").glob("*.y*ml")):
        for uses in _acciones(yaml.safe_load(flujo.read_text(encoding="utf-8"))):
            if not uses.startswith("./") and not SHA_ACTION.match(uses):
                errores.append(f"{flujo.name}: action sin SHA completo: {uses}")
    for dockerfile in RAIZ.glob("*/Dockerfile"):
        for linea in dockerfile.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:FROM|ARG PYTHON_IMAGE=)\s*(\S+)", linea)
            if m and not m.group(1).startswith("${") and m.group(1) not in ("base", "builder") and not DIGEST.search(m.group(1)):
                errores.append(f"{dockerfile.relative_to(RAIZ)}: imagen sin digest: {m.group(1)}")
    compose = yaml.safe_load((RAIZ / "docker-compose.yml").read_text(encoding="utf-8"))
    for nombre, servicio in compose.get("services", {}).items():
        imagen = servicio.get("image", "")
        if imagen and not DIGEST.search(imagen) and not IMAGEN_LOCAL.match(imagen):
            errores.append(f"docker-compose.yml: servicio {nombre} sin digest: {imagen}")
    for error in errores:
        print(f"✗ {error}")
    print("✓ Todo fijado por SHA/digest" if not errores else f"{len(errores)} problema(s)")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
