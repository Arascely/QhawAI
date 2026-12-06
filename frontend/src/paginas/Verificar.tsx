import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api';

export function PaginaVerificar() {
  const [parametros] = useSearchParams();
  const [estado, setEstado] = useState<'verificando' | 'ok' | 'error'>('verificando');

  useEffect(() => {
    const token = parametros.get('token');
    if (!token) {
      setEstado('error');
      return;
    }
    api('/auth/verificar-email', { method: 'POST', body: JSON.stringify({ token }) })
      .then(() => setEstado('ok'))
      .catch(() => setEstado('error'));
  }, [parametros]);

  return (
    <section className="tarjeta">
      {estado === 'verificando' && <p>Verificando…</p>}
      {estado === 'ok' && (
        <p className="ok">
          Email verificado. <Link to="/ingresar">Ingresa</Link> para continuar.
        </p>
      )}
      {estado === 'error' && <p className="error">El enlace no es válido o ya venció.</p>}
    </section>
  );
}
