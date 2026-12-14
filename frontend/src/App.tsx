// Enrutador con protección: sin sesión todo va al login; con sesión, solo las páginas del rol.
import { useEffect, useState } from 'react'
import { mensajeApi, useSesion } from './auth/SesionContext'
import { actualizarDatos, EVENTO_DATOS } from './backend/datosApi'
import { Aviso } from './componentes/Comunes'
import { Layout } from './componentes/Layout'
import { MODO_API } from './config'
import { PaginaLogin, PaginaRegistro } from './paginas/Acceso'
import { PaginaEstaciones, PaginaHistoricos, PaginaInicio, PaginaPrediccion } from './paginas/Consulta'
import { PaginaPerfil, PaginaUsuarios } from './paginas/Cuenta'
import { PaginaCargaDatos, PaginaDesempeno } from './paginas/Operacion'
import { PaginaAcerca, PaginaModelos } from './paginas/Proyecto'
import { irA, paginaPorId, puedeVer, rutaActual, type IdPagina } from './rutas'

const VISTAS: Record<IdPagina, () => React.JSX.Element | null> = {
  inicio: PaginaInicio,
  prediccion: PaginaPrediccion,
  estaciones: PaginaEstaciones,
  historicos: PaginaHistoricos,
  desempeno: PaginaDesempeno,
  modelos: PaginaModelos,
  carga: PaginaCargaDatos,
  acerca: PaginaAcerca,
  perfil: PaginaPerfil,
  usuarios: PaginaUsuarios,
}

type EstadoDatos = 'listo' | 'cargando' | 'error'

export default function App() {
  const { usuario, cargando } = useSesion()
  const [ruta, setRuta] = useState(rutaActual)
  // En modo API, los datos del backend se leen al iniciar sesión; `version` fuerza el redibujo.
  const [estadoDatos, setEstadoDatos] = useState<EstadoDatos>(MODO_API ? 'cargando' : 'listo')
  const [errorDatos, setErrorDatos] = useState('')
  const [version, setVersion] = useState(0)

  useEffect(() => {
    document.documentElement.lang = 'es'
    const alCambiar = () => {
      setRuta(rutaActual())
      window.scrollTo(0, 0)
    }
    const alActualizar = () => setVersion(v => v + 1)
    window.addEventListener('hashchange', alCambiar)
    window.addEventListener(EVENTO_DATOS, alActualizar)
    return () => {
      window.removeEventListener('hashchange', alCambiar)
      window.removeEventListener(EVENTO_DATOS, alActualizar)
    }
  }, [])

  const correo = usuario?.correo
  useEffect(() => {
    if (!MODO_API || !correo) return
    setEstadoDatos('cargando')
    actualizarDatos()
      .then(() => setEstadoDatos('listo'))
      .catch(error => {
        setErrorDatos(mensajeApi(error, 'No se pudieron leer los datos.'))
        setEstadoDatos('error')
      })
  }, [correo])

  const publica = ruta === 'login' || ruta === 'registro'
  // Redirecciones: sin sesión → login; con sesión en login/registro → inicio; sin permiso → inicio.
  const destino = cargando ? null : !usuario ? (publica ? null : 'login') : publica || !puedeVer(usuario.rol, ruta) ? 'inicio' : null
  // Depende también de `ruta`: si la ruta cambia y el destino sigue siendo el mismo, hay que redirigir otra vez.
  useEffect(() => {
    if (destino) irA(destino)
  }, [destino, ruta])

  const pagina = paginaPorId(ruta)
  useEffect(() => {
    document.title = publica ? 'Ingresar · Qhawai' : `${pagina?.titulo ?? 'Inicio'} · Qhawai`
  }, [publica, pagina])

  if (cargando) return <p className="cargando-app" role="status">Cargando Qhawai…</p>
  if (!usuario) return ruta === 'registro' ? <PaginaRegistro /> : <PaginaLogin />
  if (destino || !pagina) return null
  const Vista = VISTAS[pagina.id]
  // La página de carga guarda su propio estado (resumen y resultado): no se vuelve a montar al recargar datos.
  const clave = pagina.id === 'carga' ? 'carga' : version
  return (
    <Layout pagina={pagina.id}>
      {estadoDatos === 'cargando' && <p className="muted" role="status">Leyendo datos del servidor…</p>}
      {estadoDatos === 'error' && <Aviso tipo="error">{errorDatos} Se muestran los resultados del notebook.</Aviso>}
      {estadoDatos !== 'cargando' && <Vista key={clave} />}
    </Layout>
  )
}
