import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ErrorApi } from '../api';
import { useSesion } from '../sesion';

export function PaginaIngresar() {
  const { ingresar } = useSesion();
  const navegar = useNavigate();
  const [modo, setModo] = useState<'ingresar' | 'registro'>('ingresar');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [nombre, setNombre] = useState('');
  const [rol, setRol] = useState<'agricultor' | 'empresa'>('agricultor');
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    setError(null);
    setMensaje(null);
    try {
      if (modo === 'ingresar') {
        await ingresar(email, password);
        navegar('/');
      } else {
        await api('/auth/registro', { method: 'POST', body: JSON.stringify({ email, password, nombre, rol }) });
        setMensaje('Listo. Revisa tu correo para verificar la cuenta (en desarrollo, el enlace aparece en el log del backend).');
        setModo('ingresar');
      }
    } catch (e) {
      const detalle = e instanceof ErrorApi ? (e.cuerpo.errores?.map((x) => `${x.campo}: ${x.mensaje}`).join('; ') ?? e.message) : String(e);
      setError(detalle);
    }
  }

  return (
    <section className="tarjeta formulario">
      <div className="pestanas" role="tablist">
        <button role="tab" aria-selected={modo === 'ingresar'} onClick={() => setModo('ingresar')}>
          Ingresar
        </button>
        <button role="tab" aria-selected={modo === 'registro'} onClick={() => setModo('registro')}>
          Crear cuenta
        </button>
      </div>
      <form onSubmit={(e) => void enviar(e)}>
        {modo === 'registro' && (
          <>
            <label>
              Nombre
              <input value={nombre} onChange={(e) => setNombre(e.target.value)} required maxLength={120} />
            </label>
            <label>
              Tipo de cuenta
              <select value={rol} onChange={(e) => setRol(e.target.value as 'agricultor' | 'empresa')}>
                <option value="agricultor">Agricultor</option>
                <option value="empresa">Empresa</option>
              </select>
            </label>
          </>
        )}
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
        </label>
        <label>
          Contraseña
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={modo === 'registro' ? 12 : 1}
            autoComplete={modo === 'registro' ? 'new-password' : 'current-password'}
          />
        </label>
        {modo === 'registro' && <small>Mínimo 12 caracteres.</small>}
        <button type="submit">{modo === 'ingresar' ? 'Ingresar' : 'Crear cuenta'}</button>
      </form>
      {mensaje && <p className="ok">{mensaje}</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
