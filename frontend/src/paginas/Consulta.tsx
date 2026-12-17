// Páginas de consulta (todos los roles): Inicio, Predicción, Estaciones y Datos históricos.
import { useMemo, useState, type FormEvent } from 'react'
import { useSesion } from '../auth/SesionContext'
import {
  Ayuda, AYUDA_SPI, descargarCSV, Encabezado, Estado, Selector, Semaforo, TituloTarjeta,
} from '../componentes/Comunes'
import { GraficoSerie } from '../componentes/GraficoSerie'
import { COLOR_NIVEL, MapaEstaciones } from '../componentes/MapaEstaciones'
import { SelectorModelo } from '../componentes/SelectorModelo'
import {
  escenarios, aniosDisponibles, decimal, esSequia, estaciones, estacionesActivas, guardarEstacion, mesAnterior, mesesPronosticados,
  modeloActivo, modeloFinal, nivel, nombreMes, porcentaje, prediccion, restablecerEstaciones, serie, ultimoMesPronosticado, umbral,
  umbralMedio,
} from '../data/fuente'
import type { Estacion } from '../data/tipos'
import { irA } from '../rutas'
import { Icon, ProjectArt, type IconName } from '../Visuals'

/** Estado de cada estación para el último mes pronosticado (modelo elegido en el selector). */
function estadoEstaciones(lista: Estacion[]) {
  const mes = ultimoMesPronosticado()
  return lista.map(e => {
    const p = prediccion(e.codigo, mes)
    return { estacion: e, prediccion: p, nivel: p ? nivel(p.probabilidad) : null }
  })
}

// ══════════════════════════════ Inicio ══════════════════════════════

