// Páginas del administrador sobre el modelo y el proyecto: Modelos y Acerca del proyecto.
import { useState } from 'react'
import { Ayuda, Encabezado, Selector } from '../componentes/Comunes'
import {
  decimal, division, matrizPrueba, modeloFinal, modelos, NOMBRE_CONJUNTO, noSuperanPersistencia, persistencia, porcentaje,
  rocPrueba, umbral, variables,
} from '../data/fuente'
import type { Conjunto, Modelo, NombreMetrica } from '../data/tipos'

const COLUMNAS: { clave: NombreMetrica; titulo: string; ayuda: string }[] = [
  { clave: 'rocAuc', titulo: 'ROC-AUC', ayuda: 'Capacidad de ordenar meses con y sin sequía, sin depender del umbral (1 = perfecto, 0,5 = azar).' },
  { clave: 'exactitudBalanceada', titulo: 'Exactitud balanceada', ayuda: 'Promedio del acierto en meses con sequía y sin sequía; no se engaña con la clase mayoritaria.' },
  { clave: 'f1', titulo: 'F1', ayuda: 'Equilibrio entre precisión y recall para la clase «sequía».' },
  { clave: 'recall', titulo: 'Recall', ayuda: 'De las sequías que ocurrieron, cuántas anticipó el modelo.' },
  { clave: 'precision', titulo: 'Precisión', ayuda: 'De las alertas de sequía del modelo, cuántas fueron correctas.' },
]
const TIPO: Record<Modelo['tipo'], string> = { referencia: 'Referencia', silabo: 'Modelo del sílabo', extension: 'Extensión' }
const CONJUNTOS: Conjunto[] = ['prueba', 'validacion', 'entrenamiento']

