import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { AyacuchoMap, Icon, type IconName, ProjectArt } from './Visuals'

const nav: { id: string; label: string; icon: IconName }[] = [
  { id: 'inicio', label: 'Inicio', icon: 'home' }, { id: 'prediccion', label: 'Predicción', icon: 'spark' },
  { id: 'estaciones', label: 'Estaciones', icon: 'pin' }, { id: 'modelos', label: 'Modelos', icon: 'layers' },
  { id: 'historicos', label: 'Datos históricos', icon: 'database' }, { id: 'proyecto', label: 'Acerca del proyecto', icon: 'info' },
]

// Las 12 estaciones del estudio (códigos SENAMHI reales; coordenadas aproximadas, ver
// db/seed/estaciones.csv). `p` es una probabilidad DE DEMOSTRACIÓN hasta conectar la API.
const estacionesBase = [
  { codigo: '000660', name: 'Huanta', province: 'Huanta', lat: -12.94, lon: -74.25, p: 26 },
  { codigo: '000663', name: 'La Quinua', province: 'Huamanga', lat: -13.05, lon: -74.14, p: 31 },
  { codigo: '000664', name: 'Wayllapampa', province: 'Huamanga', lat: -13.08, lon: -74.22, p: 81 },
  { codigo: '000665', name: 'Huancapi', province: 'Víctor Fajardo', lat: -13.75, lon: -74.07, p: 66 },
  { codigo: '000736', name: 'Puquio', province: 'Lucanas', lat: -14.7, lon: -74.13, p: 77 },
  { codigo: '000743', name: 'Coracora', province: 'Parinacochas', lat: -15.02, lon: -73.78, p: 38 },
  { codigo: '000792', name: 'Paucaray', province: 'Sucre', lat: -14.05, lon: -73.64, p: 24 },
  { codigo: '006205', name: 'San Pedro de Cachi', province: 'Huamanga', lat: -13.07, lon: -74.36, p: 35 },
  { codigo: '151602', name: 'Huac-Huas', province: 'Lucanas', lat: -14.13, lon: -74.94, p: 29 },
  { codigo: '156211', name: 'Vilcashuamán', province: 'Vilcas Huamán', lat: -13.65, lon: -73.95, p: 74 },
  { codigo: '156218', name: 'Huancasancos', province: 'Huanca Sancos', lat: -13.92, lon: -74.33, p: 21 },
  { codigo: '157200', name: 'Llauta', province: 'Lucanas', lat: -14.24, lon: -74.92, p: 27 },
]
// Proyección lineal de lat/lon al lienzo del mapa esquemático (viewBox 600 × 350).
const stations = estacionesBase.map(s => ({
  ...s,
  x: Math.round(180 + ((s.lon + 75.15) / 2.2) * 276),
  y: Math.round(21 + ((-12.1 - s.lat) / 3.5) * 316),
}))
// Métricas DE DEMOSTRACIÓN con los tres modelos del proyecto (la logística es el modelo final).
const models = [
  { name: 'Regresión logística', auc: '0.91', matrix: [72, 17, 18, 30], roc: '0,1 .055,.38 .12,.18 .28,.065 .54,.025 1,0' },
  { name: 'MLP', auc: '0.88', matrix: [73, 16, 19, 29], roc: '0,1 .07,.47 .17,.24 .36,.1 .62,.04 1,0' },
  { name: 'Árbol de decisión', auc: '0.86', matrix: [70, 19, 20, 28], roc: '0,1 .09,.55 .23,.31 .42,.14 .69,.055 1,0' },
].map(m => {
  const [tn, fp, fn, tp] = m.matrix
  return { ...m, scores: [(tn + tp) / (tn + fp + fn + tp), tp / (tp + fp), tp / (tp + fn), 2 * tp / (2 * tp + fp + fn)].map(n => n.toFixed(2)).concat(m.auc) }
})
const now = new Date()
const shift = (delta: number) => new Date(now.getFullYear(), now.getMonth() + delta, 1)
const formatMonth = (d: Date, short = false) => new Intl.DateTimeFormat('es-PE', { month: short ? 'short' : 'long', year: 'numeric' }).format(d)
const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
const nextMonth = monthKey(shift(1))
const records = Array.from({ length: 36 }, (_, j) => shift(j - 36)).flatMap((date, j) => stations.map((_, i) => {
  const rain = Math.round(Math.max(1, 64 + 55 * Math.cos((date.getMonth() - 1) * Math.PI / 6) + 19 * Math.sin(j * 2.7 + i * .8)))
  const spi = +(1.5 * Math.sin(j * .52 + i * .63) + .34 * Math.cos(j * 1.7 - i)).toFixed(2)
  return { date, i, rain, spi }
}))
const riskCount = stations.filter(s => s.p >= 60).length
const spiHelp = 'El SPI-3 es el Índice Estandarizado de Precipitación acumulada en tres meses. Un valor ≤ −1 indica condiciones de sequía.'
const readView = () => nav.find(n => n.id === window.location.hash.slice(1))?.id ?? 'inicio'

