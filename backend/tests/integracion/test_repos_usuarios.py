"""Los repositorios SQL de M1 se comportan como los de memoria (PostgreSQL real)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from qhawai.adaptadores.salida.sql import tablas as t
from qhawai.adaptadores.salida.sql.repo_usuarios import (
    ApiKeysSQL,
    PlanActivoSQL,
    RefreshSQL,
    UsuariosSQL,
    VerificacionesSQL,
)
from qhawai.dominio.entidades import ApiKey, RefreshToken, Usuario
from qhawai.dominio.permisos import Rol
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.integracion
AHORA = datetime(2026, 4, 1, tzinfo=UTC)


def _usuario(email: str) -> Usuario:
    return Usuario(uuid.uuid4(), email, "$argon2id$x", Rol.AGRICULTOR, "N")


def test_email_citext_unico(bd_migrada):
    repo = UsuariosSQL(bd_migrada)
    repo.crear(_usuario("Mixto@Ejemplo.pe"))
    assert repo.por_email("mixto@ejemplo.pe") is not None
    with pytest.raises(IntegrityError):
        repo.crear(_usuario("MIXTO@ejemplo.pe"))


def test_verificacion_un_solo_uso(bd_migrada):
    u = UsuariosSQL(bd_migrada).crear(_usuario("v@ejemplo.pe"))
    repo = VerificacionesSQL(bd_migrada)
    repo.crear(u.id, "a" * 64, AHORA + timedelta(hours=1))
    assert repo.consumir("a" * 64, AHORA) == u.id
    assert repo.consumir("a" * 64, AHORA) is None


def test_refresh_marcar_usado_es_atomico(bd_migrada):
    u = UsuariosSQL(bd_migrada).crear(_usuario("r@ejemplo.pe"))
    repo = RefreshSQL(bd_migrada)
    familia = uuid.uuid4()
    repo.crear(RefreshToken(None, u.id, familia, "b" * 64, AHORA, AHORA + timedelta(days=1)))
    guardado = repo.por_hash("b" * 64)
    assert repo.marcar_usado(guardado.id, AHORA) is True
    assert repo.marcar_usado(guardado.id, AHORA) is False
    repo.revocar_familia(familia, AHORA)
    assert repo.por_hash("b" * 64).revocado_en is not None


def test_api_keys(bd_migrada):
    u = UsuariosSQL(bd_migrada).crear(_usuario("k@ejemplo.pe"))
    repo = ApiKeysSQL(bd_migrada)
    clave = ApiKey(uuid.uuid4(), u.id, "k", "qk_12345678", "c" * 64, AHORA)
    repo.crear(clave)
    assert repo.por_hash("c" * 64).id == clave.id
    assert repo.revocar(clave.id, u.id, AHORA) is True
    assert repo.revocar(clave.id, u.id, AHORA) is False


def test_plan_activo_con_zonas(bd_migrada):
    u = UsuariosSQL(bd_migrada).crear(_usuario("p@ejemplo.pe"))
    with bd_migrada.begin() as c:
        plan_id = c.execute(t.plan.select().where(t.plan.c.codigo == "agri_pro")).first().id
        sid = c.execute(
            t.suscripcion.insert()
            .values(
                usuario_id=u.id,
                plan_id=plan_id,
                estado="activa",
                inicio_en=AHORA,
                fin_en=AHORA + timedelta(days=30),
            )
            .returning(t.suscripcion.c.id)
        ).scalar_one()
        c.execute(t.zona_suscrita.insert().values(suscripcion_id=sid, distrito_ubigeo="050101"))
    plan = PlanActivoSQL(bd_migrada).plan_activo(u.id, AHORA + timedelta(days=1))
    assert (
        plan.codigo == "agri_pro"
        and plan.zonas == {"050101"}
        and "modelo_mejor" in plan.capacidades
    )
    assert PlanActivoSQL(bd_migrada).plan_activo(u.id, AHORA + timedelta(days=31)) is None
