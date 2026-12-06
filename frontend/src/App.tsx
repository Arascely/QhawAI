import { Link, NavLink, Route, Routes } from 'react-router-dom';
import { useSesion } from './sesion';
import { PaginaMapa } from './paginas/Mapa';
import { PaginaIngresar } from './paginas/Ingresar';
import { PaginaVerificar } from './paginas/Verificar';
import { PaginaPlanes } from './paginas/Planes';
import { PaginaPanelOwner } from './paginas/PanelOwner';

export function App() {
  const { perfil, salir } = useSesion();
  return (
    <>
      <header className="cabecera">
        <Link to="/" className="marca">
          QhawAI
        </Link>
        <nav>
          <NavLink to="/">Mapa</NavLink>
          <NavLink to="/suscribirse">Planes</NavLink>
          {perfil?.rol === 'owner' && <NavLink to="/panel">Panel</NavLink>}
          {perfil ? (
            <>
              <span className="usuario" title={perfil.scopes.join(' ')}>
                {perfil.nombre} · {perfil.plan}
              </span>
              <button className="enlace" onClick={() => void salir()}>
                Salir
              </button>
            </>
          ) : (
            <NavLink to="/ingresar">Ingresar</NavLink>
          )}
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<PaginaMapa />} />
          <Route path="/ingresar" element={<PaginaIngresar />} />
          <Route path="/verificar" element={<PaginaVerificar />} />
          <Route path="/suscribirse" element={<PaginaPlanes />} />
          <Route path="/panel" element={<PaginaPanelOwner />} />
        </Routes>
      </main>
    </>
  );
}
