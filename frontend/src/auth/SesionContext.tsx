// Sesión de la app. En modo API usa el backend (JWT en memoria + cookie de refresh HttpOnly);
// en modo demo, la auth simulada del navegador. Las páginas solo ven esta interfaz.
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, cerrarSesion, ErrorApi, fijarToken, hayToken, iniciarSesion, renovarSesion, type Perfil } from '../backend/api'
import { MODO_API } from '../config'
import type { CodigoPlan } from './planes'
import { ErrorAuth, servicioAuthLocal, type ServicioAuth, type Usuario } from './servicioAuth'

interface ContextoSesion {
  usuario: Usuario | null
  /** true mientras se intenta recuperar la sesión al abrir la app (solo modo API). */
  cargando: boolean
  servicio: ServicioAuth
  /** `tokenHumano`: token de Turnstile (solo modo API con VITE_TURNSTILE_SITE_KEY). */
  ingresar: (correo: string, contrasena: string, recordarme: boolean, tokenHumano?: string) => Promise<void>
  /** Devuelve un mensaje para mostrar (p. ej. «revisa tu correo») o null si ya inició sesión. */
  registrar: (nombre: string, correo: string, contrasena: string, tokenHumano?: string) => Promise<string | null>
  salir: () => Promise<void>
  refrescar: () => void
  actualizarNombre: (nombre: string) => Promise<void>
}

const Contexto = createContext<ContextoSesion | null>(null)
const PLANES_VALIDOS: CodigoPlan[] = ['gratis', 'agri_basico', 'agri_pro', 'empresa']

/** El backend tiene roles owner/agricultor/empresa; la interfaz solo distingue admin y usuario. */
export function usuarioDesdePerfil(p: Perfil & { id?: string }): Usuario {
  return {
    id: p.id ?? p.email, nombre: p.nombre, correo: p.email, rol: p.rol === 'owner' ? 'admin' : 'usuario',
    // El owner tiene todos los permisos: en la interfaz equivale al plan más alto (Empresa).
    plan: p.rol === 'owner' ? 'empresa' : PLANES_VALIDOS.includes(p.plan as CodigoPlan) ? (p.plan as CodigoPlan) : 'gratis',
    activo: true, creadoEl: new Date().toISOString(),
  }
}

/** Traduce los errores de la API a mensajes para el usuario. */
export function mensajeApi(error: unknown, porDefecto: string): string {
  if (error instanceof ErrorApi) {
    if (error.estado === 401) return 'Correo o contraseña incorrectos.'
    if (error.estado === 429) return 'Demasiados intentos. Espera un momento y vuelve a intentar.'
    if (error.estado === 0 || error.estado >= 500) return 'El servidor no responde. Intenta de nuevo en unos minutos.'
    return error.message
  }
  if (error instanceof TypeError) return 'No hay conexión con el servidor de Qhawai.'
  return error instanceof Error ? error.message : porDefecto
}

function ProveedorApi({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null)
  const [cargando, setCargando] = useState(true)

  const cargarPerfil = useCallback(async () => {
    setUsuario(usuarioDesdePerfil(await api<Perfil>('/cuenta')))
  }, [])

  const renovar = useCallback(async () => {
    try {
      fijarToken((await renovarSesion()).access_token)
      await cargarPerfil()
    } catch {
      fijarToken(null)
      setUsuario(null)
    }
  }, [cargarPerfil])

  useEffect(() => {
    void renovar().finally(() => setCargando(false))
    // El access token dura 15 min: se renueva cada 12.
    const intervalo = window.setInterval(() => { if (hayToken()) void renovar() }, 12 * 60 * 1000)
    return () => window.clearInterval(intervalo)
  }, [renovar])

  const valor: ContextoSesion = {
    usuario,
    cargando,
    servicio: servicioAuthLocal,
    ingresar: async (correo, contrasena, _recordarme, tokenHumano) => {
      try {
        fijarToken((await iniciarSesion(correo.trim().toLowerCase(), contrasena, tokenHumano)).access_token)
        await cargarPerfil()
      } catch (error) {
        throw new ErrorAuth(mensajeApi(error, 'No se pudo iniciar sesión.'))
      }
    },
    registrar: async (nombre, correo, contrasena, tokenHumano) => {
      try {
        await api('/auth/registro', { method: 'POST', body: JSON.stringify({
          nombre: nombre.trim(), email: correo.trim().toLowerCase(), password: contrasena, rol: 'agricultor',
          turnstile_token: tokenHumano || undefined }) })
      } catch (error) {
        throw new ErrorAuth(mensajeApi(error, 'No se pudo crear la cuenta.'))
      }
      return 'Cuenta creada. Revisa tu correo y confirma tu dirección antes de ingresar.'
    },
    salir: async () => {
      await cerrarSesion().catch(() => undefined)
      fijarToken(null)
      setUsuario(null)
    },
    refrescar: () => void cargarPerfil(),
    actualizarNombre: async nombre => {
      setUsuario(usuarioDesdePerfil(await api<Perfil>('/cuenta', { method: 'PATCH', body: JSON.stringify({ nombre: nombre.trim() }) })))
    },
  }
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

function ProveedorLocal({ children, servicio }: { children: ReactNode; servicio: ServicioAuth }) {
  const [usuario, setUsuario] = useState<Usuario | null>(() => servicio.sesionActual())
  const valor: ContextoSesion = {
    usuario,
    cargando: false,
    servicio,
    ingresar: async (correo, contrasena, recordarme) => setUsuario(servicio.ingresar(correo, contrasena, recordarme)),
    registrar: async (nombre, correo, contrasena) => {
      servicio.registrar(nombre, correo, contrasena)
      setUsuario(servicio.ingresar(correo, contrasena, false))
      return null
    },
    salir: async () => {
      servicio.salir()
      setUsuario(null)
    },
    refrescar: () => setUsuario(servicio.sesionActual()),
    actualizarNombre: async nombre => {
      servicio.actualizarUsuario(usuario!.id, { nombre })
      setUsuario(servicio.sesionActual())
    },
  }
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function ProveedorSesion({ children, servicio = servicioAuthLocal }: { children: ReactNode; servicio?: ServicioAuth }) {
  return MODO_API ? <ProveedorApi>{children}</ProveedorApi> : <ProveedorLocal servicio={servicio}>{children}</ProveedorLocal>
}

export function useSesion(): ContextoSesion {
  const valor = useContext(Contexto)
  if (!valor) throw new Error('useSesion debe usarse dentro de ProveedorSesion')
  return valor
}
