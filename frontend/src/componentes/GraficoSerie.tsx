import { nombreMes } from '../data/fuente'
import type { Mes } from '../data/tipos'

interface Punto {
  mes: Mes
  valor: number | null
}

interface Props {
  datos: Punto[]
  tipo: 'barras' | 'linea'
  unidad: string
  /** Línea de referencia (p. ej. −1 para el SPI-3); los puntos en riesgo se pintan en guindo. */
  umbral?: number
  /** true: riesgo si valor ≥ umbral (probabilidad); false: riesgo si valor ≤ umbral (SPI-3). */
  riesgoSiMayor?: boolean
  /** Eje Y fijo [mínimo, máximo, paso]; si no se da, se calcula. */
  eje?: [number, number, number]
  descripcion: string
}

const ANCHO = 720
const ALTO = 240
const IZQ = 44
const DER = 12
const ARRIBA = 14
const ABAJO = 28

/** Gráfico SVG liviano para series mensuales (12 meses o varias décadas). */
export function GraficoSerie({ datos, tipo, unidad, umbral, riesgoSiMayor = false, eje, descripcion }: Props) {
  const validos = datos.filter(d => d.valor !== null).map(d => d.valor as number)
  if (!datos.length || !validos.length) return <div className="empty"><p>No hay datos para este filtro.</p></div>

  const esSpi = umbral !== undefined && !eje
  const enRiesgo = (v: number) => umbral !== undefined && (riesgoSiMayor ? v >= umbral : v <= umbral)
  const minimo = eje ? eje[0] : esSpi ? Math.min(-2.5, ...validos) : 0
  const maximo = eje ? eje[1] : esSpi ? Math.max(2.5, ...validos) : Math.max(...validos) * 1.1
  const x = (i: number) => IZQ + ((i + 0.5) / datos.length) * (ANCHO - IZQ - DER)
  const y = (v: number) => ARRIBA + ((maximo - v) / (maximo - minimo)) * (ALTO - ARRIBA - ABAJO)
  const paso = eje ? eje[2] : esSpi ? 1 : Math.max(10, Math.ceil(maximo / 4 / 10) * 10)
  const marcas: number[] = []
  for (let v = esSpi ? Math.ceil(minimo) : 0; v <= maximo; v += paso) marcas.push(v)

  // Etiquetas del eje X: meses si hay pocos puntos; años si hay muchos.
  const muchos = datos.length > 24
  const saltoAnios = Math.max(1, Math.ceil(datos.length / 12 / 11))
  const etiquetas = datos
    .map((d, i) => ({ d, i }))
    .filter(({ d }, k) => (muchos ? d.mes.endsWith('-01') && Number(d.mes.slice(0, 4)) % saltoAnios === 0 : k % 1 === 0))

  // La línea se corta donde hay meses sin dato.
  const tramos: string[] = []
  let actual: string[] = []
  datos.forEach((d, i) => {
    if (d.valor === null) {
      if (actual.length) tramos.push(actual.join(' '))
      actual = []
    } else actual.push(`${x(i).toFixed(1)},${y(d.valor).toFixed(1)}`)
  })
  if (actual.length) tramos.push(actual.join(' '))
  const anchoBarra = Math.max(1, ((ANCHO - IZQ - DER) / datos.length) * 0.7)

  return (
    <svg viewBox={`0 0 ${ANCHO} ${ALTO}`} className="w-full grafico" role="img" aria-label={descripcion}>
      {marcas.map(m => (
        <g key={m}>
          <line x1={IZQ - 4} x2={ANCHO - DER} y1={y(m)} y2={y(m)}
            stroke={m === umbral ? '#7b1e2b' : '#e4d9c9'} strokeDasharray={m === umbral ? '6 4' : undefined} />
          <text x={IZQ - 8} y={y(m) + 4} textAnchor="end">{String(m).replace('-', '−')}</text>
        </g>
      ))}
      {umbral !== undefined && !marcas.includes(umbral) && (
        <line x1={IZQ} x2={ANCHO - DER} y1={y(umbral)} y2={y(umbral)} stroke="#7b1e2b" strokeDasharray="6 4" />
      )}
      {tipo === 'barras'
        ? datos.map((d, i) => d.valor !== null && (
          <rect key={d.mes} x={x(i) - anchoBarra / 2} y={y(d.valor)} width={anchoBarra} height={y(0) - y(d.valor)} rx={muchos ? 0 : 3} fill={enRiesgo(d.valor) ? '#7b1e2b' : '#3e6b48'}>
            <title>{`${nombreMes(d.mes)}: ${d.valor} ${unidad}`}</title>
          </rect>
        ))
        : tramos.map((t, i) => <polyline key={i} points={t} fill="none" stroke="#3e6b48" strokeWidth={muchos ? 1.4 : 3} />)}
      {tipo === 'linea' && datos.map((d, i) => d.valor !== null && (!muchos || enRiesgo(d.valor)) && (
        <circle key={d.mes} cx={x(i)} cy={y(d.valor)} r={muchos ? 1.8 : 4} fill={enRiesgo(d.valor) ? '#7b1e2b' : '#3e6b48'}>
          <title>{`${nombreMes(d.mes)}: ${d.valor.toFixed(2)}`}</title>
        </circle>
      ))}
      {etiquetas.map(({ d, i }) => (
        <text key={d.mes} x={x(i)} y={ALTO - 8} textAnchor="middle">{muchos ? d.mes.slice(0, 4) : nombreMes(d.mes, true).slice(0, 3).toLowerCase()}</text>
      ))}
    </svg>
  )
}
