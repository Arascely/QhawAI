import { useEffect, useState } from 'react';
import { api, ErrorApi, type Plan, type Zona } from '../api';
import { useSesion } from '../sesion';

const DESCRIPCION: Record<string, string> = {
  zonas_propias: 'Detalle de tu distrito',
  zonas_todas: 'Todos los distritos',
  historico_completo: 'Historial completo',
  modelo_mejor: 'Mejor modelo disponible',
  alertas_sms: 'Alertas por SMS',
  alertas_whatsapp: 'Alertas por WhatsApp',
  api_acceso: 'Acceso por API',
  reportes_pdf: 'Reportes PDF',
};

interface Checkout {
  pago_id: string;
  checkout_url: string;
}

export function PaginaPlanes() {
  const { perfil, refrescar } = useSesion();
  const [planes, setPlanes] = useState<Plan[]>([]);
  const [zonas, setZonas] = useState<Zona[]>([]);
  const [zona, setZona] = useState('');
  const [checkout, setCheckout] = useState<Checkout | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);

  useEffect(() => {
    api<Plan[]>('/planes').then(setPlanes).catch(() => setPlanes([]));
    api<Zona[]>('/zonas')
      .then((z) => {
        setZonas(z);
        setZona(z[0]?.ubigeo ?? '');
      })
      .catch(() => setZonas([]));
  }, []);

  async function suscribirse(plan: Plan) {
    setMensaje(null);
    try {
      const cuerpo = { plan: plan.codigo, zonas: plan.max_zonas === null ? [] : [zona] };
      setCheckout(await api<Checkout>('/suscripciones', { method: 'POST', body: JSON.stringify(cuerpo) }));
    } catch (e) {
      setMensaje(e instanceof ErrorApi ? e.message : String(e));
    }
  }

  async function simularPago() {
    if (!checkout) return;
    // Solo en desarrollo (FakePago): en producción se redirige al checkout del proveedor.
    await api(`/dev/pagos/${checkout.pago_id}/aprobar`, { method: 'POST' });
    await refrescar();
    setCheckout(null);
    setMensaje('Pago aprobado (simulado). Tu plan ya está activo.');
  }

  return (
    <section>
      <h1>Planes</h1>
      {perfil && (
        <label className="selector-zona">
          Mi zona (distrito):
          <select value={zona} onChange={(e) => setZona(e.target.value)}>
            {zonas.map((z) => (
              <option key={z.ubigeo} value={z.ubigeo}>
                {z.provincia} — {z.nombre}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="planes">
        {planes.map((p) => (
          <article key={p.codigo} className={`tarjeta plan ${perfil?.plan === p.codigo ? 'actual' : ''}`}>
            <h2>{p.nombre}</h2>
            <p className="precio">{p.precio_centimos === 0 ? 'Gratis' : `S/ ${(p.precio_centimos / 100).toFixed(0)} al mes`}</p>
            <ul>
              <li>Mapa general de Ayacucho</li>
              {p.capacidades.map((c) => (
                <li key={c}>{DESCRIPCION[c] ?? c}</li>
              ))}
              {p.max_zonas !== null && p.max_zonas > 0 && <li>{p.max_zonas} zona</li>}
            </ul>
            {perfil && p.precio_centimos > 0 && p.roles_permitidos.includes(perfil.rol) && (
              <button onClick={() => void suscribirse(p)} disabled={perfil.plan === p.codigo}>
                {perfil.plan === p.codigo ? 'Plan actual' : 'Suscribirme'}
              </button>
            )}
          </article>
        ))}
      </div>
      {!perfil && <p className="nota">Ingresa para suscribirte.</p>}
      {checkout && (
        <div className="tarjeta">
          <p>Pago pendiente. En producción irías al checkout de Mercado Pago ({checkout.checkout_url}).</p>
          <button onClick={() => void simularPago()}>Simular pago aprobado (desarrollo)</button>
        </div>
      )}
      {mensaje && <p className="ok">{mensaje}</p>}
    </section>
  );
}