function Help() {
  const [open, setOpen] = useState(false)
  return <span className="help"><button type="button" aria-label="¿Qué es el SPI-3?" aria-expanded={open} onClick={() => setOpen(!open)} onBlur={() => setOpen(false)} onKeyDown={e => e.key === 'Escape' && setOpen(false)}><Icon name="info" size={17} /></button><span role="tooltip" className={open ? 'visible-tip' : ''}>{spiHelp}</span></span>
}

function Status({ risk }: { risk: boolean }) {
  return <span className={`status ${risk ? 'status-risk' : 'status-normal'}`}><i />{risk ? 'Sequía probable' : 'Normal'}</span>
}

function CardTitle({ icon, title, subtitle, children }: { icon: IconName; title: string; subtitle: string; children?: ReactNode }) {
  return <div className="card-title"><div className="card-title-icon"><Icon name={icon} size={21} /></div><div className="min-w-0 flex-1"><h2>{title}</h2><p>{subtitle}</p></div>{children}</div>
}

function Field({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode }) {
  return <label className="field"><span>{label}</span><select value={value} onChange={e => onChange(e.target.value)}>{children}</select></label>
}
const stationOptions = stations.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)

function Dashboard({ openStation }: { openStation: (i: number) => void }) {
  const [active, setActive] = useState<number | null>(null)
  const cards: { icon: IconName; tone: string; label: string; value: string; note: string }[] = [
    { icon: 'pin', tone: 'wine', label: 'Estaciones monitoreadas', value: String(stations.length), note: 'Red meteorológica SENAMHI' },
    { icon: 'alert', tone: 'amber', label: 'Estaciones en riesgo', value: String(riskCount), note: 'Con sequía probable' },
    { icon: 'calendar', tone: 'green', label: 'Último mes analizado', value: capitalize(formatMonth(shift(-1), true)), note: 'Último período disponible' },
    { icon: 'award', tone: 'wine', label: 'Mejor modelo', value: models[0].name, note: `AUC · ${models[0].scores[4].replace('.', ',')}` },
  ]
  return <>
    <section className="hero">
      <ProjectArt />
      <div className="relative z-10">
        <div className="hero-kicker"><Icon name="mountain" size={17} /> MONITOREO CLIMÁTICO REGIONAL</div>
        <h1>Predicción de Sequía<span className="hero-dash"> – </span><span className="hero-place">Ayacucho</span></h1>
        <p>Monitoreo y pronóstico de sequía meteorológica para las estaciones de Ayacucho.</p>
        <div className="hero-period"><Icon name="calendar" size={16} /><span>Pronóstico: <strong>{capitalize(formatMonth(shift(1)))}</strong></span></div>
      </div>
    </section>
    <section className="mt-6" aria-labelledby="summary-title">
      <div className="section-heading"><h2 id="summary-title">Resumen regional</h2><Help /></div>
      <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 xl:grid-cols-4 xl:gap-4">
        {cards.map(c => <article className="panel metric" key={c.label}>
          <div className={`metric-icon ${c.tone}`}><Icon name={c.icon} size={20} /></div>
          <div className="metric-label">{c.label}</div><div className={`metric-value ${c.tone === 'amber' ? 'risk-text' : ''}`}>{c.value}</div><div className="metric-note">{c.note}</div>
        </article>)}
      </div>
    </section>
    <div className="dashboard-grid mt-6">
      <section className="panel map-panel">
        <CardTitle icon="map" title="Mapa de Ayacucho" subtitle="Ubicación y estado de las estaciones" />
        <AyacuchoMap stations={stations} active={active} onSelect={setActive} />
        <div className="map-footer"><span><i className="legend-normal" />Normal</span><span><i className="legend-risk" />Sequía probable</span><span className="map-hint">Selecciona un punto para ver su estado.</span></div>
      </section>
      <section className="panel stations-panel">
        <CardTitle icon="list" title="Estado de estaciones" subtitle={`Pronóstico · ${formatMonth(shift(1))}`}><span className="count-badge">{stations.length}</span></CardTitle>
        <div className="station-table-head"><span>Estación</span><span>Estado</span></div>
        <ul className="station-list" aria-label="Estado de las 12 estaciones">
          {stations.map((s, i) => <li key={s.name}><button type="button" className={active === i ? 'selected-station' : ''} onClick={() => setActive(active === i ? null : i)} aria-pressed={active === i}><span className="station-name"><strong>{s.name}</strong><span>{s.province}</span></span><Status risk={s.p >= 60} /></button></li>)}
        </ul>
        <div className="station-footer"><button className="text-button" onClick={() => openStation(active ?? 0)}>{active === null ? 'Explorar estaciones' : `Ver ${stations[active].name}`}<Icon name="arrow" size={17} /></button></div>
      </section>
    </div>
  </>
}

