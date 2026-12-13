// Único punto de acceso a los datos. Las páginas NUNCA importan mock.ts directamente.
// Para conectar los resultados reales del modelo, cambia solo la siguiente importación, por
// ejemplo por un JSON exportado del notebook con la forma de `ResultadosModelo`:
//   import resultados from './resultados.json'
import { resultadosDemo as resultados } from './mock'
import type { Estacion, Mes, Modelo, Prediccion, RegistroMensual } from './tipos'

export const esDemo = resultados.esDemo
export const periodo = resultados.periodo
export const modelos: Modelo[] = resultados.modelos

// ── Estaciones (el administrador puede editarlas; los cambios se guardan en el navegador) ──
const CLAVE_ESTACIONES = 'qhawai.estaciones'
type CambiosEstacion = Partial<Pick<Estacion, 'nombre' | 'provincia' | 'distrito' | 'altitud' | 'activa'>>

function cambiosGuardados(): Record<string, CambiosEstacion> {
  try {
    return JSON.parse(localStorage.getItem(CLAVE_ESTACIONES) ?? '{}')
  } catch {
    return {}
  }
}

export function estaciones(): Estacion[] {
  const cambios = cambiosGuardados()
  return resultados.estaciones.map(e => ({ ...e, ...cambios[e.codigo] }))
}

export function estacionesActivas(): Estacion[] {
  return estaciones().filter(e => e.activa)
}

export function guardarEstacion(codigo: string, cambios: CambiosEstacion): void {
  const todos = cambiosGuardados()
  todos[codigo] = { ...todos[codigo], ...cambios }
  localStorage.setItem(CLAVE_ESTACIONES, JSON.stringify(todos))
}

export function restablecerEstaciones(): void {
  localStorage.removeItem(CLAVE_ESTACIONES)
}

// ── Modelos ──
export function modeloPorId(id: string): Modelo {
  return modelos.find(m => m.id === id) ?? modelos[0]
}

/** El mejor modelo (sin contar la línea base) según ROC-AUC. */
export function mejorModelo(): Modelo {
  return [...modelos].filter(m => m.tipo !== 'linea_base').sort((a, b) => (b.metricas.rocAuc ?? 0) - (a.metricas.rocAuc ?? 0))[0]
}

// ── Predicciones ──
export function mesesPronosticados(): Mes[] {
  return [...new Set(resultados.predicciones.map(p => p.mesObjetivo))].sort()
}

export function ultimoMesPronosticado(): Mes {
  return mesesPronosticados().at(-1)!
}

export function prediccion(codigo: string, mesObjetivo: Mes, modelo: string): Prediccion | undefined {
  return resultados.predicciones.find(p => p.codigo === codigo && p.mesObjetivo === mesObjetivo && p.modelo === modelo)
}

export type Nivel = 'bajo' | 'medio' | 'alto'

/** Semáforo: alto si la probabilidad alcanza el umbral del modelo; medio desde `umbralMedio`. */
export function nivel(probabilidad: number, modelo: Modelo): Nivel {
  if (probabilidad >= modelo.umbral) return 'alto'
  if (probabilidad >= resultados.umbralMedio) return 'medio'
  return 'bajo'
}

export function esSequia(p: Prediccion | undefined, modelo: Modelo): boolean {
  return !!p && p.probabilidad >= modelo.umbral
}

// ── Series mensuales ──
export function serie(codigo: string, desde?: Mes, hasta?: Mes): RegistroMensual[] {
  return resultados.series.filter(r => r.codigo === codigo && (!desde || r.mes >= desde) && (!hasta || r.mes <= hasta))
}

export function aniosDisponibles(): number[] {
  const desde = Number(periodo.desde.slice(0, 4))
  const hasta = Number(periodo.hasta.slice(0, 4))
  return Array.from({ length: hasta - desde + 1 }, (_, i) => desde + i)
}

// ── Formato ──
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

export function nombreMes(mes: Mes, corto = false): string {
  const [anio, m] = mes.split('-').map(Number)
  const nombre = corto ? MESES[m - 1].slice(0, 3) : MESES[m - 1]
  return `${nombre.charAt(0).toUpperCase()}${nombre.slice(1)} ${anio}`
}

export const porcentaje = (v: number) => `${Math.round(v * 100)} %`
export const decimal = (v: number | undefined | null, d = 2) => (v === undefined || v === null ? '—' : v.toFixed(d).replace('.', ','))
