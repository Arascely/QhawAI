import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useSesion } from '../auth/SesionContext'
import { esDemo } from '../data/fuente'
import { irA, paginaPorId, paginas, type IdPagina } from '../rutas'
import { Icon } from '../Visuals'
import { iniciales } from './Comunes'

const ROL_TEXTO = { admin: 'Administrador', usuario: 'Usuario' } as const

function GuardaAndina() {
  return (
    <svg viewBox="0 0 216 25" aria-hidden="true">
      <defs>
        <pattern id="andean" width="27" height="25" patternUnits="userSpaceOnUse">
          <path d="M0 12.5h5V8h5V4h7v4h5v4.5h5M0 12.5h5V17h5v4h7v-4h5v-4.5h5M10 12.5l3.5-3.5 3.5 3.5-3.5 3.5Z" fill="none" stroke="currentColor" strokeWidth="1.1" />
        </pattern>
      </defs>
      <rect width="216" height="25" fill="url(#andean)" />
    </svg>
  )
}

function MenuUsuario() {
  const { usuario, salir } = useSesion()
  const [abierto, setAbierto] = useState(false)
  const caja = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const cerrar = (e: MouseEvent) => !caja.current?.contains(e.target as Node) && setAbierto(false)
    document.addEventListener('mousedown', cerrar)
    return () => document.removeEventListener('mousedown', cerrar)
  }, [])
  if (!usuario) return null
  return (
    <div className="user-menu" ref={caja} onKeyDown={e => e.key === 'Escape' && setAbierto(false)}>
      <button type="button" className="user-trigger" aria-haspopup="menu" aria-expanded={abierto} aria-label={`Menú de ${usuario.nombre}`} onClick={() => setAbierto(!abierto)}>
        <span className="avatar">{iniciales(usuario.nombre)}</span>
        <span className="user-trigger-name">{usuario.nombre.split(' ')[0]}</span>
        <Icon name="chevron" size={16} />
      </button>
      {abierto && (
        <div className="user-dropdown" role="menu">
          <div className="user-dropdown-head">
            <strong>{usuario.nombre}</strong>
            <span>{usuario.correo}</span>
            <span className="role-badge">{ROL_TEXTO[usuario.rol]}</span>
          </div>
          <button role="menuitem" type="button" onClick={() => { setAbierto(false); irA('perfil') }}><Icon name="user" size={18} />Mi perfil</button>
          <button role="menuitem" type="button" onClick={() => { setAbierto(false); salir(); irA('login') }}><Icon name="logout" size={18} />Cerrar sesión</button>
        </div>
      )}
    </div>
  )
}

export function Layout({ pagina, children }: { pagina: IdPagina; children: ReactNode }) {
  const { usuario } = useSesion()
  const [colapsada, setColapsada] = useState(false)
  const [menuMovil, setMenuMovil] = useState(false)
  const botonMovil = useRef<HTMLButtonElement>(null)
  const visibles = paginas.filter(p => p.enMenu && usuario && p.roles.includes(usuario.rol))
  const actual = paginaPorId(pagina)!
  useEffect(() => setMenuMovil(false), [pagina])

  const enlaces = (alClic?: () => void) => visibles.map(p => (
    <a className="nav-link" href={`#${p.id}`} key={p.id} onClick={alClic} aria-current={pagina === p.id ? 'page' : undefined} title={p.titulo}>
      <Icon name={p.icono} size={20} /><span>{p.titulo}</span>
    </a>
  ))

  return (
    <div className={`app-shell ${colapsada ? 'rail-collapsed' : ''}`}
      onKeyDown={e => { if (e.key === 'Escape' && menuMovil) { setMenuMovil(false); botonMovil.current?.focus() } }}>
      <a className="skip-link" href="#contenido" onClick={e => { e.preventDefault(); document.getElementById('contenido')?.focus() }}>Ir al contenido</a>
      <aside className="sidebar">
        <div className="side-brand">
          <div className="side-logo"><img src="/qhawai-logo.png" alt="Qhawai" /></div>
          <img className="side-mark" src="/favicon.png" alt="Qhawai" />
          <button title={colapsada ? 'Expandir menú' : 'Colapsar menú'} aria-label={colapsada ? 'Expandir menú' : 'Colapsar menú'}
            aria-expanded={!colapsada} aria-controls="desktop-nav" className="sidebar-toggle" onClick={() => setColapsada(!colapsada)}>
            <Icon name="menu" size={20} />
          </button>
        </div>
        <p className="side-subtitle">Monitoreo de sequía · Ayacucho</p>
        <div className="nav-caption">NAVEGACIÓN</div>
        <nav aria-label="Navegación principal" id="desktop-nav">{enlaces()}</nav>
        <div className="side-bottom"><GuardaAndina /><p>Proyecto académico</p><span>Ayacucho, Perú</span></div>
      </aside>
      <div className="app-body">
        <header className="topbar">
          <button className="mobile-toggle" ref={botonMovil} aria-label={menuMovil ? 'Cerrar menú' : 'Abrir menú'} aria-controls="mobile-nav"
            aria-expanded={menuMovil} onClick={() => setMenuMovil(!menuMovil)}>
            <Icon name={menuMovil ? 'close' : 'menu'} size={22} />
          </button>
          <img className="topbar-logo" src="/qhawai-logo.png" alt="Qhawai" />
          <div className="university-mark" title="UNSCH"><Icon name="crest" size={29} /></div>
          <div className="header-brand"><strong>UNSCH</strong><span>Universidad Nacional de San Cristóbal de Huamanga</span></div>
          <div className="header-project"><strong>Qhawai</strong> · Monitoreo de sequía · Ayacucho</div>
          <span className="course-badge">IS-484 · 2026-II</span>
          <MenuUsuario />
        </header>
        <nav id="mobile-nav" aria-label="Navegación móvil" className="mobile-nav" hidden={!menuMovil}>
          {enlaces(() => setMenuMovil(false))}
        </nav>
        <main className="main-content" id="contenido" tabIndex={-1}>
          <div className="context-bar">
            <span><Icon name={actual.icono} size={17} />{actual.titulo}</span>
            {esDemo && <span className="demo-badge"><i />Datos de demostración</span>}
          </div>
          {children}
          <footer className="main-footer">
            <span>UNSCH · Qhawai — Monitoreo de sequía · Ayacucho</span>
            <span>{esDemo ? 'Prototipo académico · Datos de demostración' : 'Datos: SENAMHI · Modelo del proyecto IS-484'}</span>
          </footer>
        </main>
      </div>
    </div>
  )
}