export function PaginaInicio() {
  const [activa, setActiva] = useState<string | null>(null)
  const estado = useMemo(() => estadoEstaciones(estacionesActivas()), [])
  const mes = ultimoMesPronosticado()
  const enRiesgo = estado.filter(s => s.nivel === 'alto').length
  const sinPronostico = estado.filter(s => !s.nivel).length
  const modelo = modeloActivo()
  const tarjetas: { icono: IconName; tono: string; etiqueta: string; valor: string; nota: string }[] = [
    { icono: 'pin', tono: 'wine', etiqueta: 'Estaciones monitoreadas', valor: String(estado.length), nota: 'Red SENAMHI · Ayacucho' },
    { icono: 'alert', tono: 'amber', etiqueta: 'Estaciones en riesgo', valor: String(enRiesgo),
      nota: `Sequía probable en ${nombreMes(mes).toLowerCase()}${sinPronostico ? ` · ${sinPronostico} sin pronóstico` : ''}` },
    { icono: 'calendar', tono: 'green', etiqueta: 'Último mes con datos', valor: nombreMes(mesAnterior(mes), true), nota: 'Serie 1993 – 2025' },
    { icono: 'award', tono: 'wine', etiqueta: modelo.ranura === 'mejor' ? 'Modelo en uso (plan de pago)' : 'Modelo en uso', valor: modelo.nombre,
      nota: `F1 en prueba · ${decimal(modelo.f1Prueba)} · umbral ${porcentaje(modelo.umbral)}` },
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
      <section className="panel content-panel mt-6"><SelectorModelo /></section>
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
          <MapaEstaciones puntos={estado} activa={activa} onSeleccion={setActiva} />
          <LeyendaMapa />
        </section>
        <section className="panel stations-panel">
          <TituloTarjeta icono="list" titulo="Estado de estaciones" subtitulo={`Pronóstico · ${nombreMes(mes).toLowerCase()}`}>
            <span className="count-badge">{estado.length}</span>
          </TituloTarjeta>
          <div className="station-table-head"><span>Estación</span><span>Estado</span></div>
          <ul className="station-list" aria-label="Estado de las estaciones">
            {estado.map(s => (
              <li key={s.estacion.codigo}>
                <button type="button" className={activa === s.estacion.codigo ? 'selected-station' : ''} aria-pressed={activa === s.estacion.codigo}
                  onClick={() => setActiva(activa === s.estacion.codigo ? null : s.estacion.codigo)}>
                  <span className="station-name"><strong>{s.estacion.nombre}</strong><span>{s.estacion.provincia}</span></span>
                  <Estado nivel={s.nivel} />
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
  const umbral = modeloActivo().umbral
  const tramos = [
    ['bajo', `Bajo (< ${porcentaje(umbralMedio)})`],
    ['medio', `Medio (${porcentaje(umbralMedio)} – ${porcentaje(umbral)})`],
    ['alto', `Sequía probable (≥ ${porcentaje(umbral)})`],
    ['sinDato', 'Sin pronóstico'],
  ] as const
  return (
    <div className="map-footer">
      {tramos.map(([n, texto]) => <span key={n}><i style={{ background: COLOR_NIVEL[n] }} />{texto}</span>)}
      <span className="map-hint">Probabilidad de sequía. Toca un punto para ver su estado.</span>
    </div>
  )
}

// ══════════════════════════════ Predicción ══════════════════════════════

/** t+2 y t+3 desde el mismo último mes observado. NO son predicciones del modelo validadas. */
function Escenarios({ codigo, mes }: { codigo: string; mes: string }) {
  const lista = escenarios(codigo).filter(e => mesAnterior(mes) === e.fechaBase)
  if (!lista.length) return null
  return (
    <div className="escenarios mt-4">
      <h3>Escenario de los meses siguientes</h3>
      <ul>{lista.map(e => (
        <li key={e.horizonte}>{nombreMes(e.mesObjetivo)} (t+{e.horizonte}): <strong>{porcentaje(e.probabilidad)}</strong></li>
      ))}</ul>
      <p className="muted">Escenario, no pronóstico: supone que la lluvia de los meses intermedios será la normal (promedio 1993-2014). El modelo solo se evaluó a un mes.</p>
    </div>
  )
}

export function PaginaPrediccion() {
  const lista = estacionesActivas()
  const meses = mesesPronosticados()
  const [codigo, setCodigo] = useState(lista[0]?.codigo ?? '')
  const [mes, setMes] = useState(meses.at(-1)!)
  const [consulta, setConsulta] = useState<{ codigo: string; mes: string } | null>(null)

  function enviar(e: FormEvent) {
    e.preventDefault()
    setConsulta({ codigo, mes })
  }

  const estacion = consulta && lista.find(e => e.codigo === consulta.codigo)
  const resultado = consulta && prediccion(consulta.codigo, consulta.mes)
  const anios = [...new Set(meses.map(m => m.slice(0, 4)))].reverse()
  const modelo = modeloActivo()

  return (
    <>
      <Encabezado antetitulo="PRONÓSTICO MENSUAL" titulo="Predicción de sequía"
        descripcion={`Elige una estación y el mes a pronosticar (t+1). El ${modelo.nombre.toLowerCase()} estima la probabilidad de que el SPI-3 de ese mes sea ≤ −1.`} />
      <section className="panel content-panel mb-5"><SelectorModelo /></section>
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
          <p className="muted">Modelo: <strong>{modelo.nombre}</strong> · umbral de decisión {porcentaje(modelo.umbral)} (elegido en validación).
            {modelo.ranura === 'mejor' && ' El Random Forest solo tiene el pronóstico vigente; el histórico es del árbol.'}</p>
          <button className="primary-button"><Icon name="spark" size={19} />Predecir</button>
        </form>
        <section className="panel content-panel result-panel" aria-live="polite">
          {!consulta || !estacion ? (
            <div className="empty"><Icon name="spark" size={30} /><h2>Resultado de la predicción</h2>
              <p>Selecciona una estación y un mes, y presiona «Predecir».</p></div>
          ) : !resultado ? (
            <div className="empty"><h2>Sin pronóstico</h2><p>No hay datos suficientes de {estacion.nombre} para {nombreMes(consulta.mes).toLowerCase()}: {nombreMes(mesAnterior(consulta.mes)).toLowerCase()} no tiene un mes válido (≥ 90 % de días con dato).</p></div>
          ) : (
            <>
              <div className="eyebrow">PROBABILIDAD DE SEQUÍA · SPI-3 ≤ −1</div>
              <h2>{estacion.nombre}</h2>
              <p>{nombreMes(consulta.mes)} · {modelo.nombre} · SPI-3 de {nombreMes(mesAnterior(consulta.mes)).toLowerCase()}: {decimal(resultado.spi3)}</p>
              <div className={`probability nivel-${nivel(resultado.probabilidad)}`}>{porcentaje(resultado.probabilidad)}</div>
              <Semaforo nivel={nivel(resultado.probabilidad)} />
              <p>{textoNivel(nivel(resultado.probabilidad))}</p>
              {resultado.observado !== null && (
                <p className="observado">Lo observado ese mes: <strong>{resultado.observado ? 'hubo sequía' : 'no hubo sequía'}</strong>
                  {esSequia(resultado) === resultado.observado ? ' · el modelo acertó.' : ' · el modelo falló.'}</p>
              )}
              <Escenarios codigo={estacion.codigo} mes={consulta.mes} />
            </>
          )}
        </section>
      </div>
    </>
  )
}

function textoNivel(n: ReturnType<typeof nivel>) {
  if (n === 'alto') return `Sequía probable: la probabilidad alcanza el umbral del modelo (${porcentaje(modeloActivo().umbral)}).`
  if (n === 'medio') return 'Riesgo medio: conviene seguir la evolución de la lluvia.'
  return 'Probabilidad baja de sequía para ese mes.'
}

// ══════════════════════════════ Estaciones ══════════════════════════════

export function PaginaEstaciones() {
  const { usuario } = useSesion()
  const esAdmin = usuario?.rol === 'admin'
  const [version, setVersion] = useState(0) // fuerza la relectura tras editar
  const [activa, setActiva] = useState<string | null>(null)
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
                    <td>{s.estacion.activa ? <Estado nivel={s.nivel} /> : <span className="status status-off"><i />Inactiva</span>}</td>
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
          <MapaEstaciones puntos={visibles} activa={activa} onSeleccion={setActiva} />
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
  const conDato = datos.filter(r => r.sequia !== null)
  const sequias = conDato.filter(r => r.sequia).length

  const cambiarFiltro = (f: (v: string) => void) => (v: string) => { f(v); setPagina(0) }

  return (
    <>
      <Encabezado antetitulo="SERIES METEOROLÓGICAS" titulo="Datos históricos"
        descripcion={`SPI-3 observado y probabilidad de sequía que dio el ${modeloFinal.nombre.toLowerCase()} por estación entre ${anios[0]} y ${anios.at(-1)}.`} />
      <section className="panel content-panel">
        <div className="grid items-end gap-4 sm:grid-cols-[1.4fr_1fr_1fr_auto]">
          <Selector etiqueta="Estación" valor={codigo} onCambio={cambiarFiltro(setCodigo)}>
            {lista.map(e => <option key={e.codigo} value={e.codigo}>{e.nombre}</option>)}
          </Selector>
          <Selector etiqueta="Desde" valor={desde} onCambio={cambiarFiltro(setDesde)}>{anios.map(a => <option key={a}>{a}</option>)}</Selector>
          <Selector etiqueta="Hasta" valor={hasta} onCambio={cambiarFiltro(setHasta)}>{anios.map(a => <option key={a}>{a}</option>)}</Selector>
          <button className="secondary-button" disabled={!datos.length} onClick={() => descargarCSV(
            `qhawai-${estacion?.nombre.toLowerCase().replace(/\s+/g, '-')}-${d}-${h}.csv`,
            ['estacion', 'codigo', 'mes', 'spi_3', 'sequia_observada', 'prob_sequia_modelo'],
            datos.map(r => [estacion?.nombre ?? '', codigo, r.mes, r.spi3, r.sequia === null ? '' : r.sequia ? 'Sí' : 'No', r.probabilidad]),
          )}><Icon name="download" size={18} />Descargar CSV</button>
        </div>
        <p className="muted mt-3">{conDato.length} meses con dato · {sequias} en sequía ({conDato.length ? porcentaje(sequias / conDato.length) : '—'}) · Los meses con menos del 90 % de días con dato no tienen valor.</p>
      </section>
      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <section className="panel content-panel">
          <div className="section-heading"><h2>SPI-3</h2><Ayuda /></div>
          <p className="muted mb-3">{estacion?.nombre} · índice estandarizado</p>
          <GraficoSerie datos={datos.map(r => ({ mes: r.mes, valor: r.spi3 }))} tipo="linea" umbral={-1} unidad="" descripcion={`SPI-3 de ${estacion?.nombre}. ${AYUDA_SPI}`} />
          <p className="muted"><span className="dash-key" /> Umbral de sequía (−1) · puntos guindos = meses en sequía</p>
        </section>
        <section className="panel content-panel">
          <div className="section-heading"><h2>Probabilidad pronosticada</h2></div>
          <p className="muted mb-3">{estacion?.nombre} · {modeloFinal.nombre}, un mes antes</p>
          <GraficoSerie datos={datos.map(r => ({ mes: r.mes, valor: r.probabilidad === null ? null : Math.round(r.probabilidad * 100) }))}
            tipo="barras" umbral={Math.round(umbral * 100)} riesgoSiMayor eje={[0, 100, 25]} unidad="%"
            descripcion={`Probabilidad de sequía pronosticada para ${estacion?.nombre}`} />
          <p className="muted"><span className="dash-key" /> Umbral del modelo ({porcentaje(umbral)}) · barras guindas = sequía pronosticada</p>
        </section>
      </div>
      <section className="panel content-panel mt-5">
        <h2>Registros mensuales</h2>
        <div className="table-wrap mt-3">
          <table>
            <thead><tr>{['Mes', 'SPI-3', 'Estado observado', 'Probabilidad del modelo'].map(t => <th scope="col" key={t}>{t}</th>)}</tr></thead>
            <tbody>
              {filas.slice(pagina * 12, pagina * 12 + 12).map(r => (
                <tr key={r.mes}>
                  <th scope="row">{nombreMes(r.mes)}</th>
                  <td>{decimal(r.spi3)}</td>
                  <td>{r.sequia === null ? 'Sin dato' : r.sequia ? 'Sequía' : 'Normal'}</td>
                  <td>{r.probabilidad === null ? '—' : <span className={`nivel-chip nivel-${nivel(r.probabilidad, umbral)}`}>{porcentaje(r.probabilidad)}</span>}</td>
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