function PageHead({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return <div className="page-head"><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>
}

function Prediction({ station, setStation }: { station: string; setStation: (i: string) => void }) {
  const [month, setMonth] = useState(nextMonth)
  const [model, setModel] = useState('0')
  const [result, setResult] = useState<{ station: string; month: string; model: string; value: number } | null>(null)
  const [loading, setLoading] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(timer.current), [])
  function submit(e: FormEvent) {
    e.preventDefault()
    setLoading(true)
    timer.current = setTimeout(() => {
      const value = Math.max(2, Math.min(98, stations[+station].p + [0, -4, 5][+model] + (month === nextMonth ? 0 : (Number(month.slice(-2)) % 5) * 3 - 6)))
      setResult({ station, month, model, value })
      setLoading(false)
    }, 420)
  }
  return <>
    <PageHead eyebrow="PRONÓSTICO MENSUAL" title="Predicción de sequía" description="Consulta la probabilidad de sequía meteorológica para una estación." />
    <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
      <form className="panel content-panel grid gap-4 self-start" onSubmit={submit}>
        <div className="section-heading"><h2>Configura la predicción</h2><Help /></div>
        <Field label="Estación meteorológica" value={station} onChange={setStation}>{stationOptions}</Field>
        <Field label="Mes del pronóstico" value={month} onChange={setMonth}>{[1, 2, 3].map(d => <option key={d} value={monthKey(shift(d))}>{capitalize(formatMonth(shift(d)))}</option>)}</Field>
        <Field label="Modelo" value={model} onChange={setModel}>{models.map((m, i) => <option value={i} key={m.name}>{m.name}</option>)}</Field>
        <button className="primary-button" disabled={loading}><Icon name="spark" size={19} />{loading ? 'Calculando…' : 'Predecir'}</button>
      </form>
      <section className="panel content-panel result-panel" aria-live="polite" aria-busy={loading}>
        {loading ? <div className="empty"><Icon name="spark" size={30} /><h2>Calculando la predicción…</h2><p>Un momento, por favor.</p></div> : !result ? <div className="empty"><Icon name="spark" size={30} /><h2>Resultado de la predicción</h2><p>Selecciona una estación, un mes y un modelo para ver el pronóstico.</p></div> : <>
          <div className="eyebrow">PROBABILIDAD DE SEQUÍA · SPI-3 ≤ −1</div>
          <h2>{stations[+result.station].name}</h2>
          <p>{capitalize(formatMonth(new Date(`${result.month}-01T12:00:00`)))} · {models[+result.model].name}</p>
          <div className={`probability ${result.value >= 60 ? 'risk-text' : ''}`}>{result.value}%</div>
          <div className="traffic" aria-label={`Nivel ${result.value >= 60 ? 'alto' : result.value >= 40 ? 'moderado' : 'bajo'}`}>{['Bajo', 'Moderado', 'Alto'].map((t, i) => <span className={i === (result.value >= 60 ? 2 : result.value >= 40 ? 1 : 0) ? 'traffic-active' : ''} key={t}>{t}</span>)}</div>
          <p>{result.value >= 60 ? 'El resultado simulado indica sequía probable.' : result.value >= 40 ? 'El resultado simulado indica un riesgo moderado. Conviene seguir su evolución.' : 'El resultado simulado indica una probabilidad baja de sequía.'}</p>
        </>}
      </section>
    </div>
  </>
}

