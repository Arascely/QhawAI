// Enrutador con protección: sin sesión todo va al login; con sesión, solo las páginas del rol.
import { useEffect, useState } from 'react'
import { useSesion } from './auth/SesionContext'
import { Layout } from './componentes/Layout'
import { PaginaLogin, PaginaRegistro } from './paginas/Acceso'
import { PaginaEstaciones, PaginaHistoricos, PaginaInicio, PaginaPrediccion } from './paginas/Consulta'
import { PaginaPerfil, PaginaUsuarios } from './paginas/Cuenta'
import { PaginaAcerca, PaginaModelos } from './paginas/Proyecto'
import { irA, paginaPorId, puedeVer, rutaActual, type IdPagina } from './rutas'

const VISTAS: Record<IdPagina, () => React.JSX.Element | null> = {
  inicio: PaginaInicio,
  prediccion: PaginaPrediccion,
  estaciones: PaginaEstaciones,
  historicos: PaginaHistoricos,
  modelos: PaginaModelos,
  acerca: PaginaAcerca,
  perfil: PaginaPerfil,
  usuarios: PaginaUsuarios,
}

export default function App() {
  const { usuario } = useSesion()
  const [ruta, setRuta] = useState(rutaActual)

  useEffect(() => {
    document.documentElement.lang = 'es'
    const alCambiar = () => {
      setRuta(rutaActual())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', alCambiar)
    return () => window.removeEventListener('hashchange', alCambiar)
  }, [])

  const publica = ruta === 'login' || ruta === 'registro'
  // Redirecciones: sin sesión → login; con sesión en login/registro → inicio; sin permiso → inicio.
  const destino = !usuario ? (publica ? null : 'login') : publica || !puedeVer(usuario.rol, ruta) ? 'inicio' : null
  // Depende también de `ruta`: si la ruta cambia y el destino sigue siendo el mismo, hay que redirigir otra vez.
  useEffect(() => {
    if (destino) irA(destino)
  }, [destino, ruta])

  const pagina = paginaPorId(ruta)
  useEffect(() => {
    document.title = publica ? 'Ingresar · Qhawai' : `${pagina?.titulo ?? 'Inicio'} · Qhawai`
  }, [publica, pagina])

  if (!usuario) return ruta === 'registro' ? <PaginaRegistro /> : <PaginaLogin />
  if (destino || !pagina) return null
  const Vista = VISTAS[pagina.id]
  return <Layout pagina={pagina.id}><Vista /></Layout>
}
