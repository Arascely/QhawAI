"""Ayudantes compartidos por las pruebas unitarias y de API."""

from __future__ import annotations

import uuid

from qhawai.adaptadores.salida.transversales import RelojFijo
from qhawai.config import Configuracion
from qhawai.contenedor import Contenedor, crear_contenedor_memoria
from qhawai.dominio.entidades import PlanActivo, Usuario
from qhawai.dominio.permisos import Rol

CONTRASENA = "contraseña-segura-123"

PLANES = {
    "agri_basico": PlanActivo(
        "agri_basico",
        frozenset({"zonas_propias", "historico_completo", "alertas_sms", "alertas_whatsapp"}),
        frozenset({"050101"}),
        120,
    ),
    "agri_pro": PlanActivo(
        "agri_pro",
        frozenset(
            {
                "zonas_propias",
                "historico_completo",
                "alertas_sms",
                "alertas_whatsapp",
                "modelo_mejor",
            }
        ),
        frozenset({"050101"}),
        120,
    ),
    "empresa": PlanActivo(
        "empresa",
        frozenset(
            {"zonas_todas", "historico_completo", "modelo_mejor", "api_acceso", "reportes_pdf"}
        ),
        frozenset(),
        600,
        50000,
    ),
}


def configuracion(**extra: object) -> Configuracion:
    valores = {"entorno": "test", "jwt_secreto": "secreto-de-pruebas-" + "x" * 32, **extra}
    return Configuracion(_env_file=None, **valores)  # type: ignore[call-arg]


def contenedor_prueba(**extra: object) -> Contenedor:
    return crear_contenedor_memoria(configuracion(**extra), reloj=RelojFijo())


def crear_usuario(
    c: Contenedor,
    email: str,
    rol: Rol = Rol.AGRICULTOR,
    verificado: bool = True,
    plan: str | None = None,
    telefono: str | None = None,
) -> Usuario:
    usuario = Usuario(
        id=uuid.uuid4(),
        email=email,
        hash_password=c.auth.hasher.hash(CONTRASENA),
        rol=rol,
        nombre="Prueba",
        telefono_e164=telefono,
        email_verificado_en=c.reloj.ahora() if verificado else None,
    )
    c.auth.usuarios.crear(usuario)
    if plan:
        asignar_plan(c, usuario, plan)
    return usuario


def asignar_plan(
    c: Contenedor, usuario: Usuario, plan: str, zonas: frozenset[str] | None = None
) -> None:
    base = PLANES[plan]
    if zonas is not None:
        base = PlanActivo(
            base.codigo, base.capacidades, zonas, base.limite_rpm, base.limite_diario_api
        )
    if "planes_memoria" in c.extras:
        c.extras["planes_memoria"].asignados[usuario.id] = base


def token(c: Contenedor, usuario: Usuario) -> str:
    return c.tokens.emitir(c.auth.principal_de(usuario))[0]


def cabecera(c: Contenedor, usuario: Usuario) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(c, usuario)}"}
