// Datos operativos desde el backend (modo API): estaciones, predicción del último mes con sus
// escenarios t+2/t+3, meses nuevos verificados, carga de CSV y reentrenamiento (admin).
import { hayModeloMejor, incorporarDatosApi, incorporarModeloMejor, usarRanura, type Escenario } from '../data/fuente'
import type { Estacion, Prediccion } from '../data/tipos'
import { api } from './api'

interface Resumen {
  fecha_objetivo: string
  probabilidad_modelo: number
  nivel_riesgo: string
}

interface EstacionesGeoJSON {
  features: {
    id: number
    geometry: { coordinates: [number, number] }
    properties: {
      codigo: string; nombre: string; provincia: string; distrito: string; altitud_m: number
      ultimo_spi: { fecha: string; valor: number } | null
      ultima_prediccion: Resumen | null
    }
  }[]
}

interface PrediccionApi {
  estacion_id: number
  fecha_base: string
  fecha_objetivo: string
  probabilidad_modelo: number
  horizonte: number
  sequia_real: boolean | null
}

interface PrediccionesMes {
  fecha_objetivo: string | null
  modelo_version: string | null
  algoritmo?: string | null
  umbral?: number
  f1_prueba?: number | null
  predicciones: PrediccionApi[]
  escenarios: PrediccionApi[]
}

export interface FilaDesempeno {
  estacion_id: number
  estacion: string
  fecha_base: string
  mes: string
  horizonte: number
  es_escenario: boolean
  probabilidad: number
  umbral: number
  predicho: boolean
  real: boolean
  spi3_real: number | null
  acierto: boolean
  modelo_version: string
}

export interface MetricasOperacion {
  n: number
  vp: number; fp: number; vn: number; fn: number
  precision: number | null
  recall: number | null
  f1: number | null
  exactitud_balanceada: number | null
}

export interface Desempeno {
  desde: string
  modelo_version: string | null
  metricas: MetricasOperacion
  metricas_escenarios: Record<'2' | '3', MetricasOperacion>
  filas: FilaDesempeno[]
}

export const obtenerDesempeno = () => api<Desempeno>('/desempeno')

// Se guardan al leer /estaciones para traducir los pronósticos del modelo de pago.
let codigoPorId = new Map<number, string>()
let ultimoSpi = new Map<string, { fecha: string; valor: number } | null>()

/** Lee del backend lo necesario para las páginas de consulta. */
export async function cargarDatosApi(): Promise<{ estaciones: Estacion[]; predicciones: Prediccion[]; escenarios: Escenario[]; modeloVersion: string | null }> {
  const [geo, mes, desempeno] = await Promise.all([
    api<EstacionesGeoJSON>('/estaciones'),
    api<PrediccionesMes>('/predicciones'),
    obtenerDesempeno().catch(() => null),
  ])
  const codigo = new Map(geo.features.map(f => [f.id, f.properties.codigo]))
  codigoPorId = codigo
  const spi = new Map(geo.features.map(f => [f.properties.codigo, f.properties.ultimo_spi]))
  ultimoSpi = spi
  const estaciones: Estacion[] = geo.features.map(f => ({
    codigo: f.properties.codigo, nombre: f.properties.nombre, provincia: f.properties.provincia,
    distrito: f.properties.distrito, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1],
    altitud: f.properties.altitud_m, activa: true,
  }))
  const spiDe = (cod: string, mesBase: string) => {
    const ultimo = spi.get(cod)
    return ultimo && ultimo.fecha === mesBase ? ultimo.valor : null
  }
  const predicciones: Prediccion[] = mes.predicciones.map(p => {
    const cod = codigo.get(p.estacion_id) ?? String(p.estacion_id)
    return { codigo: cod, mesObjetivo: p.fecha_objetivo, probabilidad: p.probabilidad_modelo,
      observado: p.sequia_real, spi3: spiDe(cod, p.fecha_base), conjunto: 'pronostico' }
  })
  // Meses nuevos ya verificados (predicción t+1 frente al SPI-3 real).
  for (const f of desempeno?.filas ?? []) {
    if (f.horizonte !== 1) continue
    predicciones.push({ codigo: codigo.get(f.estacion_id) ?? String(f.estacion_id), mesObjetivo: f.mes,
      probabilidad: f.probabilidad, observado: f.real, spi3: null, conjunto: 'pronostico' })
  }
  const escenarios: Escenario[] = mes.escenarios.map(p => ({
    codigo: codigo.get(p.estacion_id) ?? String(p.estacion_id), fechaBase: p.fecha_base,
    mesObjetivo: p.fecha_objetivo, horizonte: p.horizonte as 2 | 3, probabilidad: p.probabilidad_modelo,
  }))
  return { estaciones, predicciones, escenarios, modeloVersion: mes.modelo_version }
}