function StationCharts({ station, setStation }: { station: string; setStation: (i: string) => void }) {
  const data = records.filter(r => r.i === +station).slice(-12)
  return <>
    <PageHead eyebrow="RED METEOROLÓGICA" title="Estaciones meteorológicas" description="Explora la precipitación y la evolución del SPI-3 en los últimos 12 meses completos." />
    <div className="panel content-panel mb-5"><div className="max-w-sm"><Field label="Estación meteorológica" value={station} onChange={setStation}>{stationOptions}</Field></div></div>
    <div className="grid gap-5 xl:grid-cols-2">
      {[false, true].map(line => {
        const x = (i: number) => 54 + i * 39.7
        const y = (v: number) => line ? 25 + (2 - v) * 43 : 197 - v * 172 / 150
        const ticks = line ? [2, 1, 0, -1, -2] : [150, 100, 50, 0]
        return <section key={String(line)} className="panel content-panel"><div className="section-heading"><h2>{line ? 'Evolución del SPI-3' : 'Lluvia mensual'}</h2>{line && <Help />}</div><p className="muted mb-4">{stations[+station].name} · {line ? 'Índice estandarizado' : 'Precipitación en milímetros'}</p>
          <svg viewBox="0 0 520 232" role="img" aria-label={data.map(r => `${formatMonth(r.date)}: ${line ? r.spi : `${r.rain} mm`}`).join('; ')} className="w-full">
            {ticks.map(t => <g key={t}><line x1="40" x2="505" y1={y(t)} y2={y(t)} stroke={line && t === -1 ? '#7b1e2b' : '#e4d9c9'} strokeDasharray={line && t === -1 ? '6 4' : undefined} /><text x="32" y={y(t) + 4} textAnchor="end">{t}</text></g>)}
            {line && <polyline points={data.map((r, i) => `${x(i)},${y(r.spi)}`).join(' ')} stroke="#3e6b48" strokeWidth="3" fill="none" />}
            {data.map((r, i) => <g key={monthKey(r.date)}>{line ? <circle cx={x(i)} cy={y(r.spi)} r="4" fill={r.spi <= -1 ? '#7b1e2b' : '#3e6b48'}><title>{r.spi}</title></circle> : <rect x={x(i) - 11} y={y(r.rain)} width="22" height={197 - y(r.rain)} rx="3" fill="#3e6b48"><title>{r.rain} mm</title></rect>}<text x={x(i)} y="221" textAnchor="middle">{new Intl.DateTimeFormat('es', { month: 'short' }).format(r.date)}</text></g>)}
          </svg>
          {line && <p className="muted"><span className="dash-key" /> Umbral de sequía (−1)</p>}
        </section>
      })}
    </div>
  </>
}

