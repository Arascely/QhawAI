import { GRADIENTE_LEYENDA, OPACIDAD_CONFIANZA, colorRiesgo } from '../colores';
import type { MetadatosCapa } from '../api';

export function Leyenda({ metadatos }: { metadatos: MetadatosCapa | null }) {
  return (
    <aside className="leyenda" aria-label="Leyenda">
      <h3>Riesgo de sequía (mes t+1)</h3>
      <div className="gradiente" style={{ background: GRADIENTE_LEYENDA }} data-testid="gradiente-riesgo" />
      <div className="escala">
        <span>0 %</span>
        <span>50 %</span>
        <span>100 %</span>
      </div>
      <ul className="niveles">
        <li><i style={{ background: colorRiesgo(0.15) }} /> Bajo</li>
        <li><i style={{ background: colorRiesgo(0.5) }} /> Vigilancia (≥ umbral del modelo)</li>
        <li><i style={{ background: colorRiesgo(0.85) }} /> Alerta (≥ 70 %)</li>
      </ul>
      <h3>Confianza</h3>
      <ul className="niveles">
        {(['alta', 'media', 'baja'] as const).map((c) => (
          <li key={c}>
            <i style={{ background: colorRiesgo(0.7), opacity: OPACIDAD_CONFIANZA[c] }} />
            {c === 'alta' ? 'Alta (≤ 15 km de una estación)' : c === 'media' ? 'Media (≤ 35 km)' : 'Baja (> 35 km)'}
          </li>
        ))}
      </ul>
      {metadatos && (
        <p className="meta">
          {metadatos.estado === 'ok'
            ? `Mes objetivo ${metadatos.fecha_objetivo} · modelo ${metadatos.modelo_version} · ${metadatos.metodo}`
            : metadatos.estado === 'insuficiente'
              ? 'Datos insuficientes para interpolar (menos de 3 estaciones).'
              : 'Aún no hay predicciones.'}
          {metadatos.enso && metadatos.enso.condicion !== 'neutral' && (
            <strong> · Ajuste El Niño ×{metadatos.enso.factor}</strong>
          )}
        </p>
      )}
    </aside>
  );
}
