// Único punto de acceso a los datos. Las páginas NUNCA importan resultados.json directamente.
// - resultados.json: evaluación del notebook (métricas, matriz, ROC, predicciones 1993-2025).
//   Para actualizarlo: .venv/Scripts/python scripts/convertir_resultados.py
// - En modo API, `incorporarDatosApi` agrega encima lo que viene del backend: estaciones,
//   predicción del mes, escenarios t+2/t+3 y meses nuevos ya verificados (ver backend/datosApi.ts).
import datos from './resultados.json'
import type { Conjunto, Estacion, Mes, Modelo, Prediccion, ResultadosModelo } from './tipos'

const resultados = datos as ResultadosModelo

export const esDemo = resultados.esDemo
export const origen = resultados.origen
export const umbral = resultados.umbral
export const variables = resultados.variables
export const division = resultados.division
export const modelos: Modelo[] = resultados.modelos
export const matrizPrueba = resultados.matrizPrueba
export const rocPrueba = resultados.rocPrueba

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

let listaEstaciones: Estacion[] = resultados.estaciones

export function estaciones(): Estacion[] {
  const cambios = cambiosGuardados()
  return listaEstaciones.map(e => ({ ...e, ...cambios[e.codigo] }))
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
/** El modelo cuyas predicciones muestra la app (lo decide el notebook). */
export const modeloFinal: Modelo = modelos.find(m => m.id === resultados.modeloFinal)!
export const persistencia: Modelo | undefined = modelos.find(m => m.id === 'persistencia')

export const NOMBRE_CONJUNTO: Record<Conjunto, string> = {
  entrenamiento: 'Entrenamiento', validacion: 'Validación', prueba: 'Prueba',
}

/** Modelos (sin las referencias) cuyo F1 no supera al de persistencia en ese conjunto. */
export function noSuperanPersistencia(conjunto: Conjunto): Modelo[] {
  const base = persistencia?.metricas[conjunto].f1
  if (base === undefined) return []
  return modelos.filter(m => m.tipo !== 'referencia' && (m.metricas[conjunto].f1 ?? 0) <= base)
}

// ── Predicciones (solo del modelo final) ──
let predicciones: Prediccion[] = resultados.predicciones
const clave = (p: Pick<Prediccion, 'codigo' | 'mesObjetivo'>) => `${p.codigo}|${p.mesObjetivo}`
let porClave = new Map(predicciones.map(p => [clave(p), p]))

/** Escenario t+2 / t+3: la lluvia de los meses intermedios se supone igual a la climatología. */
export interface Escenario {
  codigo: string
  fechaBase: Mes
  mesObjetivo: Mes
  horizonte: 2 | 3
  probabilidad: number
}
let listaEscenarios: Escenario[] = []

export function escenarios(codigo: string): Escenario[] {
  const fuente = enModeloMejor() ? capaMejor!.escenarios : listaEscenarios
  return fuente.filter(e => e.codigo === codigo).sort((a, b) => a.horizonte - b.horizonte)
}

// ── Modelo que ve el usuario (ADR-37) ──
// estandar = árbol de decisión (todos los planes); mejor = Random Forest (Agricultor Pro y
// Empresa). El Random Forest solo tiene el pronóstico vigente (con t+2/t+3) del backend; el
// histórico 1993-2025 de la app es del árbol (el notebook solo exportó sus predicciones).
export type RanuraModelo = 'estandar' | 'mejor'

export interface ModeloVista {
  ranura: RanuraModelo
  nombre: string
  umbral: number
  version: string | null
  /** F1 en prueba (2020-2025): del notebook para el árbol (v1 = notebook) y del backend para el de pago. */
  f1Prueba: number | null
}

interface CapaMejor {
  nombre: string
  umbral: number
  version: string | null
  f1Prueba: number | null
  porClave: Map<string, Prediccion>
  escenarios: Escenario[]
}

let ranura: RanuraModelo = 'estandar'
let capaMejor: CapaMejor | null = null

const enModeloMejor = () => ranura === 'mejor' && capaMejor !== null

export const ranuraActiva = (): RanuraModelo => (enModeloMejor() ? 'mejor' : 'estandar')
export const hayModeloMejor = () => capaMejor !== null

export function usarRanura(nueva: RanuraModelo): void {
  ranura = nueva
}

/** Guarda el pronóstico del modelo de pago que devuelve GET /predicciones?ranura=mejor. */
export function incorporarModeloMejor(datos: { nombre: string; umbral: number; version: string | null; f1Prueba: number | null; predicciones: Prediccion[]; escenarios: Escenario[] }): void {
  capaMejor = { ...datos, porClave: new Map(datos.predicciones.map(p => [clave(p), p])) }
}

export function modeloActivo(): ModeloVista {
  if (enModeloMejor()) {
    return { ranura: 'mejor', nombre: capaMejor!.nombre, umbral: capaMejor!.umbral, version: capaMejor!.version,
      f1Prueba: capaMejor!.f1Prueba }
  }
  return { ranura: 'estandar', nombre: modeloFinal.nombre, umbral: resultados.umbral, version: null,
    f1Prueba: modeloFinal.metricas.prueba.f1 ?? null }
}

/** Agrega los datos del backend; las predicciones del API reemplazan a las del notebook del mismo mes. */
export function incorporarDatosApi(datos: { estaciones: Estacion[]; predicciones: Prediccion[]; escenarios: Escenario[] }): void {
  if (datos.estaciones.length) listaEstaciones = datos.estaciones
  const mezcla = new Map(predicciones.map(p => [clave(p), p]))
  for (const p of datos.predicciones) mezcla.set(clave(p), p)
  predicciones = [...mezcla.values()]
  porClave = mezcla
  listaEscenarios = datos.escenarios
}

export function mesesPronosticados(): Mes[] {
  const fuente = enModeloMejor() ? [...capaMejor!.porClave.values()] : predicciones
  return [...new Set(fuente.map(p => p.mesObjetivo))].sort()
}

export function ultimoMesPronosticado(): Mes {
  return mesesPronosticados().at(-1)!
}

export function prediccion(codigo: string, mesObjetivo: Mes): Prediccion | undefined {
  return (enModeloMejor() ? capaMejor!.porClave : porClave).get(`${codigo}|${mesObjetivo}`)
}

export type Nivel = 'bajo' | 'medio' | 'alto'

/** Semáforo: alto si la probabilidad alcanza el umbral del modelo que se ve; medio desde `umbralMedio`. */
export function nivel(probabilidad: number, umbralModelo = modeloActivo().umbral): Nivel {
  if (probabilidad >= umbralModelo) return 'alto'
  if (probabilidad >= resultados.umbralMedio) return 'medio'
  return 'bajo'
}

export const umbralMedio = resultados.umbralMedio

export function esSequia(p: Prediccion | undefined): boolean {
  return !!p && p.probabilidad >= modeloActivo().umbral
}

// ── Serie histórica por estación: SPI-3 del mes y lo que el modelo predijo para ese mes ──
export interface RegistroMensual {
  mes: Mes
  spi3: number | null
  /** Sequía observada en este mes (SPI-3 ≤ −1). */
  sequia: boolean | null
  /** Probabilidad que el modelo dio a este mes (pronosticado un mes antes). */
  probabilidad: number | null
}

export function serie(codigo: string, desde?: Mes, hasta?: Mes): RegistroMensual[] {
  const meses = new Map<Mes, RegistroMensual>()
  const registro = (mes: Mes) => meses.get(mes) ?? meses.set(mes, { mes, spi3: null, sequia: null, probabilidad: null }).get(mes)!
  for (const p of predicciones) {
    if (p.codigo !== codigo) continue
    if (p.spi3 !== null) {
      const previo = registro(mesAnterior(p.mesObjetivo))
      previo.spi3 = p.spi3
      previo.sequia = p.spi3 <= -1
    }
    const objetivo = registro(p.mesObjetivo)
    objetivo.probabilidad = p.probabilidad
    if (p.observado !== null) objetivo.sequia = p.observado
  }
  return [...meses.values()]
    .filter(r => (!desde || r.mes >= desde) && (!hasta || r.mes <= hasta))
    .sort((a, b) => a.mes.localeCompare(b.mes))
}

export function aniosDisponibles(): number[] {
  const meses = predicciones.map(p => mesAnterior(p.mesObjetivo)).sort()
  const desde = Number(meses[0].slice(0, 4))
  const hasta = Number(meses.at(-1)!.slice(0, 4))
  return Array.from({ length: hasta - desde + 1 }, (_, i) => desde + i)
}

// ── Formato ──
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

export function mesAnterior(mes: Mes): Mes {
  const [anio, m] = mes.split('-').map(Number)
  return m === 1 ? `${anio - 1}-12` : `${anio}-${String(m - 1).padStart(2, '0')}`
}

export function nombreMes(mes: Mes, corto = false): string {
  const [anio, m] = mes.split('-').map(Number)
  const nombre = corto ? MESES[m - 1].slice(0, 3) : MESES[m - 1]
  return `${nombre.charAt(0).toUpperCase()}${nombre.slice(1)} ${anio}`
}

export const porcentaje = (v: number) => `${Math.round(v * 100)} %`
export const decimal = (v: number | undefined | null, d = 2) => (v === undefined || v === null ? '—' : v.toFixed(d).replace('.', ','))
