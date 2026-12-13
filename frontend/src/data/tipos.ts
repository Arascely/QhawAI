// Forma de los resultados que muestra la app. El notebook (o el backend) debe producir un
// objeto con esta misma forma para reemplazar los datos de demostración (ver README).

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

/** Un mes de una estación: lluvia total (mm) y SPI-3. `null` = mes no válido (< 90 % de días). */
export interface RegistroMensual {
  codigo: string
  mes: Mes
  lluvia: number | null
  spi3: number | null
}

export type TipoModelo = 'linea_base' | 'principal' | 'extension'
export type NombreMetrica = 'rocAuc' | 'exactitudBalanceada' | 'f1' | 'recall' | 'precision'

export interface Modelo {
  id: string
  nombre: string
  tipo: TipoModelo
  descripcion: string
  /** Umbral de decisión elegido en validación (probabilidad ≥ umbral → sequía). */
  umbral: number
  /** Métricas en el conjunto de prueba (2020-2025). */
  metricas: Partial<Record<NombreMetrica, number>>
  /** Qué métricas ya vienen del notebook (las demás son de demostración). */
  metricasReales: NombreMetrica[]
  /** Matriz de confusión en prueba: [VN, FP, FN, VP]. */
  matriz?: [number, number, number, number]
  /** Puntos de la curva ROC: [tasa de falsos positivos, tasa de verdaderos positivos]. */
  roc?: [number, number][]
}

/** Probabilidad de sequía (SPI-3 ≤ −1) en el mes objetivo t+1, por estación y modelo. */
export interface Prediccion {
  codigo: string
  modelo: string // Modelo.id
  mesObjetivo: Mes // t+1
  probabilidad: number // 0..1
  /** Lo que pasó realmente (si el mes ya ocurrió): true = hubo sequía. */
  observado: boolean | null
}

export interface ResultadosModelo {
  esDemo: boolean
  generadoEl: string
  periodo: { desde: Mes; hasta: Mes }
  /** Límite inferior del nivel "medio" del semáforo; el nivel "alto" empieza en el umbral del modelo. */
  umbralMedio: number
  estaciones: Estacion[]
  modelos: Modelo[]
  series: RegistroMensual[]
  predicciones: Prediccion[]
}

export type Rol = 'admin' | 'usuario'

export interface UsuarioPrueba {
  nombre: string
  correo: string
  contrasena: string
  rol: Rol
}
