// Escala de riesgo (amarillo → naranja → rojo, tipo YlOrRd) y opacidad por confianza.
import type { Confianza } from './api';

const PARADAS: [number, [number, number, number]][] = [
  [0.0, [255, 255, 204]],
  [0.25, [254, 217, 118]],
  [0.5, [253, 141, 60]],
  [0.7, [227, 26, 28]],
  [1.0, [128, 0, 38]],
];

export function colorRiesgo(riesgo: number): string {
  const r = Math.min(1, Math.max(0, riesgo));
  for (let i = 1; i < PARADAS.length; i++) {
    const [p1, c1] = PARADAS[i - 1];
    const [p2, c2] = PARADAS[i];
    if (r <= p2) {
      const t = (r - p1) / (p2 - p1);
      const c = c1.map((v, k) => Math.round(v + t * (c2[k] - v)));
      return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
    }
  }
  return 'rgb(128, 0, 38)';
}

export const OPACIDAD_CONFIANZA: Record<Confianza, number> = { alta: 0.85, media: 0.6, baja: 0.35 };

export const GRADIENTE_LEYENDA = `linear-gradient(to right, ${PARADAS.map(([p]) => `${colorRiesgo(p)} ${p * 100}%`).join(', ')})`;
