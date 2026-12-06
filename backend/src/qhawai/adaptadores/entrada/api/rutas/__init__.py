"""Registro de routers por módulo."""

from __future__ import annotations

from fastapi import FastAPI


def registrar_rutas(app: FastAPI) -> None:
    from qhawai.adaptadores.entrada.api.rutas import (
        admin_datos,
        admin_modelos,
        cuenta,
        negocio,
        publicas,
    )

    app.include_router(cuenta.router)
    app.include_router(publicas.router)
    app.include_router(admin_datos.router)
    app.include_router(admin_modelos.router)
    app.include_router(negocio.router)
