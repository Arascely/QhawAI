"""Comandos operativos que dependen de los casos de uso (se completan por bloques)."""

from __future__ import annotations

import argparse
from collections.abc import Callable

COMANDOS: dict[str, Callable[[argparse.Namespace], int]] = {}


def registrar(sub: argparse._SubParsersAction) -> None:
    """Registra subcomandos adicionales. Ver bloques 4 y 6."""
