// Páginas de consulta (todos los roles): Inicio, Predicción, Estaciones y Datos históricos.
import { useMemo, useState, type FormEvent } from 'react'
import { useSesion } from '../auth/SesionContext'
import {
  Ayuda, AYUDA_SPI, descargarCSV, Encabezado, Estado, posicionMapa, Selector, Semaforo, TituloTarjeta,
} from '../componentes/Comunes'
import { GraficoSerie } from '../componentes/GraficoSerie'
import {
  aniosDisponibles, decimal, esSequia, estaciones, estacionesActivas, guardarEstacion, mejorModelo, mesesPronosticados,
  modeloPorId, modelos, nivel, nombreMes, periodo, porcentaje, prediccion, restablecerEstaciones, serie, ultimoMesPronosticado,
} from '../data/fuente'
import type { Estacion } from '../data/tipos'
import { irA } from '../rutas'
import { AyacuchoMap, Icon, ProjectArt, type IconName } from '../Visuals'

/** Estado de cada estación activa para el último mes pronosticado con el mejor modelo. */
function estadoEstaciones(lista: Estacion[]) {
  const modelo = mejorModelo()
  const mes = ultimoMesPronosticado()
  return lista.map(e => {
    const p = prediccion(e.codigo, mes, modelo.id)
    return { estacion: e, probabilidad: p?.probabilidad ?? null, riesgo: esSequia(p, modelo), ...posicionMapa(e) }
  })
}

function puntosMapa(estado: ReturnType<typeof estadoEstaciones>) {
  return estado.map(s => ({ name: s.estacion.nombre, p: Math.round((s.probabilidad ?? 0) * 100), x: s.x, y: s.y, riesgo: s.riesgo }))
}

// ══════════════════════════════ Inicio ══════════════════════════════

export function PaginaInicio() {
  const [activa, setActiva] = useState<number | null>(null)
  const estado = useMemo(() => estadoEstaciones(estacionesActivas()), [])
  const modelo = mejorModelo()
  const mes = ultimoMesPronosticado()
  const enRiesgo = estado.filter(s => s.riesgo).length
  const tarjetas: { icono: IconName; tono: string; etiqueta: string; valor: string; nota: string }[] = [
    { icono: 'pin', tono: 'wine', etiqueta: 'Estaciones monitoreadas', valor: String(estado.length), nota: 'Red SENAMHI · Ayacucho' },
    { icono: 'alert', tono: 'amber', etiqueta: 'Estaciones en riesgo', valor: String(enRiesgo), nota: `Sequía probable en ${nombreMes(mes).toLowerCase()}` },
    { icono: 'calendar', tono: 'green', etiqueta: 'Último mes con datos', valor: nombreMes(periodo.hasta, true), nota: 'Serie 1993 – 2025' },
    { icono: 'award', tono: 'wine', etiqueta: 'Mejor modelo', valor: modelo.nombre, nota: `ROC-AUC · ${decimal(modelo.metricas.rocAuc)}` },
  ]
  return (
    <>
      <section className="hero">
        <ProjectArt />
        <div className="relative z-10">
          <div className="hero-kicker"><Icon name="mountain" size={17} /> QHAWAI · OBSERVAR Y VIGILAR</div>
          <h1>Monitoreo de sequía<span className="hero-dash"> – </span><span className="hero-place">Ayacucho</span></h1>
          <p>Probabilidad de sequía meteorológica (SPI-3 ≤ −1) para el mes siguiente en 12 estaciones SENAMHI.</p>
          <div className="hero-period"><Icon name="calendar" size={16} /><span>Pronóstico: <strong>{nombreMes(mes)}</strong></span></div>
        </div>
      </section>
      <section className="mt-6" aria-labelledby="resumen">
        <div className="section-heading"><h2 id="resumen">Resumen regional</h2><Ayuda /></div>
        <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 xl:grid-cols-4 xl:gap-4">
          {tarjetas.map(t => (
            <article className="panel metric" key={t.etiqueta}>
              <div className={`metric-icon ${t.tono}`}><Icon name={t.icono} size={20} /></div>
              <div className="metric-label">{t.etiqueta}</div>
              <div className={`metric-value ${t.tono === 'amber' ? 'risk-text' : ''}`}>{t.valor}</div>
              <div className="metric-note">{t.nota}</div>
            </article>
          ))}
        </div>
      </section>
      <div className="dashboard-grid mt-6">
        <section className="panel map-panel">
          <TituloTarjeta icono="map" titulo="Mapa de Ayacucho" subtitulo="Ubicación y estado de las estaciones" />
          <AyacuchoMap stations={puntosMapa(estado)} active={activa} onSelect={setActiva} />
          <LeyendaMapa />
        </section>
        <section className="panel stations-panel">
          <TituloTarjeta icono="list" titulo="Estado de estaciones" subtitulo={`Pronóstico · ${nombreMes(mes).toLowerCase()}`}>
            <span className="count-badge">{estado.length}</span>
          </TituloTarjeta>
          <div className="station-table-head"><span>Estación</span><span>Estado</span></div>
          <ul className="station-list" aria-label="Estado de las estaciones">
            {estado.map((s, i) => (
              <li key={s.estacion.codigo}>
                <button type="button" className={activa === i ? 'selected-station' : ''} aria-pressed={activa === i} onClick={() => setActiva(activa === i ? null : i)}>
                  <span className="station-name"><strong>{s.estacion.nombre}</strong><span>{s.estacion.provincia}</span></span>
                  <Estado riesgo={s.riesgo} />
                </button>
              </li>
            ))}
          </ul>
          <div className="station-footer">
            <button className="text-button" onClick={() => irA('prediccion')}>Ver predicción por estación<Icon name="arrow" size={17} /></button>
          </div>
        </section>
      </div>
    </>
  )
}

