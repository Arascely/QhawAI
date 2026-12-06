import { useEffect, useState, type FormEvent } from 'react';
import { api, ErrorApi } from '../api';
import { useSesion } from '../sesion';

interface EstadoRanura {
  ranura: string;
  asignada: string | null;
  sincronizado: boolean;
  error: string | null;
}

interface MetricasNegocio {
  suscriptores_activos: Record<string, number>;
  mrr_centimos: number;
  meses: { mes: string; ingresos_centimos: number; altas: number; vencidas: number }[];
}

export function PaginaPanelOwner() {
  const { perfil } = useSesion();
  const [ranuras, setRanuras] = useState<EstadoRanura[]>([]);
  const [negocio, setNegocio] = useState<MetricasNegocio | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [mesEnso, setMesEnso] = useState('');
  const [condicion, setCondicion] = useState('neutral');

  const cargar = () => {
    api<EstadoRanura[]>('/admin/modelo').then(setRanuras).catch(() => setRanuras([]));
    api<MetricasNegocio>('/admin/negocio/metricas').then(setNegocio).catch(() => setNegocio(null));
  };
  useEffect(cargar, []);

  if (perfil?.rol !== 'owner') return <p className="error">Solo el owner puede ver este panel.</p>;

  async function subirCsv(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    try {
      const r = await api<{ filas_insertadas: number; filas_rechazadas: number; predicciones: string }>('/admin/datos', {
        method: 'POST',
        body: datos,
      });
      setMensaje(`Carga lista: ${r.filas_insertadas} filas nuevas, ${r.filas_rechazadas} rechazadas, predicciones ${r.predicciones}.`);
    } catch (e) {
      setMensaje(e instanceof ErrorApi ? e.message : String(e));
    }
  }

  async function guardarEnso(evento: FormEvent) {
    evento.preventDefault();
    try {
      const r = await api<{ predicciones_actualizadas: number }>(`/admin/enso/${mesEnso}`, {
        method: 'PUT',
        body: JSON.stringify({ condicion }),
      });
      setMensaje(`ENSO guardado; ${r.predicciones_actualizadas} predicciones recalculadas.`);
    } catch (e) {
      setMensaje(e instanceof ErrorApi ? e.message : String(e));
    }
  }

  return (
    <section className="panel">
      <h1>Panel del owner</h1>
      {mensaje && <p className="ok">{mensaje}</p>}
      <div className="rejilla">
        <article className="tarjeta">
          <h2>Modelos por ranura</h2>
          <table>
            <thead>
              <tr><th>Ranura</th><th>Versión</th><th>Estado</th></tr>
            </thead>
            <tbody>
              {ranuras.map((r) => (
                <tr key={r.ranura}>
                  <td>{r.ranura}</td>
                  <td>{r.asignada ?? '—'}</td>
                  <td>{r.error ? `caído: ${r.error}` : r.sincronizado ? 'sincronizado' : 'desincronizado'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>
        <article className="tarjeta">
          <h2>Negocio</h2>
          {negocio ? (
            <>
              <p>MRR: S/ {(negocio.mrr_centimos / 100).toFixed(2)}</p>
              <p>Suscriptores: {Object.entries(negocio.suscriptores_activos).map(([k, v]) => `${k}: ${v}`).join(' · ') || 'ninguno'}</p>
              <ul>
                {negocio.meses.map((m) => (
                  <li key={m.mes}>{m.mes}: S/ {(m.ingresos_centimos / 100).toFixed(2)} · altas {m.altas} · vencidas {m.vencidas}</li>
                ))}
              </ul>
            </>
          ) : (
            <p>Sin datos.</p>
          )}
        </article>
        <article className="tarjeta">
          <h2>Cargar datos SENAMHI (CSV)</h2>
          <form onSubmit={(e) => void subirCsv(e)}>
            <input type="file" name="archivo" accept=".csv,text/csv" required />
            <button type="submit">Subir</button>
          </form>
        </article>
        <article className="tarjeta">
          <h2>Estado ENSO (ICEN – ENFEN)</h2>
          <form onSubmit={(e) => void guardarEnso(e)}>
            <input type="month" value={mesEnso} onChange={(e) => setMesEnso(e.target.value)} required />
            <select value={condicion} onChange={(e) => setCondicion(e.target.value)}>
              <option value="neutral">Neutral</option>
              <option value="nino_debil">El Niño débil</option>
              <option value="nino_moderado">El Niño moderado</option>
              <option value="nino_fuerte">El Niño fuerte</option>
            </select>
            <button type="submit">Guardar</button>
          </form>
        </article>
      </div>
    </section>
  );
}