function Models() {
  const [active, setActive] = useState('0')
  const colors = ['#3e6b48', '#7b1e2b', '#956019']
  return <>
    <PageHead eyebrow="EVALUACIÓN" title="Modelos de predicción" description="Compara el rendimiento de los tres modelos (valores de demostración). La regresión logística es el modelo final." />
    <section className="panel content-panel"><h2>Comparación de desempeño</h2><div className="table-wrap mt-4"><table><thead><tr>{['Modelo', 'Accuracy', 'Precision', 'Recall', 'F1', 'AUC'].map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{models.map((m, i) => <tr key={m.name} className={i === 0 ? 'best-row' : ''}><th scope="row">{m.name}{i === 0 && <span className="count-badge ml-2">Mejor</span>}</th>{m.scores.map((s, j) => <td key={j}>{s.replace('.', ',')}</td>)}</tr>)}</tbody></table></div></section>
    <div className="mt-5 grid gap-5 lg:grid-cols-2">
      <section className="panel content-panel"><h2>Curvas ROC</h2><svg viewBox="0 0 360 235" className="w-full" role="img" aria-label={`Curvas ROC: ${models.map(m => `${m.name} AUC ${m.auc.replace('.', ',')}`).join('; ')}.`}>
        <path d="M42 22V194H334" fill="none" stroke="#897969" /><path d="M42 194L334 22" fill="none" stroke="#897969" strokeDasharray="5 4" />
        {models.map((m, i) => <polyline key={m.name} points={m.roc.split(' ').map(p => { const [x, y] = p.split(',').map(Number); return `${42 + x * 292},${22 + y * 172}` }).join(' ')} fill="none" stroke={colors[i]} strokeWidth="3" />)}
        <text x="187" y="220" textAnchor="middle">Tasa de falsos positivos</text><text transform="translate(17 109) rotate(-90)" textAnchor="middle">Tasa de verdaderos positivos</text>
      </svg><div className="flex flex-wrap gap-x-4 gap-y-2">{models.map((m, i) => <span key={m.name} className="flex items-center gap-2 text-sm"><i className="h-2.5 w-2.5 rounded-full" style={{ background: colors[i] }} />{m.name}</span>)}</div></section>
      <section className="panel content-panel"><h2>Matriz de confusión</h2><div className="mt-4"><Field label="Modelo" value={active} onChange={setActive}>{models.map((m, i) => <option value={i} key={m.name}>{m.name}</option>)}</Field></div>
        <div className="table-wrap mt-4"><table className="matrix"><thead><tr><th scope="col">Real / Predicho</th><th scope="col">Normal</th><th scope="col">Sequía</th></tr></thead><tbody>{['Normal', 'Sequía'].map((s, i) => <tr key={s}><th scope="row">{s}</th>{models[+active].matrix.slice(i * 2, i * 2 + 2).map((n, j) => <td key={j} className={i === j ? 'best-row' : ''}>{n}</td>)}</tr>)}</tbody></table></div>
      </section>
    </div>
  </>
}

function History() {
  const [station, setStation] = useState('all')
  const [year, setYear] = useState(String(shift(-1).getFullYear()))
  const [page, setPage] = useState(0)
  const filtered = records.filter(r => (station === 'all' || +station === r.i) && (year === 'all' || +year === r.date.getFullYear())).sort((a, b) => +b.date - +a.date)
  const pages = Math.ceil(filtered.length / 12)
  function download() {
    const csv = ['estacion,mes,precipitacion_mm,spi_3,estado', ...filtered.map(r => `${stations[r.i].name},${monthKey(r.date)},${r.rain},${r.spi},${r.spi <= -1 ? 'Sequía' : 'Normal'}`)].join('\r\n')
    const url = URL.createObjectURL(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'ayacucho-datos-demostracion.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <>
    <PageHead eyebrow="SERIES METEOROLÓGICAS" title="Datos históricos" description="Filtra los registros mensuales de precipitación y SPI-3, o descarga los resultados en CSV." />
    <section className="panel content-panel">
      <div className="grid items-end gap-4 sm:grid-cols-[1fr_1fr_auto]">
        <Field label="Estación" value={station} onChange={v => { setStation(v); setPage(0) }}><option value="all">Todas las estaciones</option>{stationOptions}</Field>
        <Field label="Año" value={year} onChange={v => { setYear(v); setPage(0) }}><option value="all">Todos los años</option>{[...new Set(records.map(r => r.date.getFullYear()))].reverse().map(y => <option value={y} key={y}>{y}</option>)}</Field>
        <button className="secondary-button" onClick={download} disabled={!filtered.length}><Icon name="download" size={18} />Descargar CSV</button>
      </div>
      {filtered.length ? <><div className="table-wrap mt-5"><table><thead><tr>{['Estación', 'Mes', 'Lluvia (mm)', 'SPI-3', 'Estado observado'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{filtered.slice(page * 12, page * 12 + 12).map(r => <tr key={`${r.i}-${monthKey(r.date)}`}><th scope="row">{stations[r.i].name}</th><td>{capitalize(formatMonth(r.date))}</td><td>{r.rain}</td><td>{r.spi.toFixed(2).replace('.', ',')}</td><td>{r.spi <= -1 ? 'Sequía' : 'Normal'}</td></tr>)}</tbody></table></div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3"><p className="muted" aria-live="polite">{filtered.length} registros · Página {page + 1} de {pages}</p><div className="flex gap-2"><button className="secondary-button" onClick={() => setPage(page - 1)} disabled={!page}>Anterior</button><button className="secondary-button" onClick={() => setPage(page + 1)} disabled={page + 1 >= pages}>Siguiente</button></div></div></> : <div className="empty"><h2>No hay registros</h2><p>Prueba con otra estación u otro año.</p></div>}
    </section>
  </>
}

function About() {
  const steps = [
    ['Preparar las series', 'Organizar la precipitación mensual por estación y revisar datos faltantes.'],
    ['Calcular el SPI-3', 'Estandarizar los acumulados de tres meses y etiquetar los valores ≤ −1 como sequía.'],
    ['Entrenar los modelos', 'Usar los meses anteriores para estimar la probabilidad de sequía del mes siguiente, sin mezclar períodos de entrenamiento y evaluación.'],
    ['Evaluar y comunicar', 'Comparar las métricas de clasificación y presentar el pronóstico por estación.'],
  ]
  return <>
    <PageHead eyebrow="UNSCH · IS-484" title="Acerca del proyecto" description="Proyecto académico de la Universidad Nacional de San Cristóbal de Huamanga." />
    <div className="grid gap-5 lg:grid-cols-2">
      <section className="panel content-panel"><h2>Objetivo</h2><p className="mt-3 muted">Estimar el riesgo de sequía meteorológica para el mes siguiente en 12 estaciones de Ayacucho, usando el umbral SPI-3 ≤ −1.</p></section>
      <section className="panel content-panel"><h2>Fuente de datos prevista</h2><p className="mt-3 muted">Series mensuales de precipitación de la red del Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI). Esta plantilla usa datos simulados y un mapa esquemático.</p></section>
    </div>
    <section className="panel content-panel mt-5"><div className="section-heading"><h2>Metodología propuesta</h2><Help /></div><ol className="steps">{steps.map(([title, text]) => <li key={title}><div><strong>{title}</strong><p>{text}</p></div></li>)}</ol></section>
    <section className="panel content-panel mt-5"><h2>Autores</h2><p className="mt-3 muted">Equipo estudiantil de la UNSCH · IS-484 · 2026-II. Nombres pendientes de confirmación.</p></section>
  </>
}

export default function App() {
  const [view, setView] = useState(readView)
  const [collapsed, setCollapsed] = useState(false)
  const [menu, setMenu] = useState(false)
  const [station, setStation] = useState('0')
  const mobileToggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    document.documentElement.lang = 'es'
    document.title = 'Predicción de Sequía – Ayacucho'
    const onHash = () => { setView(readView()); setMenu(false); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  function go(id: string) {
    setMenu(false)
    setView(id)
    window.location.hash = id
    window.scrollTo(0, 0)
  }
  return <div className={`app-shell ${collapsed ? 'rail-collapsed' : ''}`} onKeyDown={e => { if (e.key === 'Escape' && menu) { setMenu(false); mobileToggle.current?.focus() } }}>
    <a className="skip-link" href="#contenido" onClick={e => { e.preventDefault(); document.getElementById('contenido')?.focus() }}>Ir al contenido</a>
    <aside className="sidebar">
      <div className="side-brand"><div className="side-mark"><Icon name="mountain" size={25} /></div><div className="side-label"><strong>Sequía Ayacucho</strong><span>PROYECTO UNSCH</span></div><button title={collapsed ? 'Expandir menú' : 'Colapsar menú'} aria-label={collapsed ? 'Expandir menú' : 'Colapsar menú'} aria-expanded={!collapsed} aria-controls="desktop-nav" className="sidebar-toggle" onClick={() => setCollapsed(!collapsed)}><Icon name="menu" size={20} /></button></div>
      <div className="nav-caption">NAVEGACIÓN</div>
      <nav aria-label="Navegación principal" id="desktop-nav">{nav.map(n => <a className="nav-link" href={`#${n.id}`} key={n.id} aria-current={view === n.id ? 'page' : undefined} aria-label={n.label} title={n.label}><Icon name={n.icon} size={20} /><span>{n.label}</span></a>)}</nav>
      <div className="side-bottom"><svg viewBox="0 0 216 25" aria-hidden="true"><defs><pattern id="andean" width="27" height="25" patternUnits="userSpaceOnUse"><path d="M0 12.5h5V8h5V4h7v4h5v4.5h5M0 12.5h5V17h5v4h7v-4h5v-4.5h5M10 12.5l3.5-3.5 3.5 3.5-3.5 3.5Z" fill="none" stroke="currentColor" strokeWidth="1.1" /></pattern></defs><rect width="216" height="25" fill="url(#andean)" /></svg><p>Proyecto académico</p><span>Ayacucho, Perú</span></div>
    </aside>
    <div className="app-body">
      <header className="topbar">
        <button className="mobile-toggle" ref={mobileToggle} aria-label={menu ? 'Cerrar menú' : 'Abrir menú'} aria-controls="mobile-nav" aria-expanded={menu} onClick={() => setMenu(!menu)}><Icon name={menu ? 'close' : 'menu'} size={22} /></button>
        <div className="university-mark"><Icon name="crest" size={29} /></div>
        <div className="header-brand"><strong>UNSCH</strong><span>Universidad Nacional de San Cristóbal de Huamanga</span></div>
        <div className="header-project">Predicción de Sequía – Ayacucho</div>
        <span className="course-badge">IS-484 · 2026-II</span>
      </header>
      <nav id="mobile-nav" aria-label="Navegación móvil" className="mobile-nav" hidden={!menu}>{nav.map(n => <a className="nav-link" href={`#${n.id}`} key={n.id} onClick={() => setMenu(false)} aria-current={view === n.id ? 'page' : undefined}><Icon name={n.icon} size={20} />{n.label}</a>)}</nav>
      <main className="main-content" id="contenido" tabIndex={-1}>
        <div className="context-bar"><span><Icon name={nav.find(n => n.id === view)!.icon} size={17} />{nav.find(n => n.id === view)!.label}</span><span className="demo-badge"><i />Datos de demostración</span></div>
        {view === 'inicio' && <Dashboard openStation={i => { setStation(String(i)); go('estaciones') }} />}
        {view === 'prediccion' && <Prediction station={station} setStation={setStation} />}
        {view === 'estaciones' && <StationCharts station={station} setStation={setStation} />}
        {view === 'modelos' && <Models />}
        {view === 'historicos' && <History />}
        {view === 'proyecto' && <About />}
        <footer className="main-footer"><span>UNSCH · Predicción de Sequía – Ayacucho</span><span>Prototipo académico · Sin conexión a SENAMHI</span></footer>
      </main>
    </div>
  </div>
}
