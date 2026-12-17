"""Casos de uso de cuenta y sesión (M1: CU-10…CU-14)."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from qhawai.aplicacion.puertos import (
    ApiKeyRepository,
    GeneradorSecretos,
    HasherPort,
    LimitadorPort,
    Mensaje,
    NotificacionPort,
    PlanActivoRepository,
    RefreshTokenRepository,
    RelojPort,
    ServicioTokens,
    UsuarioRepository,
    VerificacionRepository,
    VerificadorHumanoPort,
)
from qhawai.dominio.entidades import PLAN_GRATIS, ApiKey, PlanActivo, RefreshToken, Usuario
from qhawai.dominio.errores import (
    Conflicto,
    DemasiadasSolicitudes,
    ErrorValidacion,
    NoAutenticado,
    NoEncontrado,
    Prohibido,
)
from qhawai.dominio.permisos import Principal, Rol, Scope, resolver_permisos
from qhawai.dominio.politicas import validar_contrasena

MAX_API_KEYS = 5


def _sha256(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Sesion:
    access_token: str
    expira_en_s: int
    scope: str
    refresh_token: str
    principal: Principal


@dataclass(frozen=True, slots=True)
class LimitesAuth:
    login_intentos: int = 5
    login_periodo_s: int = 900
    registro_por_ip: int = 5
    registro_periodo_s: int = 3600
    reenvio_por_email: int = 3
    reenvio_periodo_s: int = 3600


@dataclass
class ServicioAuth:
    usuarios: UsuarioRepository
    verificaciones: VerificacionRepository
    refresh: RefreshTokenRepository
    api_keys: ApiKeyRepository
    planes: PlanActivoRepository
    hasher: HasherPort
    tokens: ServicioTokens
    secretos: GeneradorSecretos
    notificador: NotificacionPort
    reloj: RelojPort
    limitador: LimitadorPort
    url_frontend: str
    refresh_dias: int = 30
    limites: LimitesAuth = LimitesAuth()
    # None = sin desafío anti-bots (TURNSTILE_SECRETO vacío, pruebas).
    humano: VerificadorHumanoPort | None = None

    def _comprobar_humano(self, token: str | None, ip: str) -> None:
        if self.humano is None:
            return
        if not token or not self.humano.verificar(token, ip):
            raise ErrorValidacion(
                "no se pudo comprobar que eres una persona; completa la verificación e intenta de nuevo"
            )

    # ── Registro y verificación ──
    def registrar(
        self,
        email: str,
        contrasena: str,
        nombre: str,
        rol: str,
        ip: str,
        token_humano: str | None = None,
    ) -> None:
        """Siempre termina igual, exista o no el email (no permite enumerar usuarios)."""
        self._limitar(
            f"registro:{ip}", self.limites.registro_por_ip, self.limites.registro_periodo_s
        )
        self._comprobar_humano(token_humano, ip)
        email = email.strip().lower()
        try:
            rol_enum = Rol(rol)
        except ValueError as error:
            raise ErrorValidacion("rol inválido") from error
        if rol_enum is Rol.OWNER:
            raise ErrorValidacion("no se puede registrar un owner")
        validar_contrasena(contrasena, email)
        if self.usuarios.por_email(email):
            self.notificador.enviar(Mensaje("email", email, "ya_tienes_cuenta"))
            return
        usuario = self.usuarios.crear(
            Usuario(
                id=uuid.uuid4(),
                email=email,
                hash_password=self.hasher.hash(contrasena),
                rol=rol_enum,
                nombre=nombre.strip(),
                creado_en=self.reloj.ahora(),
            )
        )
        self._enviar_verificacion(usuario)

    def reenviar_verificacion(self, email: str) -> None:
        email = email.strip().lower()
        self._limitar(
            f"reenvio:{_sha256(email)}",
            self.limites.reenvio_por_email,
            self.limites.reenvio_periodo_s,
        )
        usuario = self.usuarios.por_email(email)
        if usuario and not usuario.email_verificado:
            self._enviar_verificacion(usuario)

    def verificar_email(self, token: str) -> None:
        usuario_id = self.verificaciones.consumir(_sha256(token), self.reloj.ahora())
        if usuario_id is None:
            raise ErrorValidacion("token de verificación inválido o vencido")
        usuario = self.usuarios.por_id(usuario_id)
        if usuario and not usuario.email_verificado:
            usuario.email_verificado_en = self.reloj.ahora()
            self.usuarios.actualizar(usuario)

    def _enviar_verificacion(self, usuario: Usuario) -> None:
        token = self.secretos.token()
        self.verificaciones.crear(
            usuario.id, _sha256(token), self.reloj.ahora() + timedelta(hours=24)
        )
        self.notificador.enviar(
            Mensaje(
                "email",
                usuario.email,
                "verificar_email",
                {"enlace": f"{self.url_frontend}/verificar?token={token}", "token": token},
            )
        )

    # ── Sesión ──
    def iniciar_sesion(
        self, email: str, contrasena: str, ip: str, token_humano: str | None = None
    ) -> Sesion:
        email = email.strip().lower()
        clave = f"login:{_sha256(ip + '|' + email)}"
        limite = self.limitador.consumir(
            clave, self.limites.login_intentos, self.limites.login_periodo_s
        )
        if not limite.permitido:
            raise DemasiadasSolicitudes(
                "demasiados intentos de inicio de sesión", limite.reinicio_s
            )
        # Antes de tocar la contraseña: un bot no llega a gastar CPU en Argon2.
        self._comprobar_humano(token_humano, ip)
        usuario = self.usuarios.por_email(email)
        # Se verifica siempre (con hash ficticio si no existe) para igualar tiempos (SEG-17).
        valido = self.hasher.verificar(usuario.hash_password if usuario else None, contrasena)
        if not usuario or not valido or not usuario.activo:
            raise NoAutenticado("credenciales inválidas")
        if self.hasher.necesita_rehash(usuario.hash_password):
            usuario.hash_password = self.hasher.hash(contrasena)
            self.usuarios.actualizar(usuario)
        self.usuarios.registrar_login(usuario.id, self.reloj.ahora())
        return self._emitir_sesion(usuario, familia_id=uuid.uuid4())

    def renovar(self, refresh_token: str | None) -> Sesion:
        if not refresh_token:
            raise NoAutenticado("falta el refresh token")
        ahora = self.reloj.ahora()
        guardado = self.refresh.por_hash(_sha256(refresh_token))
        if guardado is None or guardado.revocado_en is not None or ahora >= guardado.expira_en:
            raise NoAutenticado("refresh token inválido")
        if guardado.usado_en is not None or not self.refresh.marcar_usado(guardado.id or 0, ahora):
            # Reuso de un token ya rotado: posible robo → se revoca toda la familia (SEG-16).
            self.refresh.revocar_familia(guardado.familia_id, ahora)
            raise NoAutenticado("refresh token reutilizado; sesión revocada")
        usuario = self.usuarios.por_id(guardado.usuario_id)
        if usuario is None or not usuario.activo:
            raise NoAutenticado("usuario inactivo")
        return self._emitir_sesion(usuario, familia_id=guardado.familia_id)

    def cerrar_sesion(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        guardado = self.refresh.por_hash(_sha256(refresh_token))
        if guardado:
            self.refresh.revocar_familia(guardado.familia_id, self.reloj.ahora())

    def principal_de(self, usuario: Usuario, via_api_key: bool = False) -> Principal:
        plan = self.planes.plan_activo(usuario.id, self.reloj.ahora()) or PLAN_GRATIS
        permisos = resolver_permisos(
            usuario.rol, usuario.email_verificado, plan.capacidades, plan.zonas
        )
        return Principal(
            usuario_id=usuario.id,
            rol=usuario.rol,
            scopes=permisos.scopes,
            plan="owner" if usuario.rol is Rol.OWNER else plan.codigo,
            zonas=permisos.zonas,
            via_api_key=via_api_key,
        )

    def _emitir_sesion(self, usuario: Usuario, familia_id: uuid.UUID) -> Sesion:
        principal = self.principal_de(usuario)
        access, segundos = self.tokens.emitir(principal)
        refresh = self.secretos.token()
        ahora = self.reloj.ahora()
        self.refresh.crear(
            RefreshToken(
                id=None,
                usuario_id=usuario.id,
                familia_id=familia_id,
                sha256_token=_sha256(refresh),
                emitido_en=ahora,
                expira_en=ahora + timedelta(days=self.refresh_dias),
            )
        )
        return Sesion(access, segundos, " ".join(sorted(principal.scopes)), refresh, principal)

    # ── Perfil ──
    def perfil(self, usuario_id: uuid.UUID) -> tuple[Usuario, Principal]:
        usuario = self._usuario(usuario_id)
        return usuario, self.principal_de(usuario)

    def actualizar_perfil(
        self,
        usuario_id: uuid.UUID,
        nombre: str | None = None,
        telefono: str | None = None,
        canal_alertas: str | None = None,
        borrar_telefono: bool = False,
    ) -> Usuario:
        usuario = self._usuario(usuario_id)
        if nombre is not None:
            usuario.nombre = nombre.strip()
        if telefono is not None or borrar_telefono:
            usuario.telefono_e164 = telefono
        if canal_alertas is not None:
            if canal_alertas not in ("sms", "whatsapp"):
                raise ErrorValidacion("canal de alertas inválido")
            usuario.canal_alertas = canal_alertas
        self.usuarios.actualizar(usuario)
        return usuario

    # ── API keys (Empresa) ──
    def crear_api_key(
        self, principal: Principal, nombre: str, expira_en: datetime | None = None
    ) -> tuple[ApiKey, str]:
        if not principal.tiene(Scope.API):
            raise Prohibido("tu plan no incluye acceso por API")
        ahora = self.reloj.ahora()
        activas = [k for k in self.api_keys.listar(principal.usuario_id) if k.activa(ahora)]
        if len(activas) >= MAX_API_KEYS:
            raise Conflicto(f"máximo {MAX_API_KEYS} API keys activas")
        clave = self.secretos.api_key()
        registro = ApiKey(
            id=uuid.uuid4(),
            usuario_id=principal.usuario_id,
            nombre=nombre.strip(),
            prefijo=clave[:11],
            sha256_clave=_sha256(clave),
            creada_en=ahora,
            expira_en=expira_en,
        )
        self.api_keys.crear(registro)
        return registro, clave

    def listar_api_keys(self, principal: Principal) -> list[ApiKey]:
        return self.api_keys.listar(principal.usuario_id)

    def revocar_api_key(self, principal: Principal, clave_id: uuid.UUID) -> None:
        if not self.api_keys.revocar(clave_id, principal.usuario_id, self.reloj.ahora()):
            raise NoEncontrado("API key inexistente")

    def autenticar_api_key(self, clave: str) -> Principal:
        ahora = self.reloj.ahora()
        registro = self.api_keys.por_hash(_sha256(clave))
        if registro is None or not registro.activa(ahora):
            raise NoAutenticado("API key inválida")
        usuario = self._usuario(registro.usuario_id)
        principal = self.principal_de(usuario, via_api_key=True)
        if not principal.tiene(Scope.API):
            raise Prohibido("plan-inactivo: la API key requiere el plan Empresa activo")
        self.api_keys.marcar_uso(registro.id, ahora)
        return replace(principal, scopes=principal.scopes - {str(Scope.API)})

    def plan_de(self, usuario_id: uuid.UUID) -> PlanActivo:
        return self.planes.plan_activo(usuario_id, self.reloj.ahora()) or PLAN_GRATIS

    # ── Auxiliares ──
    def _usuario(self, usuario_id: uuid.UUID) -> Usuario:
        usuario = self.usuarios.por_id(usuario_id)
        if usuario is None:
            raise NoEncontrado("usuario inexistente")
        return usuario

    def _limitar(self, clave: str, limite: int, periodo_s: int) -> None:
        resultado = self.limitador.consumir(clave, limite, periodo_s)
        if not resultado.permitido:
            raise DemasiadasSolicitudes("demasiadas solicitudes", resultado.reinicio_s)
