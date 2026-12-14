// Autenticación SIMULADA en el navegador (localStorage), solo para el modo demo (VITE_MODO=demo).
// En modo API la sesión la maneja el backend (ver auth/SesionContext.tsx).
// Todo el resto de la app usa solo la interfaz `ServicioAuth`: para pasar al backend real
// (que ya tiene JWT y roles) basta con escribir otra implementación de esta interfaz.

import type { Rol } from '../data/tipos'
import type { CodigoPlan } from './planes'
import { sha256 } from './sha256'
import { usuariosPrueba } from './usuariosPrueba'

export interface Usuario {
  id: string
  nombre: string
  correo: string
  rol: Rol
  plan: CodigoPlan
  activo: boolean
  creadoEl: string
}

export interface ServicioAuth {
  sesionActual(): Usuario | null
  ingresar(correo: string, contrasena: string, recordarme: boolean): Usuario
  registrar(nombre: string, correo: string, contrasena: string): Usuario
  salir(): void
  listarUsuarios(): Usuario[]
  actualizarUsuario(id: string, cambios: Partial<Pick<Usuario, 'nombre' | 'rol' | 'plan' | 'activo'>>): Usuario
  cambiarContrasena(id: string, actual: string, nueva: string): void
  restablecerContrasena(id: string): string
  eliminarUsuario(id: string): void
}

export class ErrorAuth extends Error {}

/** true en modo demo (sin backend): la sesión es local y se muestran las cuentas de prueba. */
export const AUTH_SIMULADA = import.meta.env.VITE_MODO === 'demo'

interface UsuarioGuardado extends Usuario {
  sal: string
  hash: string
}

const CLAVE_USUARIOS = 'qhawai.usuarios'
const CLAVE_SESION = 'qhawai.sesion'
const CLAVE_SEMILLA = 'qhawai.semilla'
const VERSION_SEMILLA = '2' // súbela al cambiar usuariosPrueba.ts
const HORAS_SESION = 12

export const normalizarCorreo = (correo: string) => correo.trim().toLowerCase()
const nuevaSal = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
const hashContrasena = (sal: string, contrasena: string) => sha256(`${sal}:${contrasena}`)

/** Reglas de contraseña compartidas por registro, perfil y administración. */
export function validarContrasena(contrasena: string, minimo = 8): string | null {
  if (contrasena.length < minimo) return `La contraseña debe tener al menos ${minimo} caracteres.`
  if (!/[A-Za-zÁÉÍÓÚáéíóúñÑ]/.test(contrasena) || !/\d/.test(contrasena)) return 'La contraseña debe combinar letras y números.'
  return null
}

function leerUsuarios(): UsuarioGuardado[] {
  const guardados = localStorage.getItem(CLAVE_USUARIOS)
  if (guardados && localStorage.getItem(CLAVE_SEMILLA) === VERSION_SEMILLA) return JSON.parse(guardados)
  // Primera visita, o datos de una versión anterior: se agregan las cuentas de prueba que falten
  // y las cuentas creadas antes de existir los planes reciben uno (el de prueba o «Gratis»).
  const previos: UsuarioGuardado[] = guardados ? JSON.parse(guardados) : []
  const usuarios = previos.map(u => ({ ...u, plan: u.plan ?? usuariosPrueba.find(p => p.correo === u.correo)?.plan ?? 'gratis' }))
  usuariosPrueba.filter(p => !usuarios.some(u => u.correo === p.correo)).forEach((u, i) => {
    const sal = nuevaSal()
    usuarios.push({ id: `u${usuarios.length + i + 1}-${Date.now()}`, nombre: u.nombre, correo: u.correo, rol: u.rol, plan: u.plan,
      activo: true, creadoEl: new Date().toISOString(), sal, hash: hashContrasena(sal, u.contrasena) })
  })
  guardarUsuarios(usuarios)
  localStorage.setItem(CLAVE_SEMILLA, VERSION_SEMILLA)
  return usuarios
}

function guardarUsuarios(usuarios: UsuarioGuardado[]): void {
  localStorage.setItem(CLAVE_USUARIOS, JSON.stringify(usuarios))
}

const publico = ({ sal: _s, hash: _h, ...u }: UsuarioGuardado): Usuario => u

