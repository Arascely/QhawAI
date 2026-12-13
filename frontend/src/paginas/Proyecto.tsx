// Páginas del administrador sobre el modelo y el proyecto: Modelos y Acerca del proyecto.
import { useState } from 'react'
import { Ayuda, Encabezado, Selector } from '../componentes/Comunes'
import { decimal, esDemo, mejorModelo, modelos, periodo } from '../data/fuente'
import type { Modelo, NombreMetrica } from '../data/tipos'

const COLUMNAS: { clave: NombreMetrica; titulo: string; ayuda: string }[] = [
  { clave: 'rocAuc', titulo: 'ROC-AUC', ayuda: 'Capacidad de ordenar meses con y sin sequía, sin depender del umbral (1 = perfecto, 0,5 = azar).' },
  { clave: 'exactitudBalanceada', titulo: 'Exactitud balanceada', ayuda: 'Promedio del acierto en meses con sequía y sin sequía; no se engaña con la clase mayoritaria.' },
  { clave: 'f1', titulo: 'F1', ayuda: 'Equilibrio entre precisión y recall para la clase «sequía».' },
]
const TIPO: Record<Modelo['tipo'], string> = { linea_base: 'Línea base', principal: 'Modelo del sílabo', extension: 'Extensión' }
const COLORES = ['#897969', '#7b1e2b', '#3e6b48', '#c8892b', '#3b5a7a']

function Valor({ modelo, clave }: { modelo: Modelo; clave: NombreMetrica }) {
  const v = modelo.metricas[clave]
  const real = modelo.metricasReales.includes(clave)
  return <td className={real ? 'valor-real' : 'valor-demo'} title={real ? 'Resultado del notebook' : 'Valor de demostración'}>{decimal(v)}{!real && v !== undefined && <sup>*</sup>}</td>
}