function LeyendaMapa() {
  return (
    <div className="map-footer">
      <span><i className="legend-normal" />Normal</span>
      <span><i className="legend-risk" />Sequía probable</span>
      <span className="map-hint">Toca un punto para ver su estado. Mapa esquemático.</span>
    </div>
  )
}

// ══════════════════════════════ Predicción ══════════════════════════════

export function PaginaPrediccion() {
  const lista = estacionesActivas()
  const meses = mesesPronosticados()
  const [codigo, setCodigo] = useState(lista[0]?.codigo ?? '')
  const [mes, setMes] = useState(meses.at(-1)!)
  const [idModelo, setIdModelo] = useState(mejorModelo().id)
  const [consulta, setConsulta] = useState<{ codigo: string; mes: string; modelo: string } | null>(null)

  function enviar(e: FormEvent) {
    e.preventDefault()
    setConsulta({ codigo, mes, modelo: idModelo })
  }

  const estacion = consulta && lista.find(e => e.codigo === consulta.codigo)
  const modelo = consulta && modeloPorId(consulta.modelo)
  const resultado = consulta && prediccion(consulta.codigo, consulta.mes, consulta.modelo)
  const anios = [...new Set(meses.map(m => m.slice(0, 4)))].reverse()

  return (
    <>
      <Encabezado antetitulo="PRONÓSTICO MENSUAL" titulo="Predicción de sequía"
        descripcion="Elige una estación y el mes a pronosticar (t+1). El modelo estima la probabilidad de que el SPI-3 de ese mes sea ≤ −1." />
      <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
        <form className="panel content-panel grid gap-4 self-start" onSubmit={enviar}>
          <div className="section-heading"><h2>Configura la predicción</h2><Ayuda /></div>
          <Selector etiqueta="Estación meteorológica" valor={codigo} onCambio={setCodigo}>
            {lista.map(e => <option key={e.codigo} value={e.codigo}>{e.nombre} ({e.provincia})</option>)}
          </Selector>
          <Selector etiqueta="Mes a pronosticar (t+1)" valor={mes} onCambio={setMes}>
            {anios.map(a => (
              <optgroup key={a} label={a}>
                {meses.filter(m => m.startsWith(a)).reverse().map(m => <option key={m} value={m}>{nombreMes(m)}</option>)}
              </optgroup>
            ))}
          </Selector>
          <Selector etiqueta="Modelo" valor={idModelo} onCambio={setIdModelo}>
            {modelos.map(m => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </Selector>
          <button className="primary-button"><Icon name="spark" size={19} />Predecir</button>
        </form>
        <section className="panel content-panel result-panel" aria-live="polite">
          {!consulta || !estacion || !modelo ? (
            <div className="empty"><Icon name="spark" size={30} /><h2>Resultado de la predicción</h2>
              <p>Selecciona una estación, un mes y un modelo, y presiona «Predecir».</p></div>
          ) : !resultado ? (
            <div className="empty"><h2>Sin predicción</h2><p>No hay datos suficientes de {estacion.nombre} para {nombreMes(consulta.mes).toLowerCase()} (mes previo no válido).</p></div>
          ) : (
            <>
              <div className="eyebrow">PROBABILIDAD DE SEQUÍA · SPI-3 ≤ −1</div>
              <h2>{estacion.nombre}</h2>
              <p>{nombreMes(consulta.mes)} · {modelo.nombre}</p>
              <div className={`probability nivel-${nivel(resultado.probabilidad, modelo)}`}>{porcentaje(resultado.probabilidad)}</div>
              <Semaforo nivel={nivel(resultado.probabilidad, modelo)} />
              <p>{textoNivel(nivel(resultado.probabilidad, modelo), modelo.umbral)}</p>
              {resultado.observado !== null && (
                <p className="observado">Lo observado ese mes: <strong>{resultado.observado ? 'hubo sequía' : 'no hubo sequía'}</strong>
                  {esSequia(resultado, modelo) === resultado.observado ? ' · el modelo acertó.' : ' · el modelo falló.'}</p>
              )}
            </>
          )}
        </section>
      </div>
      {consulta && estacion && <ComparacionModelos codigo={consulta.codigo} mes={consulta.mes} />}
    </>
  )
}

function textoNivel(n: ReturnType<typeof nivel>, umbral: number) {
  if (n === 'alto') return `Sequía probable: la probabilidad supera el umbral del modelo (${porcentaje(umbral)}).`
  if (n === 'medio') return 'Riesgo medio: conviene seguir la evolución de la lluvia.'
  return 'Probabilidad baja de sequía para ese mes.'
}

function ComparacionModelos({ codigo, mes }: { codigo: string; mes: string }) {
  return (
    <section className="panel content-panel mt-5">
      <h2>Comparar modelos</h2>
      <p className="muted mb-3">Misma estación y mes con cada modelo. El nivel «alto» depende del umbral de cada uno.</p>
      <div className="table-wrap">
        <table>
          <thead><tr><th scope="col">Modelo</th><th scope="col">Probabilidad</th><th scope="col">Umbral</th><th scope="col">Nivel</th></tr></thead>
          <tbody>
            {modelos.map(m => {
              const p = prediccion(codigo, mes, m.id)
              return (
                <tr key={m.id}>
                  <th scope="row">{m.nombre}</th>
                  <td>{p ? porcentaje(p.probabilidad) : '—'}</td>
                  <td>{porcentaje(m.umbral)}</td>
                  <td>{p ? <span className={`nivel-chip nivel-${nivel(p.probabilidad, m)}`}>{nivel(p.probabilidad, m)}</span> : '—'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

// ══════════════════════════════ Estaciones ══════════════════════════════

export function PaginaEstaciones() {
  const { usuario } = useSesion()
  const esAdmin = usuario?.rol === 'admin'
  const [version, setVersion] = useState(0) // fuerza la relectura tras editar
  const [activa, setActiva] = useState<number | null>(null)
  const [editando, setEditando] = useState<Estacion | null>(null)
  const lista = useMemo(() => estaciones(), [version])
  const estado = useMemo(() => estadoEstaciones(lista), [lista])
  const visibles = estado.filter(s => s.estacion.activa)

  return (
    <>
      <Encabezado antetitulo="RED METEOROLÓGICA" titulo="Estaciones SENAMHI"
        descripcion={`Las 12 estaciones del estudio, con su provincia, altitud y estado pronosticado para ${nombreMes(ultimoMesPronosticado()).toLowerCase()}.`} />
      <div className="dashboard-grid">
        <section className="panel content-panel">
          <div className="section-heading justify-between">
            <h2>Listado de estaciones</h2>
            {esAdmin && <button className="secondary-button" onClick={() => { restablecerEstaciones(); setVersion(v => v + 1) }}>Restablecer cambios</button>}
          </div>
          <div className="table-wrap mt-3">
            <table>
              <thead><tr>{['Estación', 'Código', 'Provincia', 'Altitud', 'Estado', ...(esAdmin ? ['Gestión'] : [])].map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
              <tbody>
                {estado.map(s => (
                  <tr key={s.estacion.codigo} className={s.estacion.activa ? '' : 'fila-inactiva'}>
                    <th scope="row">{s.estacion.nombre}<span className="sub">{s.estacion.distrito}</span></th>
                    <td>{s.estacion.codigo}</td>
                    <td>{s.estacion.provincia}</td>
                    <td>{s.estacion.altitud.toLocaleString('es-PE')} m</td>
                    <td>{s.estacion.activa ? <Estado riesgo={s.riesgo} /> : <span className="status status-off"><i />Inactiva</span>}</td>
                    {esAdmin && (
                      <td className="acciones">
                        <button className="icon-button" aria-label={`Editar ${s.estacion.nombre}`} onClick={() => setEditando(s.estacion)}><Icon name="edit" size={17} /></button>
                        <label className="switch">
                          <input type="checkbox" checked={s.estacion.activa} aria-label={`${s.estacion.nombre} activa`}
                            onChange={e => { guardarEstacion(s.estacion.codigo, { activa: e.target.checked }); setVersion(v => v + 1) }} />
                          <span>{s.estacion.activa ? 'Activa' : 'Inactiva'}</span>
                        </label>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {esAdmin && <p className="muted mt-3">Los cambios de estaciones se guardan en este navegador (simulación). Las inactivas no aparecen en Inicio ni en Predicción.</p>}
        </section>
        <section className="panel map-panel">
          <TituloTarjeta icono="map" titulo="Mapa de estaciones" subtitulo={`${visibles.length} activas`} />
          <AyacuchoMap stations={puntosMapa(visibles)} active={activa} onSelect={setActiva} />
          <LeyendaMapa />
        </section>
      </div>
      {editando && <EditorEstacion estacion={editando} onCerrar={() => setEditando(null)} onGuardado={() => { setEditando(null); setVersion(v => v + 1) }} />}
    </>
  )
}

function EditorEstacion({ estacion, onCerrar, onGuardado }: { estacion: Estacion; onCerrar: () => void; onGuardado: () => void }) {
  const [nombre, setNombre] = useState(estacion.nombre)
  const [provincia, setProvincia] = useState(estacion.provincia)
  const [distrito, setDistrito] = useState(estacion.distrito)
  const [altitud, setAltitud] = useState(String(estacion.altitud))
  const [error, setError] = useState<string | null>(null)
  function guardar(e: FormEvent) {
    e.preventDefault()
    const alt = Number(altitud)
    if (!nombre.trim() || !provincia.trim()) return setError('El nombre y la provincia son obligatorios.')
    if (!Number.isFinite(alt) || alt < 0 || alt > 6800) return setError('La altitud debe estar entre 0 y 6 800 m.')
    guardarEstacion(estacion.codigo, { nombre: nombre.trim(), provincia: provincia.trim(), distrito: distrito.trim(), altitud: alt })
    onGuardado()
  }
  return (
    <div className="modal-fondo" onClick={onCerrar}>
      <form className="panel modal" role="dialog" aria-modal="true" aria-labelledby="titulo-editor" onClick={e => e.stopPropagation()} onSubmit={guardar}
        onKeyDown={e => e.key === 'Escape' && onCerrar()}>
        <h2 id="titulo-editor">Editar estación {estacion.codigo}</h2>
        {[['Nombre', nombre, setNombre], ['Provincia', provincia, setProvincia], ['Distrito', distrito, setDistrito], ['Altitud (m)', altitud, setAltitud]].map(([etq, val, set]) => (
          <label className="field" key={etq as string}><span>{etq as string}</span>
            <input value={val as string} onChange={e => (set as (v: string) => void)(e.target.value)} inputMode={etq === 'Altitud (m)' ? 'numeric' : undefined} /></label>
        ))}
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="modal-acciones"><button type="button" className="secondary-button" onClick={onCerrar}>Cancelar</button><button className="primary-button">Guardar</button></div>
      </form>
    </div>
  )
}

// ══════════════════════════════ Datos históricos ══════════════════════════════

export function PaginaHistoricos() {
  const lista = estacionesActivas()
  const anios = aniosDisponibles()
  const [codigo, setCodigo] = useState(lista[0]?.codigo ?? '')
  const [desde, setDesde] = useState(String(anios.at(-5)))
  const [hasta, setHasta] = useState(String(anios.at(-1)))
  const [pagina, setPagina] = useState(0)
  const [d, h] = Number(desde) <= Number(hasta) ? [desde, hasta] : [hasta, desde]
  const datos = serie(codigo, `${d}-01`, `${h}-12`)
  const estacion = lista.find(e => e.codigo === codigo)
  const filas = [...datos].reverse()
  const paginas = Math.max(1, Math.ceil(filas.length / 12))
  const meses = datos.filter(r => r.spi3 !== null)
  const sequias = meses.filter(r => (r.spi3 as number) <= -1).length

  const cambiarFiltro = (f: (v: string) => void) => (v: string) => { f(v); setPagina(0) }

  return (
    <>
      <Encabezado antetitulo="SERIES METEOROLÓGICAS" titulo="Datos históricos"
        descripcion={`Lluvia mensual y SPI-3 por estación entre ${periodo.desde.slice(0, 4)} y ${periodo.hasta.slice(0, 4)}.`} />
      <section className="panel content-panel">
        <div className="grid items-end gap-4 sm:grid-cols-[1.4fr_1fr_1fr_auto]">
          <Selector etiqueta="Estación" valor={codigo} onCambio={cambiarFiltro(setCodigo)}>
            {lista.map(e => <option key={e.codigo} value={e.codigo}>{e.nombre}</option>)}
          </Selector>
          <Selector etiqueta="Desde" valor={desde} onCambio={cambiarFiltro(setDesde)}>{anios.map(a => <option key={a}>{a}</option>)}</Selector>
          <Selector etiqueta="Hasta" valor={hasta} onCambio={cambiarFiltro(setHasta)}>{anios.map(a => <option key={a}>{a}</option>)}</Selector>
          <button className="secondary-button" disabled={!datos.length} onClick={() => descargarCSV(
            `qhawai-${estacion?.nombre.toLowerCase().replace(/\s+/g, '-')}-${d}-${h}.csv`,
            ['estacion', 'codigo', 'mes', 'lluvia_mm', 'spi_3', 'estado'],
            datos.map(r => [estacion?.nombre ?? '', codigo, r.mes, r.lluvia, r.spi3, r.spi3 === null ? '' : r.spi3 <= -1 ? 'Sequía' : 'Normal']),
          )}><Icon name="download" size={18} />Descargar CSV</button>
        </div>
        <p className="muted mt-3">{meses.length} meses con SPI-3 · {sequias} en sequía ({meses.length ? porcentaje(sequias / meses.length) : '—'}) · Los meses con menos del 90 % de días con dato no tienen valor.</p>
      </section>
      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <section className="panel content-panel">
          <div className="section-heading"><h2>Lluvia mensual</h2></div>
          <p className="muted mb-3">{estacion?.nombre} · milímetros por mes</p>
          <GraficoSerie datos={datos.map(r => ({ mes: r.mes, valor: r.lluvia }))} tipo="barras" unidad="mm" descripcion={`Lluvia mensual de ${estacion?.nombre}`} />
        </section>
        <section className="panel content-panel">
          <div className="section-heading"><h2>SPI-3</h2><Ayuda /></div>
          <p className="muted mb-3">{estacion?.nombre} · índice estandarizado</p>
          <GraficoSerie datos={datos.map(r => ({ mes: r.mes, valor: r.spi3 }))} tipo="linea" umbral={-1} unidad="" descripcion={`SPI-3 de ${estacion?.nombre}. ${AYUDA_SPI}`} />
          <p className="muted"><span className="dash-key" /> Umbral de sequía (−1) · puntos guindos = meses en sequía</p>
        </section>
      </div>
      <section className="panel content-panel mt-5">
        <h2>Registros mensuales</h2>
        <div className="table-wrap mt-3">
          <table>
            <thead><tr>{['Mes', 'Lluvia (mm)', 'SPI-3', 'Estado observado'].map(t => <th scope="col" key={t}>{t}</th>)}</tr></thead>
            <tbody>
              {filas.slice(pagina * 12, pagina * 12 + 12).map(r => (
                <tr key={r.mes}>
                  <th scope="row">{nombreMes(r.mes)}</th>
                  <td>{r.lluvia === null ? '—' : decimal(r.lluvia, 1)}</td>
                  <td>{decimal(r.spi3)}</td>
                  <td>{r.spi3 === null ? 'Sin dato' : r.spi3 <= -1 ? 'Sequía' : 'Normal'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="muted" aria-live="polite">Página {pagina + 1} de {paginas}</p>
          <div className="flex gap-2">
            <button className="secondary-button" onClick={() => setPagina(pagina - 1)} disabled={!pagina}>Anterior</button>
            <button className="secondary-button" onClick={() => setPagina(pagina + 1)} disabled={pagina + 1 >= paginas}>Siguiente</button>
          </div>
        </div>
      </section>
    </>
  )
}
