// Forma de `resultados.json`, que genera scripts/convertir_resultados.py a partir del JSON
// oficial del notebook (ml-service/models/resultados_modelo.json). Ver README del frontend.

/** Mes en formato 'AAAA-MM'. */
export type Mes = string

export interface Estacion {
  codigo: string // código SENAMHI, siempre como texto (ceros a la izquierda)
  nombre: string
  provincia: string
  distrito: string
  lat: number
  lon: number
  altitud: number // m s. n. m.
  activa: boolean
}

/** referencia = línea base; silabo = modelo del curso; extension = fuera del sílabo. */
export type TipoModelo = 'referencia' | 'silabo' | 'extension'
export type Conjunto = 'entrenamiento' | 'validacion' | 'prueba'
export type NombreMetrica =
  | 'exactitud' | 'error' | 'exactitudBalanceada' | 'precision' | 'recall' | 'f1' | 'rocAuc' | 'logLoss'

export interface Modelo {
  id: string
  nombre: string
  tipo: TipoModelo
  /** Métricas por conjunto. Las que el notebook no calculó (p. ej. ROC-AUC de persistencia) no vienen. */
  metricas: Record<Conjunto, Partial<Record<NombreMetrica, number>>>
}

/** Predicción del modelo final para una estación: probabilidad de sequía (SPI-3 ≤ −1) en t+1. */
export interface Prediccion {
  codigo: string
  mesObjetivo: Mes // t+1
  probabilidad: number // 0..1
  /** Lo que pasó en t+1: true = hubo sequía; null = todavía no ocurre (pronóstico). */
  observado: boolean | null
  /** SPI-3 del mes t (el último dato que vio el modelo); null si el backend no lo envía. */
  spi3: number | null
  conjunto: Conjunto | 'pronostico'
}

export interface ResultadosModelo {
  esDemo: boolean
  origen: { archivo: string; sha256: string; convertidoEl: string }
  proyecto: string
  fuente: string
  objetivo: string
  /** id del modelo cuyas predicciones muestra la app. */
  modeloFinal: string
  /** Umbral de decisión del modelo final, elegido en validación. */
  umbral: number
  /** Límite inferior del nivel «medio» del semáforo (convención de la interfaz). */
  umbralMedio: number
  variables: string[]
  division: Record<Conjunto, string>
  estaciones: Estacion[]
  modelos: Modelo[]
  /** Matriz de confusión del modelo final en prueba: [VN, FP, FN, VP]. */
  matrizPrueba: [number, number, number, number]
  /** Curva ROC del modelo final en prueba: [tasa de falsos positivos, tasa de verdaderos positivos]. */
  rocPrueba: [number, number][]
  predicciones: Prediccion[]
}

export type Rol = 'admin' | 'usuario'
