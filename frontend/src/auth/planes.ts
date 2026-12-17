// Planes de suscripción: espejo de db/seed/planes.json (mismos códigos, nombres y precios).
// Mientras el frontend no se conecte al backend, el plan de cada cuenta vive en la auth simulada.

export type CodigoPlan = 'gratis' | 'agri_basico' | 'agri_pro' | 'empresa'

export interface Plan {
  codigo: CodigoPlan
  nombre: string
  precioCentimos: number // por mes, en céntimos de sol
}

export const PLANES: Plan[] = [
  { codigo: 'gratis', nombre: 'Gratis', precioCentimos: 0 },
  { codigo: 'agri_basico', nombre: 'Agricultor Básico', precioCentimos: 500 },
  { codigo: 'agri_pro', nombre: 'Agricultor Pro', precioCentimos: 1500 },
  { codigo: 'empresa', nombre: 'Empresa', precioCentimos: 15000 },
]

export function planPorCodigo(codigo: CodigoPlan | undefined): Plan {
  return PLANES.find(p => p.codigo === codigo) ?? PLANES[0]
}

export const esDePago = (codigo: CodigoPlan | undefined) => planPorCodigo(codigo).precioCentimos > 0

/** La capa satelital del mapa es exclusiva de los planes de pago. */
export const tieneSatelite = esDePago

/** Planes con la capacidad `modelo_mejor` (db/seed/planes.json): eligen el Random Forest. */
export const tieneModeloMejor = (codigo: CodigoPlan | undefined) => codigo === 'agri_pro' || codigo === 'empresa'

export function precioPlan(plan: Plan): string {
  return plan.precioCentimos === 0 ? 'S/ 0' : `S/ ${(plan.precioCentimos / 100).toFixed(2)} al mes`
}