export function PaginaModelos() {
  const mejor = mejorModelo()
  const base = modelos.find(m => m.tipo === 'linea_base')
  const noSuperan = modelos.filter(m => m.tipo !== 'linea_base' && base && (m.metricas.f1 ?? 0) <= (base.metricas.f1 ?? 0))
  const [seleccion, setSeleccion] = useState(mejor.id)
  const elegido = modelos.find(m => m.id === seleccion)!

  return (
    <>
      <Encabezado antetitulo="EVALUACIÓN EN PRUEBA (2020 – 2025)" titulo="Modelos de predicción"
        descripcion="Comparación con la línea base de persistencia. El umbral de cada modelo se eligió en validación (2015 – 2019)." />
      <section className="panel content-panel">
        <h2>Comparación de desempeño</h2>
        <div className="table-wrap mt-4">
          <table>
            <thead>
              <tr>
                <th scope="col">Modelo</th><th scope="col">Tipo</th>
                {COLUMNAS.map(c => <th scope="col" key={c.clave}><span className="th-ayuda">{c.titulo}<Ayuda texto={c.ayuda} etiqueta={`¿Qué es ${c.titulo}?`} /></span></th>)}
                <th scope="col">Umbral</th>
              </tr>
            </thead>
            <tbody>
              {modelos.map(m => (
                <tr key={m.id} className={m.id === mejor.id ? 'best-row' : m.tipo === 'linea_base' ? 'base-row' : ''}>
                  <th scope="row">{m.nombre}{m.id === mejor.id && <span className="count-badge ml-2">Mejor</span>}<span className="sub">{m.descripcion}</span></th>
                  <td>{TIPO[m.tipo]}</td>
                  {COLUMNAS.map(c => <Valor key={c.clave} modelo={m} clave={c.clave} />)}
                  <td>{decimal(m.umbral)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {esDemo && <p className="muted mt-3"><sup>*</sup> Valor de demostración. Los demás son resultados de referencia del notebook; se reemplazarán al conectar los resultados finales.</p>}
        {noSuperan.length > 0 && (
          <p className="nota-honesta mt-2">
            {noSuperan.map(m => m.nombre).join(', ')} {noSuperan.length === 1 ? 'no supera' : 'no superan'} a la persistencia en F1 ({decimal(base?.metricas.f1)}).
          </p>
        )}
      </section>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <section className="panel content-panel">
          <h2>Curvas ROC</h2>
          <svg viewBox="0 0 360 235" className="w-full" role="img"
            aria-label={`Curvas ROC: ${modelos.map(m => `${m.nombre} ${decimal(m.metricas.rocAuc)}`).join('; ')}`}>
            <path d="M42 22V194H334" fill="none" stroke="#897969" />
            <path d="M42 194L334 22" fill="none" stroke="#c9bba8" strokeDasharray="5 4" />
            {modelos.map((m, i) => m.roc && (
              <polyline key={m.id} points={m.roc.map(([fp, vp]) => `${42 + fp * 292},${194 - vp * 172}`).join(' ')}
                fill="none" stroke={COLORES[i % COLORES.length]} strokeWidth={m.id === mejor.id ? 3.2 : 2} />
            ))}
            <text x="187" y="222" textAnchor="middle">Tasa de falsos positivos</text>
            <text transform="translate(16 109) rotate(-90)" textAnchor="middle">Tasa de verdaderos positivos</text>
          </svg>
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {modelos.map((m, i) => <span key={m.id} className="flex items-center gap-2 text-sm"><i className="h-2.5 w-2.5 rounded-full" style={{ background: COLORES[i % COLORES.length] }} />{m.nombre}</span>)}
          </div>
        </section>
        <section className="panel content-panel">
          <h2>Matriz de confusión</h2>
          <div className="mt-4"><Selector etiqueta="Modelo" valor={seleccion} onCambio={setSeleccion}>{modelos.map(m => <option key={m.id} value={m.id}>{m.nombre}</option>)}</Selector></div>
          {elegido.matriz ? (
            <div className="table-wrap mt-4">
              <table className="matrix">
                <thead><tr><th scope="col">Real / Predicho</th><th scope="col">Normal</th><th scope="col">Sequía</th></tr></thead>
                <tbody>
                  <tr><th scope="row">Normal</th><td className="best-row">{elegido.matriz[0]}</td><td>{elegido.matriz[1]}</td></tr>
                  <tr><th scope="row">Sequía</th><td className="celda-riesgo" title="Falsos negativos: sequías no anticipadas">{elegido.matriz[2]}</td><td className="best-row">{elegido.matriz[3]}</td></tr>
                </tbody>
              </table>
            </div>
          ) : <p className="muted mt-4">Sin matriz para este modelo.</p>}
          <p className="muted mt-3">La celda «Sequía / Normal» son los falsos negativos: sequías que el modelo no anticipó (el error más costoso para los agricultores).</p>
        </section>
      </div>
    </>
  )
}

export function PaginaAcerca() {
  const pasos = [
    ['Limpieza (Power BI)', 'S/D → nulo; −888 → 0; mes válido si tiene ≥ 90 % de días con dato. 12 estaciones, 1993 – 2025.'],
    ['SPI-3 y SPI-6', 'Distribución gamma ajustada solo con entrenamiento (1993 – 2014), para no filtrar información del futuro.'],
    ['Objetivo y características', 'Sequía en t+1 si el SPI-3 ≤ −1. Con datos hasta t: lluvia y sus rezagos, SPI-3, SPI-6, mes, altitud y ubicación.'],
    ['Entrenamiento y evaluación', 'División temporal: entrenamiento 1993 – 2014, validación 2015 – 2019 y prueba 2020 – 2025. Comparación con persistencia.'],
  ]
  const limitaciones = [
    'Solo 12 estaciones, todas altoandinas (2 470 – 3 518 m); faltan Cangallo y La Mar.',
    'La sequía es un evento poco frecuente (~15 % de los meses) y las series son cortas.',
    'El SPI es una definición estadística, no una alerta oficial de SENAMHI ni del Estado.',
    'Riesgo ético: un falso negativo puede dejar a un agricultor sin prepararse; la app no reemplaza a las fuentes oficiales.',
  ]
  return (
    <>
      <Encabezado antetitulo="UNSCH · IS-484 · 2026-II" titulo="Acerca del proyecto"
        descripcion="Proyecto Integrador del curso Inteligencia Artificial I, Universidad Nacional de San Cristóbal de Huamanga." />
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel content-panel"><h2>Objetivo</h2>
          <p className="mt-3 muted">Estimar, cada mes, la probabilidad de sequía meteorológica del mes siguiente (SPI-3 ≤ −1) en 12 estaciones de Ayacucho, con un modelo de clasificación supervisada que se pueda explicar y sustentar.</p>
        </section>
        <section className="panel content-panel"><h2>Fuente de datos</h2>
          <p className="mt-3 muted">Precipitación diaria del Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI), expediente 2026-0016209, agregada a meses entre {periodo.desde.slice(0, 4)} y {periodo.hasta.slice(0, 4)}. Temperatura y humedad no se usan por estar muy incompletas.</p>
          {esDemo && <p className="mt-2 muted"><strong>Esta versión muestra datos de demostración.</strong></p>}
        </section>
      </div>
      <section className="panel content-panel mt-5"><div className="section-heading"><h2>Metodología</h2><Ayuda /></div>
        <ol className="steps">{pasos.map(([t, d]) => <li key={t}><div><strong>{t}</strong><p>{d}</p></div></li>)}</ol>
      </section>
      <section className="panel content-panel mt-5"><h2>Limitaciones y riesgos</h2>
        <ul className="lista">{limitaciones.map(l => <li key={l}>{l}</li>)}</ul>
      </section>
      <section className="panel content-panel mt-5"><h2>Curso y equipo</h2>
        <p className="mt-3 muted">Inteligencia Artificial I (IS-484) · Escuela de Ingeniería de Sistemas · UNSCH · semestre 2026-II.</p>
        <p className="mt-1 muted">Autores: equipo estudiantil del curso (nombres por completar).</p>
      </section>
    </>
  )
}
