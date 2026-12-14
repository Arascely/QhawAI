// Páginas de la app, quién puede verlas y cómo se leen de la URL (#hash).
import { MODO_API } from './config'
import type { Rol } from './data/tipos'
import type { IconName } from './Visuals'

export type IdPagina =
  | 'inicio' | 'prediccion' | 'estaciones' | 'historicos' | 'desempeno' | 'modelos' | 'carga' | 'acerca' | 'perfil' | 'usuarios'
export type IdPublica = 'login' | 'registro'

export interface Pagina {
  id: IdPagina
  titulo: string
  icono: IconName
  roles: Rol[]
  enMenu: boolean // Mi perfil se abre desde el menú de usuario, no desde la barra lateral
}

const TODOS: Rol[] = ['admin', 'usuario']
const ADMIN: Rol[] = ['admin']

// Desempeño real y Carga de datos necesitan el backend; Gestión de usuarios existe solo en la demo
// (en modo API las cuentas se administran en el backend).
const todas: (Pagina & { modo?: 'api' | 'demo' })[] = [
  { id: 'inicio', titulo: 'Inicio', icono: 'home', roles: TODOS, enMenu: true },
  { id: 'prediccion', titulo: 'Predicción', icono: 'spark', roles: TODOS, enMenu: true },
  { id: 'estaciones', titulo: 'Estaciones', icono: 'pin', roles: TODOS, enMenu: true },
  { id: 'historicos', titulo: 'Datos históricos', icono: 'database', roles: TODOS, enMenu: true },
  { id: 'desempeno', titulo: 'Desempeño real', icono: 'award', roles: TODOS, enMenu: true, modo: 'api' },
  { id: 'modelos', titulo: 'Modelos', icono: 'layers', roles: ADMIN, enMenu: true },
  { id: 'carga', titulo: 'Carga de datos', icono: 'download', roles: ADMIN, enMenu: true, modo: 'api' },
  { id: 'usuarios', titulo: 'Gestión de usuarios', icono: 'users', roles: ADMIN, enMenu: true, modo: 'demo' },
  { id: 'acerca', titulo: 'Acerca del proyecto', icono: 'info', roles: ADMIN, enMenu: true },
  { id: 'perfil', titulo: 'Mi perfil', icono: 'user', roles: TODOS, enMenu: false },
]

export const paginas: Pagina[] = todas.filter(p => !p.modo || p.modo === (MODO_API ? 'api' : 'demo'))

export const puedeVer = (rol: Rol, id: string) => paginas.some(p => p.id === id && p.roles.includes(rol))
export const paginaPorId = (id: string) => paginas.find(p => p.id === id)
export const rutaActual = () => window.location.hash.replace(/^#\/?/, '').split('?')[0] || 'inicio'
export function irA(id: IdPagina | IdPublica) {
  if (rutaActual() !== id) window.location.hash = id
}
