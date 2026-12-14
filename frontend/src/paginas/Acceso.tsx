// Pantallas públicas: inicio de sesión y registro.
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSesion } from '../auth/SesionContext'
import { ErrorAuth, validarContrasena } from '../auth/servicioAuth'
import { Aviso, CampoTexto, CORREO_VALIDO } from '../componentes/Comunes'
import { planPorCodigo } from '../auth/planes'
import { AUTH_SIMULADA } from '../auth/servicioAuth'
import { usuariosPrueba } from '../auth/usuariosPrueba'
import { irA } from '../rutas'
import { Icon } from '../Visuals'

function MarcoAcceso({ titulo, subtitulo, children }: { titulo: string; subtitulo: string; children: ReactNode }) {
  return (
    <div className="auth-page">
      <main className="auth-card" aria-labelledby="titulo-acceso">
        <img className="auth-logo" src="/qhawai-logo.png" alt="Qhawai" />
        <p className="auth-tagline">Monitoreo de sequía · Ayacucho</p>
        <h1 id="titulo-acceso">{titulo}</h1>
        <p className="muted">{subtitulo}</p>
        {children}
        <div className="auth-foot">
          <span className="university-mini"><Icon name="crest" size={18} /> UNSCH</span>
          <span>IS-484 · 2026-II</span>
        </div>
      </main>
    </div>
  )
}

export function PaginaLogin() {
  const { ingresar } = useSesion()
  const [correo, setCorreo] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [recordarme, setRecordarme] = useState(false)
  const [errores, setErrores] = useState<{ correo?: string; contrasena?: string }>({})
  const [mensaje, setMensaje] = useState<{ tipo: 'error' | 'info'; texto: string } | null>(null)

  const [enviando, setEnviando] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nuevos: typeof errores = {}
    if (!correo.trim()) nuevos.correo = 'Ingresa tu correo.'
    else if (!CORREO_VALIDO.test(correo.trim())) nuevos.correo = 'El correo no tiene un formato válido.'
    if (!contrasena) nuevos.contrasena = 'Ingresa tu contraseña.'
    setErrores(nuevos)
    setMensaje(null)
    if (Object.keys(nuevos).length) return
    setEnviando(true)
    try {
      await ingresar(correo, contrasena, recordarme)
      irA('inicio')
    } catch (error) {
      setMensaje({ tipo: 'error', texto: error instanceof ErrorAuth ? error.message : 'No se pudo iniciar sesión.' })
    } finally {
      setEnviando(false)
    }
  }

  return (
    <MarcoAcceso titulo="Iniciar sesión" subtitulo="Ingresa con tu cuenta para consultar el monitoreo.">
      <form className="auth-form" onSubmit={enviar} noValidate>
        <CampoTexto etiqueta="Correo electrónico" type="email" autoComplete="email" value={correo}
          onChange={e => setCorreo(e.target.value)} error={errores.correo} placeholder="nombre@correo.com" />
        <CampoTexto etiqueta="Contraseña" type="password" autoComplete="current-password" value={contrasena}
          onChange={e => setContrasena(e.target.value)} error={errores.contrasena} />
        <div className="auth-row">
          <label className="check"><input type="checkbox" checked={recordarme} onChange={e => setRecordarme(e.target.checked)} /> Recordarme</label>
          <button type="button" className="link-button" onClick={() => setMensaje({ tipo: 'info',
            texto: AUTH_SIMULADA
              ? 'Pide al administrador que restablezca tu contraseña desde «Gestión de usuarios». Te dará una contraseña temporal.'
              : 'Pide al administrador de Qhawai que restablezca tu contraseña.' })}>
            ¿Olvidaste tu contraseña?
          </button>
        </div>
        {mensaje && <Aviso tipo={mensaje.tipo}>{mensaje.texto}</Aviso>}
        <button className="primary-button w-full" type="submit" disabled={enviando}>{enviando ? 'Ingresando…' : 'Ingresar'}</button>
      </form>
      <p className="auth-switch">¿No tienes cuenta? <a href="#registro">Crear una cuenta</a></p>
      {AUTH_SIMULADA && (
        <details className="demo-users">
          <summary>Cuentas de prueba (acceso simulado)</summary>
          <ul>{usuariosPrueba.map(u => (
            <li key={u.correo}><strong>{u.rol === 'admin' ? 'Administrador' : 'Usuario'} · {planPorCodigo(u.plan).nombre}:</strong> {u.correo} · {u.contrasena}</li>
          ))}</ul>
        </details>
      )}
    </MarcoAcceso>
  )
}

export function PaginaRegistro() {
  const { registrar } = useSesion()
  const [datos, setDatos] = useState({ nombre: '', correo: '', contrasena: '', confirmacion: '' })
  const [errores, setErrores] = useState<Partial<Record<keyof typeof datos, string>>>({})
  const [mensaje, setMensaje] = useState<{ tipo: 'error' | 'ok'; texto: string } | null>(null)
  const cambiar = (campo: keyof typeof datos) => (e: { target: { value: string } }) => setDatos({ ...datos, [campo]: e.target.value })
  const minimo = AUTH_SIMULADA ? 8 : 12 // el backend exige 12 caracteres

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nuevos: typeof errores = {}
    if (datos.nombre.trim().length < 3) nuevos.nombre = 'Escribe tu nombre completo (al menos 3 letras).'
    if (!CORREO_VALIDO.test(datos.correo.trim())) nuevos.correo = 'Ingresa un correo válido.'
    const errorClave = validarContrasena(datos.contrasena, minimo)
    if (errorClave) nuevos.contrasena = errorClave
    if (!datos.confirmacion) nuevos.confirmacion = 'Confirma tu contraseña.'
    else if (datos.confirmacion !== datos.contrasena) nuevos.confirmacion = 'Las contraseñas no coinciden.'
    setErrores(nuevos)
    setMensaje(null)
    if (Object.keys(nuevos).length) return
    try {
      const aviso = await registrar(datos.nombre, datos.correo, datos.contrasena)
      if (aviso) setMensaje({ tipo: 'ok', texto: aviso })
      else irA('inicio')
    } catch (error) {
      setMensaje({ tipo: 'error', texto: error instanceof ErrorAuth ? error.message : 'No se pudo crear la cuenta.' })
    }
  }

  return (
    <MarcoAcceso titulo="Crear cuenta" subtitulo="Las cuentas nuevas tienen rol de usuario (consulta).">
      <form className="auth-form" onSubmit={enviar} noValidate>
        <CampoTexto etiqueta="Nombre completo" autoComplete="name" value={datos.nombre} onChange={cambiar('nombre')} error={errores.nombre} />
        <CampoTexto etiqueta="Correo electrónico" type="email" autoComplete="email" value={datos.correo} onChange={cambiar('correo')} error={errores.correo} />
        <CampoTexto etiqueta="Contraseña" type="password" autoComplete="new-password" value={datos.contrasena} onChange={cambiar('contrasena')}
          error={errores.contrasena} ayuda={`Mínimo ${minimo} caracteres, con letras y números.`} />
        <CampoTexto etiqueta="Confirmar contraseña" type="password" autoComplete="new-password" value={datos.confirmacion}
          onChange={cambiar('confirmacion')} error={errores.confirmacion} />
        {mensaje && <Aviso tipo={mensaje.tipo}>{mensaje.texto}</Aviso>}
        <button className="primary-button w-full" type="submit">Crear cuenta</button>
      </form>
      <p className="auth-switch">¿Ya tienes cuenta? <a href="#login">Iniciar sesión</a></p>
    </MarcoAcceso>
  )
}
