"""CLI `qhawai`: tareas operativas (seed, owner, carga de CSV, worker, demo)."""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select

from qhawai.config import obtener_configuracion

log = logging.getLogger("qhawai.cli")


def _motor():
    from qhawai.adaptadores.salida.sql.conexion import crear_motor

    return crear_motor(obtener_configuracion().database_url)


def cmd_seed(_: argparse.Namespace) -> int:
    from qhawai.adaptadores.entrada.seed import ejecutar_seed

    config = obtener_configuracion()
    with _motor().begin() as conn:
        resumen = ejecutar_seed(conn, config.grilla_resolucion)
    print(json.dumps(resumen, ensure_ascii=False))
    if config.admin_email and config.admin_password:
        return cmd_crear_owner(argparse.Namespace(email=None, solo_si_falta=True))
    return 0


def cmd_crear_owner(args: argparse.Namespace) -> int:
    """Crea (o actualiza la contraseña de) el owner. Única vía para crear owners (RF-36)."""
    from sqlalchemy.dialects.postgresql import insert

    from qhawai.adaptadores.salida.seguridad import Argon2Hasher
    from qhawai.adaptadores.salida.sql import tablas as t
    from qhawai.dominio.politicas import validar_contrasena

    config = obtener_configuracion()
    email = (args.email or config.admin_email or "").strip().lower()
    contrasena = config.admin_password or ""
    if not email:
        print("Falta el email (ADMIN_EMAIL o --email)", file=sys.stderr)
        return 2
    if not contrasena and sys.stdin.isatty():
        contrasena = getpass.getpass("Contraseña del owner: ")
    validar_contrasena(contrasena, email)
    with _motor().begin() as conn:
        existe = conn.execute(select(t.usuario.c.id).where(t.usuario.c.email == email)).first()
        if existe and getattr(args, "solo_si_falta", False):
            print(f"Owner {email} ya existe")
            return 0
        stmt = insert(t.usuario).values(
            email=email,
            hash_password=Argon2Hasher().hash(contrasena),
            rol="owner",
            nombre="Owner",
            email_verificado_en=datetime.now(UTC),
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["email"],
                set_={"hash_password": stmt.excluded.hash_password, "rol": "owner", "activo": True},
            )
        )
    print(f"Owner {email} listo")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="qhawai", description="Tareas operativas de QhawAI")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("seed", help="Planes, geografía provisional, estaciones y owner (idempotente)")

    p_owner = sub.add_parser("crear-owner", help="Crea el owner desde ADMIN_EMAIL/ADMIN_PASSWORD")
    p_owner.add_argument("--email")

    from qhawai.adaptadores.entrada import cli_operacion

    cli_operacion.registrar(sub)

    args = parser.parse_args(argv)
    comandos = {"seed": cmd_seed, "crear-owner": cmd_crear_owner, **cli_operacion.COMANDOS}
    return comandos[args.comando](args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
