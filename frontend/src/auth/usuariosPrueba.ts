// Cuentas de prueba de la autenticación SIMULADA. Se siembran en el navegador en la primera visita.
// No son credenciales reales: desaparecen al conectar el backend (que usa Argon2id y JWT).
import type { Rol } from '../data/tipos'
import type { CodigoPlan } from './planes'

export interface UsuarioPrueba {
  nombre: string
  correo: string
  contrasena: string
  rol: Rol
  plan: CodigoPlan
}

export const usuariosPrueba: UsuarioPrueba[] = [
  { nombre: 'Administrador Qhawai', correo: 'admin@qhawai.pe', contrasena: 'Admin2026', rol: 'admin', plan: 'empresa' },
  { nombre: 'Técnico de campo', correo: 'usuario@qhawai.pe', contrasena: 'Usuario2026', rol: 'usuario', plan: 'gratis' },
  { nombre: 'Agricultora de Huanta', correo: 'agricultor@qhawai.pe', contrasena: 'Agricultor2026', rol: 'usuario', plan: 'agri_basico' },
]
