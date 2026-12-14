// ⚠ DATOS DE DEMOSTRACIÓN — único archivo de datos de la app.
// Para usar los resultados reales del modelo, reemplaza `resultadosDemo` por un objeto con la
// misma forma (ver tipos.ts y el README del frontend) y cambia la importación en fuente.ts.
//
// Lo REAL de este archivo: códigos y nombres de las 12 estaciones SENAMHI, los modelos del
// proyecto y las métricas marcadas en `metricasReales` (resultados de referencia del notebook).
// Lo SIMULADO: coordenadas aproximadas, lluvia, SPI-3, probabilidades y el resto de métricas.

import type { Estacion, Modelo, Prediccion, RegistroMensual, ResultadosModelo, UsuarioPrueba } from './tipos'

const estaciones: Estacion[] = [
  { codigo: '000660', nombre: 'Huanta', provincia: 'Huanta', distrito: 'Luricocha', lat: -12.91133, lon: -74.28324, altitud: 2485, activa: true },
  { codigo: '000663', nombre: 'La Quinua', provincia: 'Huamanga', distrito: 'Quinua', lat: -13.05547, lon: -74.14158, altitud: 3215, activa: true },
  { codigo: '000664', nombre: 'Wayllapampa', provincia: 'Huamanga', distrito: 'Pacaycasa', lat: -13.0765, lon: -74.2165, altitud: 2470, activa: true },
  { codigo: '000665', nombre: 'Huancapi', provincia: 'Víctor Fajardo', distrito: 'Huancapi', lat: -13.749, lon: -74.06811, altitud: 3117, activa: true },
  { codigo: '000736', nombre: 'Puquio', provincia: 'Lucanas', distrito: 'Puquio', lat: -14.69928, lon: -74.1316, altitud: 3176, activa: true },
  { codigo: '000743', nombre: 'Coracora', provincia: 'Parinacochas', distrito: 'Coracora', lat: -15.01194, lon: -73.77945, altitud: 3149, activa: true },
  { codigo: '000792', nombre: 'Paucaray', provincia: 'Sucre', distrito: 'Santiago de Paucaray', lat: -14.0439, lon: -73.63862, altitud: 3232, activa: true },
  { codigo: '006205', nombre: 'San Pedro de Cachi', provincia: 'Huamanga', distrito: 'Santiago de Pischa', lat: -13.08742, lon: -74.39067, altitud: 3247, activa: true },
  { codigo: '151602', nombre: 'Huac-Huas', provincia: 'Lucanas', distrito: 'Huac-Huas', lat: -14.13236, lon: -74.94104, altitud: 3180, activa: true },
  { codigo: '156211', nombre: 'Vilcashuamán', provincia: 'Vilcas Huamán', distrito: 'Vilcas Huamán', lat: -13.66881, lon: -73.95239, altitud: 3518, activa: true },
  { codigo: '156218', nombre: 'Huancasancos', provincia: 'Huanca Sancos', distrito: 'Sancos', lat: -13.91694, lon: -74.33361, altitud: 3440, activa: true },
  { codigo: '157200', nombre: 'Llauta', provincia: 'Lucanas', distrito: 'Llauta', lat: -14.24659, lon: -74.92549, altitud: 2569, activa: true },
]

const ROC_DEMO: Record<string, [number, number][]> = {
  logistica: [[0, 0], [0.05, 0.55], [0.1, 0.72], [0.2, 0.84], [0.35, 0.92], [0.6, 0.97], [1, 1]],
  mlp: [[0, 0], [0.06, 0.5], [0.12, 0.68], [0.22, 0.8], [0.38, 0.9], [0.62, 0.96], [1, 1]],
  arbol: [[0, 0], [0.08, 0.45], [0.16, 0.62], [0.28, 0.75], [0.45, 0.86], [0.7, 0.94], [1, 1]],
  random_forest: [[0, 0], [0.05, 0.52], [0.11, 0.7], [0.21, 0.82], [0.36, 0.91], [0.61, 0.97], [1, 1]],
  persistencia: [[0, 0], [0.12, 0.64], [1, 1]],
}

const modelos: Modelo[] = [
  {
    id: 'persistencia', nombre: 'Persistencia (línea base)', tipo: 'linea_base', umbral: 0.5,
    descripcion: 'Predice para t+1 el mismo estado de t: si hoy hay sequía, mañana también.',
    metricas: { f1: 0.61, rocAuc: 0.76, exactitudBalanceada: 0.76 }, metricasReales: ['f1'],
    matriz: [445, 38, 33, 58], roc: ROC_DEMO.persistencia,
  },
  {
    id: 'logistica', nombre: 'Regresión logística', tipo: 'principal', umbral: 0.38,
    descripcion: 'Modelo final: lineal, interpretable y con el mejor ROC-AUC.',
    metricas: { f1: 0.63, rocAuc: 0.91, exactitudBalanceada: 0.82 }, metricasReales: ['f1', 'rocAuc'],
    matriz: [440, 43, 28, 63], roc: ROC_DEMO.logistica,
  },
  {
    id: 'mlp', nombre: 'Red neuronal MLP', tipo: 'principal', umbral: 0.41,
    descripcion: 'Perceptrón multicapa (MLPClassifier).',
    metricas: { f1: 0.62, rocAuc: 0.89, exactitudBalanceada: 0.81 }, metricasReales: ['f1'],
    matriz: [438, 45, 29, 62], roc: ROC_DEMO.mlp,
  },
  {
    id: 'arbol', nombre: 'Árbol de decisión', tipo: 'principal', umbral: 0.45,
    descripcion: 'Reglas fáciles de leer; no supera a la persistencia en F1.',
    metricas: { f1: 0.61, rocAuc: 0.84, exactitudBalanceada: 0.79 }, metricasReales: ['f1'],
    matriz: [436, 47, 32, 59], roc: ROC_DEMO.arbol,
  },
  {
    id: 'random_forest', nombre: 'Random Forest (extensión)', tipo: 'extension', umbral: 0.4,
    descripcion: 'Extensión mínima fuera de los 3 modelos del sílabo.',
    metricas: { f1: 0.62, rocAuc: 0.9, exactitudBalanceada: 0.81 }, metricasReales: [],
    matriz: [441, 42, 30, 61], roc: ROC_DEMO.random_forest,
  },
]

