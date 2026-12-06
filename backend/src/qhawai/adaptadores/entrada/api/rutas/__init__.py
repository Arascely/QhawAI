"""Registro de routers por módulo."""

from __future__ import annotations

from fastapi import FastAPI


def registrar_rutas(app: FastAPI) -> None:
    from qhawai.adaptadores.entrada.api.rutas import cuenta

    app.include_router(cuenta.router)