export const servicioAuthLocal: ServicioAuth = {
  sesionActual() {
    const texto = localStorage.getItem(CLAVE_SESION) ?? sessionStorage.getItem(CLAVE_SESION)
    if (!texto) return null
    const sesion = JSON.parse(texto) as { id: string; expira: number }
    const usuario = leerUsuarios().find(u => u.id === sesion.id)
    if (!usuario || !usuario.activo || Date.now() > sesion.expira) {
      this.salir()
      return null
    }
    return publico(usuario)
  },

  ingresar(correo, contrasena, recordarme) {
    const usuario = leerUsuarios().find(u => u.correo === normalizarCorreo(correo))
    // Mensaje genérico: no revela si el correo existe.
    if (!usuario || usuario.hash !== hashContrasena(usuario.sal, contrasena)) throw new ErrorAuth('Correo o contraseña incorrectos.')
    if (!usuario.activo) throw new ErrorAuth('Tu cuenta está desactivada. Contacta al administrador.')
    const almacen = recordarme ? localStorage : sessionStorage
    const dias = recordarme ? 30 : HORAS_SESION / 24
    almacen.setItem(CLAVE_SESION, JSON.stringify({ id: usuario.id, expira: Date.now() + dias * 86_400_000 }))
    return publico(usuario)
  },

  registrar(nombre, correo, contrasena) {
    const usuarios = leerUsuarios()
    if (usuarios.some(u => u.correo === normalizarCorreo(correo))) throw new ErrorAuth('Ya existe una cuenta con ese correo.')
    const sal = nuevaSal()
    const nuevo: UsuarioGuardado = { id: `u${Date.now()}`, nombre: nombre.trim(), correo: normalizarCorreo(correo),
      rol: 'usuario', plan: 'gratis', activo: true, creadoEl: new Date().toISOString(), sal, hash: hashContrasena(sal, contrasena) }
    guardarUsuarios([...usuarios, nuevo])
    return publico(nuevo)
  },

  salir() {
    localStorage.removeItem(CLAVE_SESION)
    sessionStorage.removeItem(CLAVE_SESION)
  },

  listarUsuarios() {
    return leerUsuarios().map(publico)
  },

  actualizarUsuario(id, cambios) {
    const usuarios = leerUsuarios()
    const usuario = usuarios.find(u => u.id === id)
    if (!usuario) throw new ErrorAuth('El usuario no existe.')
    const quedanAdmins = usuarios.filter(u => u.rol === 'admin' && u.activo && u.id !== id).length
    const dejaDeSerAdmin = usuario.rol === 'admin' && (cambios.rol === 'usuario' || cambios.activo === false)
    if (dejaDeSerAdmin && quedanAdmins === 0) throw new ErrorAuth('Debe quedar al menos un administrador activo.')
    Object.assign(usuario, cambios, cambios.nombre !== undefined ? { nombre: cambios.nombre.trim() } : {})
    guardarUsuarios(usuarios)
    return publico(usuario)
  },

  cambiarContrasena(id, actual, nueva) {
    const usuarios = leerUsuarios()
    const usuario = usuarios.find(u => u.id === id)
    if (!usuario || usuario.hash !== hashContrasena(usuario.sal, actual)) throw new ErrorAuth('La contraseña actual no es correcta.')
    usuario.sal = nuevaSal()
    usuario.hash = hashContrasena(usuario.sal, nueva)
    guardarUsuarios(usuarios)
  },

  restablecerContrasena(id) {
    const usuarios = leerUsuarios()
    const usuario = usuarios.find(u => u.id === id)
    if (!usuario) throw new ErrorAuth('El usuario no existe.')
    const temporal = `Qhawai${Math.floor(1000 + Math.random() * 9000)}`
    usuario.sal = nuevaSal()
    usuario.hash = hashContrasena(usuario.sal, temporal)
    guardarUsuarios(usuarios)
    return temporal
  },

  eliminarUsuario(id) {
    const usuarios = leerUsuarios()
    const usuario = usuarios.find(u => u.id === id)
    if (usuario?.rol === 'admin' && usuarios.filter(u => u.rol === 'admin').length === 1) {
      throw new ErrorAuth('No se puede eliminar al único administrador.')
    }
    guardarUsuarios(usuarios.filter(u => u.id !== id))
  },
}