// ── Series y predicciones simuladas (deterministas) ──────────────────────────────────────

const DESDE = 1993
const HASTA = 2025
const LLUVIA_BASE = [130, 140, 120, 50, 15, 5, 5, 8, 20, 40, 60, 100] // mm típicos por mes
const mesTexto = (anio: number, mes: number) => `${anio}-${String(mes).padStart(2, '0')}`

function aleatorio(semilla: number) {
  let a = semilla >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function seriesDeEstacion(codigo: string, indice: number): RegistroMensual[] {
  const azar = aleatorio(1000 + indice)
  const factor = 0.7 + 0.6 * azar()
  let anomalia = 1
  const lluvias: (number | null)[] = []
  for (let anio = DESDE; anio <= HASTA; anio++) {
    for (let mes = 1; mes <= 12; mes++) {
      anomalia = 0.65 * anomalia + 0.35 * Math.exp((azar() - 0.5) * 1.6)
      const valor = LLUVIA_BASE[mes - 1] * factor * anomalia
      lluvias.push(azar() < 0.025 ? null : Math.round(valor * 10) / 10)
    }
  }
  // SPI-3 aproximado: suma de 3 meses, log, estandarizada por mes calendario con 1993-2014.
  const sumas = lluvias.map((_, i) => (i < 2 || lluvias.slice(i - 2, i + 1).some(v => v === null)
    ? null : Math.log1p(lluvias[i]! + lluvias[i - 1]! + lluvias[i - 2]!)))
  const estadisticas = Array.from({ length: 12 }, (_, m) => {
    const muestra = sumas.filter((v, i) => v !== null && i % 12 === m && i < (2014 - DESDE + 1) * 12) as number[]
    const media = muestra.reduce((a, b) => a + b, 0) / muestra.length
    const desvio = Math.sqrt(muestra.reduce((a, b) => a + (b - media) ** 2, 0) / muestra.length) || 1
    return { media, desvio }
  })
  return lluvias.map((lluvia, i) => {
    const s = sumas[i]
    const spi3 = s === null ? null : Math.max(-3, Math.min(3, Math.round(((s - estadisticas[i % 12].media) / estadisticas[i % 12].desvio) * 100) / 100))
    return { codigo, mes: mesTexto(DESDE + Math.floor(i / 12), (i % 12) + 1), lluvia, spi3 }
  })
}

const series = estaciones.flatMap((e, i) => seriesDeEstacion(e.codigo, i))

function prediccionesDemo(): Prediccion[] {
  const salida: Prediccion[] = []
  const desplazamiento: Record<string, number> = { logistica: 0, mlp: 0.1, arbol: 0.25, random_forest: 0.05 }
  estaciones.forEach((e, k) => {
    const serie = series.filter(r => r.codigo === e.codigo)
    const azar = aleatorio(5000 + k)
    // Prueba 2020-2025 (t) → predicción del mes t+1, más el pronóstico de enero de 2026.
    for (let i = serie.findIndex(r => r.mes === '2020-01'); i < serie.length; i++) {
      const spi = serie[i].spi3
      if (spi === null) continue
      const [anio, mes] = serie[i].mes.split('-').map(Number)
      const mesObjetivo = mes === 12 ? mesTexto(anio + 1, 1) : mesTexto(anio, mes + 1)
      const siguiente = serie[i + 1]?.spi3
      const observado = siguiente === undefined || siguiente === null ? null : siguiente <= -1
      salida.push({ codigo: e.codigo, modelo: 'persistencia', mesObjetivo, probabilidad: spi <= -1 ? 0.95 : 0.05, observado })
      for (const [modelo, sesgo] of Object.entries(desplazamiento)) {
        const z = -1.9 * spi - 1.6 + sesgo + (azar() - 0.5) * (0.6 + sesgo)
        salida.push({ codigo: e.codigo, modelo, mesObjetivo, probabilidad: Math.round(1000 / (1 + Math.exp(-z))) / 1000, observado })
      }
    }
  })
  return salida
}

export const resultadosDemo: ResultadosModelo = {
  esDemo: true,
  generadoEl: '2026-12-12',
  periodo: { desde: '1993-01', hasta: '2025-12' },
  umbralMedio: 0.25,
  estaciones,
  modelos,
  series,
  predicciones: prediccionesDemo(),
}

/** Usuarios de prueba (autenticación simulada en el navegador; no usar contraseñas reales). */
export const usuariosPrueba: UsuarioPrueba[] = [
  { nombre: 'Administrador Qhawai', correo: 'admin@qhawai.pe', contrasena: 'Admin2026', rol: 'admin' },
  { nombre: 'Técnico de campo', correo: 'usuario@qhawai.pe', contrasena: 'Usuario2026', rol: 'usuario' },
]
