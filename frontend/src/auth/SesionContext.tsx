import { createContext, useContext, useState, type ReactNode } from 'react'
import { servicioAuthLocal, type ServicioAuth, type Usuario } from './servicioAuth'

interface ContextoSesion {
  usuario: Usuario | null
  servicio: ServicioAuth
  ingresar: (correo: string, contrasena: string, recordarme: boolean) => void
  registrar: (nombre: string, correo: string, contrasena: string) => void
  salir: () => void
  refrescar: () => void
}

const Contexto = createContext<ContextoSesion | null>(null)

export function ProveedorSesion({ children, servicio = servicioAuthLocal }: { children: ReactNode; servicio?: ServicioAuth }) {
  const [usuario, setUsuario] = useState<Usuario | null>(() => servicio.sesionActual())
  const valor: ContextoSesion = {
    usuario,
    servicio,
    ingresar: (correo, contrasena, recordarme) => setUsuario(servicio.ingresar(correo, contrasena, recordarme)),
    registrar: (nombre, correo, contrasena) => {
      servicio.registrar(nombre, correo, contrasena)
      setUsuario(servicio.ingresar(correo, contrasena, false))
    },
    salir: () => {
      servicio.salir()
      setUsuario(null)
    },
    refrescar: () => setUsuario(servicio.sesionActual()),
  }
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useSesion(): ContextoSesion {
  const valor = useContext(Contexto)
  if (!valor) throw new Error('useSesion debe usarse dentro de ProveedorSesion')
  return valor
}