/** Pronóstico del modelo de pago (Random Forest, ranura «mejor»). El backend exige el plan. */
export async function cargarModeloMejor(): Promise<void> {
  const mes = await api<PrediccionesMes>('/predicciones?ranura=mejor')
  const cod = (id: number) => codigoPorId.get(id) ?? String(id)
  const spiDe = (c: string, mesBase: string) => {
    const ultimo = ultimoSpi.get(c)
    return ultimo && ultimo.fecha === mesBase ? ultimo.valor : null
  }
  incorporarModeloMejor({
    nombre: mes.algoritmo ?? 'Random Forest',
    umbral: mes.umbral ?? 0.5,
    version: mes.modelo_version,
    f1Prueba: mes.f1_prueba ?? null,
    predicciones: mes.predicciones.map(p => ({ codigo: cod(p.estacion_id), mesObjetivo: p.fecha_objetivo,
      probabilidad: p.probabilidad_modelo, observado: p.sequia_real, spi3: spiDe(cod(p.estacion_id), p.fecha_base),
      conjunto: 'pronostico' })),
    escenarios: mes.escenarios.map(p => ({ codigo: cod(p.estacion_id), fechaBase: p.fecha_base, mesObjetivo: p.fecha_objetivo,
      horizonte: p.horizonte as 2 | 3, probabilidad: p.probabilidad_modelo })),
  })
}

// ── Administración ──
export interface ResumenCarga {
  sha256: string
  duplicado: boolean
  estacion: { id: number; codigo: string; nombre: string }
  nombre_en_archivo: string
  periodo: string
  dias_en_mes: number
  filas_leidas: number
  filas_validas: number
  dias_con_lluvia_valida: number
  dias_sin_dato: number
  minimo_dias_validos: number
  mes_valido: boolean
  precipitacion_mes_mm: number | null
  temp_max_media_c: number | null
  temp_min_media_c: number | null
  humedad_media: number | null
  valores_888: number
  rechazos: { fila: number; motivo: string }[]
  reemplaza: boolean
  origen_previo: string | null
}

export interface ResultadoCarga {
  carga_id: number
  meses_nulos: number
  spi3: Record<string, number> | null
  predicciones_verificadas: number
  predicciones: 'generadas' | 'pendientes' | 'omitidas'
}

const formulario = (archivo: File) => {
  const datos = new FormData()
  datos.append('archivo', archivo)
  return datos
}

export const previsualizarCsv = (archivo: File) =>
  api<ResumenCarga>('/admin/datos/previsualizar', { method: 'POST', body: formulario(archivo) })

export const confirmarCsv = (archivo: File) =>
  api<ResultadoCarga>('/admin/datos', { method: 'POST', body: formulario(archivo) })

export interface ResultadoReentreno {
  version: string
  algoritmo: string
  umbral: number
  metricas: Record<'entrenamiento' | 'validacion' | 'prueba', { f1: number; recall: number; exactitud_balanceada: number; n: number }>
  metricas_activo_prueba: { f1: number } | null
  activo_anterior: string | null
  activado: boolean
  motivo: string
}

export const reentrenar = (ranura: 'estandar' | 'mejor' = 'estandar') =>
  api<ResultadoReentreno>(`/admin/modelos/reentrenar?ranura=${ranura}`, { method: 'POST' })

export const EVENTO_DATOS = 'qhawai:datos'

/** Vuelve a leer el backend y avisa a la app para que se redibuje (tras login o una carga). */
export async function actualizarDatos(): Promise<void> {
  incorporarDatosApi(await cargarDatosApi())
  // Si ya se había leído el Random Forest, se refresca también (p. ej. tras una carga de CSV).
  if (hayModeloMejor()) await cargarModeloMejor().catch(() => usarRanura('estandar'))
  window.dispatchEvent(new Event(EVENTO_DATOS))
}
