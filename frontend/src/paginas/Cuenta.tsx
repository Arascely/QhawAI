// Mi perfil (todos) y Gestión de usuarios (solo administrador).
import { useState, type FormEvent } from 'react'
import { esDePago, PLANES, planPorCodigo, precioPlan, type CodigoPlan } from '../auth/planes'
import { mensajeApi, useSesion } from '../auth/SesionContext'
import { MODO_API } from '../config'
import { ErrorAuth, validarContrasena, type Usuario } from '../auth/servicioAuth'
import { Aviso, CampoTexto, CORREO_VALIDO, Encabezado, iniciales } from '../componentes/Comunes'
import type { Rol } from '../data/tipos'

const ROL: Record<Rol, string> = { admin: 'Administrador', usuario: 'Usuario' }
const fecha = (iso: string) => new Date(iso).toLocaleDateString('es-PE', { day: '2-digit', month: 'short', year: 'numeric' })
const mensajeDe = (e: unknown) => (e instanceof ErrorAuth ? e.message : 'Ocurrió un error inesperado.')

export function PaginaPerfil() {
  const { usuario, servicio, actualizarNombre } = useSesion()
  const [nombre, setNombre] = useState(usuario?.nombre ?? '')
  const [claves, setClaves] = useState({ actual: '', nueva: '', confirmacion: '' })
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null)
  if (!usuario) return null

  async function guardarNombre(e: FormEvent) {
    e.preventDefault()
    if (nombre.trim().length < 3) return setErrores({ nombre: 'Escribe tu nombre completo (al menos 3 letras).' })
    setErrores({})
    try {
      await actualizarNombre(nombre)
      setAviso({ tipo: 'ok', texto: 'Datos actualizados.' })
    } catch (error) {
      setAviso({ tipo: 'error', texto: mensajeApi(error, 'No se pudieron guardar los datos.') })
    }
  }

  function cambiarClave(e: FormEvent) {
    e.preventDefault()
    const nuevos: Record<string, string> = {}
    if (!claves.actual) nuevos.actual = 'Ingresa tu contraseña actual.'
    const err = validarContrasena(claves.nueva)
    if (err) nuevos.nueva = err
    if (claves.confirmacion !== claves.nueva) nuevos.confirmacion = 'Las contraseñas no coinciden.'
    setErrores(nuevos)
    if (Object.keys(nuevos).length) return
    try {
      servicio.cambiarContrasena(usuario!.id, claves.actual, claves.nueva)
      setClaves({ actual: '', nueva: '', confirmacion: '' })
      setAviso({ tipo: 'ok', texto: 'Contraseña cambiada.' })
    } catch (error) {
      setAviso({ tipo: 'error', texto: mensajeDe(error) })
    }
  }

  return (
    <>
      <Encabezado antetitulo="CUENTA" titulo="Mi perfil" descripcion="Tus datos de acceso a Qhawai." />
      {aviso && <div className="mb-4"><Aviso tipo={aviso.tipo}>{aviso.texto}</Aviso></div>}
      <div className="grid gap-5 lg:grid-cols-[0.8fr_1.2fr]">
        <section className="panel content-panel perfil-card">
          <span className="avatar avatar-grande">{iniciales(usuario.nombre)}</span>
          <h2>{usuario.nombre}</h2>
          <p className="muted">{usuario.correo}</p>
          <span className="role-badge">{ROL[usuario.rol]}</span>
          <p className="mt-3"><strong>Plan {planPorCodigo(usuario.plan).nombre}</strong> · {precioPlan(planPorCodigo(usuario.plan))}</p>
          <p className="muted">{esDePago(usuario.plan) ? 'Incluye el mapa satelital.' : 'El mapa satelital requiere un plan de pago; pídelo al administrador.'}</p>
          {!MODO_API && <p className="muted mt-2">Cuenta creada el {fecha(usuario.creadoEl)}</p>}
        </section>
        <div className="grid gap-5">
          <form className="panel content-panel grid gap-4" onSubmit={guardarNombre} noValidate>
            <h2>Datos personales</h2>
            <CampoTexto etiqueta="Nombre completo" value={nombre} onChange={e => setNombre(e.target.value)} error={errores.nombre} />
            <CampoTexto etiqueta="Correo electrónico" value={usuario.correo} disabled ayuda="El correo no se puede cambiar." />
            <button className="primary-button justify-self-start">Guardar</button>
          </form>
          {/* El backend todavía no expone el cambio de contraseña: en modo API lo hace el administrador. */}
          {!MODO_API && <form className="panel content-panel grid gap-4" onSubmit={cambiarClave} noValidate>
            <h2>Cambiar contraseña</h2>
            <CampoTexto etiqueta="Contraseña actual" type="password" autoComplete="current-password" value={claves.actual}
              onChange={e => setClaves({ ...claves, actual: e.target.value })} error={errores.actual} />
            <CampoTexto etiqueta="Nueva contraseña" type="password" autoComplete="new-password" value={claves.nueva}
              onChange={e => setClaves({ ...claves, nueva: e.target.value })} error={errores.nueva} ayuda="Mínimo 8 caracteres, con letras y números." />
            <CampoTexto etiqueta="Confirmar nueva contraseña" type="password" autoComplete="new-password" value={claves.confirmacion}
              onChange={e => setClaves({ ...claves, confirmacion: e.target.value })} error={errores.confirmacion} />
            <button className="primary-button justify-self-start">Cambiar contraseña</button>
          </form>}
        </div>
      </div>
    </>
  )
}