export function PaginaModelos() {
  const [conjunto, setConjunto] = useState<Conjunto>('prueba')
  const noSuperan = noSuperanPersistencia(conjunto)
  const f1Entrenamiento = modeloFinal.metricas.entrenamiento.f1 ?? 0
  const f1Prueba = modeloFinal.metricas.prueba.f1 ?? 0
  const brecha = f1Entrenamiento - f1Prueba
  const [vn, fp, fn, vp] = matrizPrueba

  return (
    <>
      <Encabezado antetitulo="EVALUACIÓN DE MODELOS" titulo="Modelos de predicción"
        descripcion={`Comparación con las referencias (persistencia y clase mayoritaria). Modelo final: ${modeloFinal.nombre.toLowerCase()}, con umbral ${decimal(umbral)} elegido en validación.`} />
      <section className="panel content-panel">
        <div className="section-heading justify-between">
          <h2>Comparación de desempeño</h2>
          <Selector etiqueta="Conjunto" valor={conjunto} onCambio={v => setConjunto(v as Conjunto)}>
            {CONJUNTOS.map(c => <option key={c} value={c}>{NOMBRE_CONJUNTO[c]} ({division[c]})</option>)}
          </Selector>
        </div>
        <div className="table-wrap mt-4">
          <table>
            <thead>
              <tr>
                <th scope="col">Modelo</th><th scope="col">Tipo</th>
                {COLUMNAS.map(c => <th scope="col" key={c.clave}><span className="th-ayuda">{c.titulo}<Ayuda texto={c.ayuda} etiqueta={`¿Qué es ${c.titulo}?`} /></span></th>)}
              </tr>
            </thead>
            <tbody>
              {modelos.map(m => (
                <tr key={m.id} className={m.id === modeloFinal.id ? 'best-row' : m.tipo === 'referencia' ? 'base-row' : ''}>
                  <th scope="row">{m.nombre}{m.id === modeloFinal.id && <span className="count-badge ml-2">Final</span>}</th>
                  <td>{TIPO[m.tipo]}</td>
                  {COLUMNAS.map(c => <td key={c.clave}>{decimal(m.metricas[conjunto][c.clave])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted mt-3">«—» = la métrica no aplica (las referencias no dan probabilidades, así que no tienen ROC-AUC).</p>
        {noSuperan.length > 0 && (
          <p className="nota-honesta mt-2">
            {noSuperan.map(m => m.nombre).join(', ')} {noSuperan.length === 1 ? 'no supera' : 'no superan'} a la persistencia en F1
            en {NOMBRE_CONJUNTO[conjunto].toLowerCase()} ({decimal(persistencia?.metricas[conjunto].f1)}).
          </p>
        )}
      </section>
      <section className="panel content-panel mt-5">
        <h2>Entrenamiento frente a generalización</h2>
        <p className="mt-3 muted">
          F1 del {modeloFinal.nombre.toLowerCase()}: {decimal(f1Entrenamiento)} en entrenamiento, {decimal(modeloFinal.metricas.validacion.f1)} en
          validación y {decimal(f1Prueba)} en prueba. {brecha > 0.1
            ? 'La caída es grande: hay señales de sobreajuste.'
            : 'La diferencia es pequeña: el modelo generaliza a años que no vio.'}
        </p>
      </section>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <section className="panel content-panel">
          <h2>Curva ROC · {modeloFinal.nombre}</h2>
          <p className="muted">Prueba ({division.prueba}) · ROC-AUC {decimal(modeloFinal.metricas.prueba.rocAuc)}</p>
          <svg viewBox="0 0 360 235" className="w-full" role="img"
            aria-label={`Curva ROC del ${modeloFinal.nombre} en prueba, área ${decimal(modeloFinal.metricas.prueba.rocAuc)}`}>
            <path d="M42 22V194H334" fill="none" stroke="#897969" />
            <path d="M42 194L334 22" fill="none" stroke="#c9bba8" strokeDasharray="5 4" />
            <polyline points={rocPrueba.map(([x, y]) => `${42 + x * 292},${194 - y * 172}`).join(' ')} fill="none" stroke="#7b1e2b" strokeWidth={3} />
            <text x="187" y="222" textAnchor="middle">Tasa de falsos positivos</text>
            <text transform="translate(16 109) rotate(-90)" textAnchor="middle">Tasa de verdaderos positivos</text>
          </svg>
          <p className="muted">La diagonal punteada es el azar. Solo se dibuja el modelo final: es el único con predicciones mes a mes.</p>
        </section>
        <section className="panel content-panel">
          <h2>Matriz de confusión · {modeloFinal.nombre}</h2>
          <p className="muted">Prueba ({division.prueba}) · {vn + fp + fn + vp} meses</p>
          <div className="table-wrap mt-4">
            <table className="matrix">
              <thead><tr><th scope="col">Real / Predicho</th><th scope="col">Normal</th><th scope="col">Sequía</th></tr></thead>
              <tbody>
                <tr><th scope="row">Normal</th><td className="best-row">{vn}</td><td>{fp}</td></tr>
                <tr><th scope="row">Sequía</th><td className="celda-riesgo" title="Falsos negativos: sequías no anticipadas">{fn}</td><td className="best-row">{vp}</td></tr>
              </tbody>
            </table>
          </div>
          <p className="muted mt-3">
            Anticipó {vp} de {vp + fn} sequías ({porcentaje(vp / (vp + fn))}). La celda «Sequía / Normal» son los falsos negativos:
            sequías que el modelo no anticipó, el error más costoso para los agricultores.
          </p>
        </section>
      </div>
    </>
  )
}

export function PaginaAcerca() {
  const pasos = [
    ['Limpieza (Power BI)', 'S/D → nulo; −888 → 0; mes válido si tiene ≥ 90 % de días con dato. 12 estaciones, 1993 – 2025.'],
    ['SPI-3 y SPI-6', 'Distribución gamma ajustada solo con entrenamiento (1993 – 2014), para no filtrar información del futuro.'],
    ['Objetivo y características', `Sequía en t+1 si el SPI-3 ≤ −1. ${variables.length} variables con datos hasta t: lluvia y sus rezagos, SPI-3, SPI-6, anomalías, climatología, mes, altitud y ubicación.`],
    ['Modelos', `Regresión logística y árbol de decisión (sílabo) y Random Forest (extensión), frente a persistencia y clase mayoritaria. Modelo final: ${modeloFinal.nombre.toLowerCase()}, umbral ${decimal(umbral)}.`],
    ['Entrenamiento y evaluación', `División temporal: entrenamiento ${division.entrenamiento}, validación ${division.validacion} y prueba ${division.prueba}. El umbral se elige en validación.`],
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
          <p className="mt-3 muted">Precipitación diaria del Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI), expediente 2026-0016209, agregada a meses entre 1993 y 2025. Temperatura y humedad no se usan por estar muy incompletas.</p>
        </section>
      </div>
      <section className="panel content-panel mt-5"><div className="section-heading"><h2>Metodología</h2><Ayuda /></div>
        <ol className="steps">{pasos.map(([t, d]) => <li key={t}><div><strong>{t}</strong><p>{d}</p></div></li>)}</ol>
        <p className="muted mt-3">Variables del modelo: <code>{variables.join(', ')}</code>.</p>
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