export function PaginaUsuarios() {
  const { usuario: yo, servicio, refrescar } = useSesion()
  const [usuarios, setUsuarios] = useState<Usuario[]>(() => servicio.listarUsuarios())
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error' | 'info'; texto: string } | null>(null)
  const [nuevo, setNuevo] = useState({ nombre: '', correo: '', contrasena: '', rol: 'usuario' as Rol, plan: 'gratis' as CodigoPlan })
  const [errores, setErrores] = useState<Record<string, string>>({})

  const recargar = () => { setUsuarios(servicio.listarUsuarios()); refrescar() }
  const accion = (fn: () => string | void) => {
    try {
      const texto = fn()
      recargar()
      if (texto) setAviso({ tipo: 'info', texto })
    } catch (e) {
      setAviso({ tipo: 'error', texto: mensajeDe(e) })
    }
  }

  function crear(e: FormEvent) {
    e.preventDefault()
    const nuevos: Record<string, string> = {}
    if (nuevo.nombre.trim().length < 3) nuevos.nombre = 'Nombre demasiado corto.'
    if (!CORREO_VALIDO.test(nuevo.correo.trim())) nuevos.correo = 'Correo no válido.'
    const err = validarContrasena(nuevo.contrasena)
    if (err) nuevos.contrasena = err
    setErrores(nuevos)
    if (Object.keys(nuevos).length) return
    accion(() => {
      const creado = servicio.registrar(nuevo.nombre, nuevo.correo, nuevo.contrasena)
      servicio.actualizarUsuario(creado.id, { rol: nuevo.rol, plan: nuevo.plan })
      setNuevo({ nombre: '', correo: '', contrasena: '', rol: 'usuario', plan: 'gratis' })
      return `Usuario ${creado.correo} creado.`
    })
  }

  return (
    <>
      <Encabezado antetitulo="ADMINISTRACIÓN" titulo="Gestión de usuarios" descripcion="Crea cuentas, cambia roles y planes, desactiva accesos y restablece contraseñas." />
      {aviso && <div className="mb-4"><Aviso tipo={aviso.tipo}>{aviso.texto}</Aviso></div>}
      <section className="panel content-panel">
        <h2>Usuarios ({usuarios.length})</h2>
        <div className="table-wrap mt-3">
          <table>
            <thead><tr>{['Usuario', 'Rol', 'Plan', 'Estado', 'Alta', 'Acciones'].map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
            <tbody>
              {usuarios.map(u => {
                const soyYo = u.id === yo?.id
                return (
                  <tr key={u.id} className={u.activo ? '' : 'fila-inactiva'}>
                    <th scope="row"><span className="user-cell"><span className="avatar">{iniciales(u.nombre)}</span><span>{u.nombre}{soyYo && ' (tú)'}<span className="sub">{u.correo}</span></span></span></th>
                    <td>
                      <select aria-label={`Rol de ${u.nombre}`} value={u.rol} disabled={soyYo}
                        onChange={e => accion(() => { servicio.actualizarUsuario(u.id, { rol: e.target.value as Rol }) })}>
                        <option value="usuario">Usuario</option><option value="admin">Administrador</option>
                      </select>
                    </td>
                    <td>
                      <select aria-label={`Plan de ${u.nombre}`} value={u.plan}
                        onChange={e => accion(() => { servicio.actualizarUsuario(u.id, { plan: e.target.value as CodigoPlan }) })}>
                        {PLANES.map(p => <option key={p.codigo} value={p.codigo}>{p.nombre}</option>)}
                      </select>
                    </td>
                    <td><span className={`status ${u.activo ? 'status-bajo' : 'status-off'}`}><i />{u.activo ? 'Activo' : 'Desactivado'}</span></td>
                    <td>{fecha(u.creadoEl)}</td>
                    <td className="acciones">
                      <button className="secondary-button compacto" disabled={soyYo}
                        onClick={() => accion(() => { servicio.actualizarUsuario(u.id, { activo: !u.activo }) })}>{u.activo ? 'Desactivar' : 'Activar'}</button>
                      <button className="secondary-button compacto"
                        onClick={() => accion(() => `Contraseña temporal de ${u.correo}: ${servicio.restablecerContrasena(u.id)} (compártela por un medio seguro).`)}>Restablecer clave</button>
                      <button className="secondary-button compacto peligro" disabled={soyYo}
                        onClick={() => window.confirm(`¿Eliminar a ${u.nombre}?`) && accion(() => { servicio.eliminarUsuario(u.id) })}>Eliminar</button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
      <form className="panel content-panel mt-5 grid gap-4" onSubmit={crear} noValidate>
        <h2>Nuevo usuario</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <CampoTexto etiqueta="Nombre completo" value={nuevo.nombre} onChange={e => setNuevo({ ...nuevo, nombre: e.target.value })} error={errores.nombre} />
          <CampoTexto etiqueta="Correo electrónico" type="email" value={nuevo.correo} onChange={e => setNuevo({ ...nuevo, correo: e.target.value })} error={errores.correo} />
          <CampoTexto etiqueta="Contraseña inicial" type="password" autoComplete="new-password" value={nuevo.contrasena}
            onChange={e => setNuevo({ ...nuevo, contrasena: e.target.value })} error={errores.contrasena} ayuda="Mínimo 8 caracteres, con letras y números." />
          <label className="field"><span>Rol</span>
            <select value={nuevo.rol} onChange={e => setNuevo({ ...nuevo, rol: e.target.value as Rol })}>
              <option value="usuario">Usuario (técnico / agricultor)</option><option value="admin">Administrador</option>
            </select>
          </label>
          <label className="field"><span>Plan</span>
            <select value={nuevo.plan} onChange={e => setNuevo({ ...nuevo, plan: e.target.value as CodigoPlan })}>
              {PLANES.map(p => <option key={p.codigo} value={p.codigo}>{p.nombre} · {precioPlan(p)}</option>)}
            </select>
          </label>
        </div>
        <button className="primary-button justify-self-start">Crear usuario</button>
      </form>
    </>
  )
}
