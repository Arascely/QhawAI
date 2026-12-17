// Ciclo mensual (solo modo API): carga del CSV de SENAMHI, reentrenamiento y desempeño real.
import { useEffect, useState, type ChangeEvent } from 'react'
import { mensajeApi } from '../auth/SesionContext'
import {
  actualizarDatos, confirmarCsv, obtenerDesempeno, previsualizarCsv, reentrenar,
  type Desempeno, type MetricasOperacion, type ResultadoCarga, type ResultadoReentreno, type ResumenCarga,
} from '../backend/datosApi'
import { Aviso, Encabezado, Selector, TituloTarjeta } from '../componentes/Comunes'
import { decimal, nombreMes, porcentaje } from '../data/fuente'

const MAXIMO_BYTES = 10 * 1024 * 1024
const siNo = (v: boolean) => (v ? 'Sí' : 'No')

export function PaginaCargaDatos() {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [resumen, setResumen] = useState<ResumenCarga | null>(null)
  const [resultado, setResultado] = useState<ResultadoCarga | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function elegir(e: ChangeEvent<HTMLInputElement>) {
    const elegido = e.target.files?.[0] ?? null
    setArchivo(elegido)
    setResumen(null)
    setResultado(null)
    setError(null)
    if (!elegido) return
    if (elegido.size > MAXIMO_BYTES) return setError('El archivo supera 10 MB.')
    setOcupado(true)
    try {
      setResumen(await previsualizarCsv(elegido))
    } catch (err) {
      setError(mensajeApi(err, 'No se pudo leer el archivo.'))
    } finally {
      setOcupado(false)
    }
  }

  async function confirmar() {
    if (!archivo) return
    setOcupado(true)
    setError(null)
    try {
      setResultado(await confirmarCsv(archivo))
      setResumen(null)
      await actualizarDatos()
    } catch (err) {
      setError(mensajeApi(err, 'No se pudo cargar el archivo.'))
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = !resumen || resumen.duplicado || ocupado

  return (
    <>
      <Encabezado antetitulo="CICLO MENSUAL" titulo="Carga de datos"
        descripcion="Sube el CSV diario que descargas del SENAMHI (una estación, un mes). Primero verás un resumen; nada se guarda hasta que confirmes." />
      <section className="panel content-panel grid gap-4">
        <TituloTarjeta icono="download" titulo="Archivo del SENAMHI" subtitulo="La primera línea debe decir «Estación: … - Código: … - Periodo: AAAA-MM»." />
        <label className="field">
          <span>Archivo CSV</span>
          <input type="file" accept=".csv,text/csv" onChange={elegir} disabled={ocupado} />
        </label>
        {ocupado && <p className="muted">Procesando…</p>}
        {error && <Aviso tipo="error">{error}</Aviso>}
        {resumen && <ResumenPrevio resumen={resumen} />}
        {resumen && (
          <div className="flex flex-wrap gap-3">
            <button className="primary-button" onClick={confirmar} disabled={bloqueado}>Confirmar carga</button>
            <button className="secondary-button" onClick={() => { setResumen(null); setArchivo(null) }} disabled={ocupado}>Cancelar</button>
          </div>
        )}
        {resultado && <ResultadoConfirmado resultado={resultado} />}
      </section>
      <Reentrenamiento />
    </>
  )
}

function ResumenPrevio({ resumen: r }: { resumen: ResumenCarga }) {
  const filas: [string, string][] = [
    ['Estación', `${r.estacion.nombre} (${r.estacion.codigo})`],
    ['Periodo', nombreMes(r.periodo)],
    ['Días con lluvia válida', `${r.dias_con_lluvia_valida} de ${r.dias_en_mes} (mínimo ${r.minimo_dias_validos})`],
    ['Días sin dato (S/D)', String(r.dias_sin_dato)],
    ['Valores -888 (traza → 0)', String(r.valores_888)],
    ['Lluvia del mes', r.precipitacion_mes_mm === null ? '—' : `${decimal(r.precipitacion_mes_mm, 1)} mm`],
    ['Temperatura máx. / mín. media', `${decimal(r.temp_max_media_c, 1)} / ${decimal(r.temp_min_media_c, 1)} °C`],
    ['Humedad relativa media', r.humedad_media === null ? '—' : `${decimal(r.humedad_media, 1)} %`],
    ['Filas rechazadas', String(r.rechazos.length)],
  ]
  return (
    <div className="grid gap-3">
      <div className="table-wrap">
        <table>
          <tbody>{filas.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody>
        </table>
      </div>
      {r.duplicado && <Aviso tipo="error">Este archivo ya fue cargado (mismo SHA-256).</Aviso>}
      {!r.mes_valido && <Aviso tipo="info">El mes tiene menos del 90 % de días con dato: quedará sin lluvia mensual y no se podrá predecir el mes siguiente.</Aviso>}
      {r.reemplaza && <Aviso tipo="info">Ya hay datos de {nombreMes(r.periodo).toLowerCase()} ({r.origen_previo}). Se reemplazarán.</Aviso>}
      {r.rechazos.length > 0 && (
        <ul className="muted">{r.rechazos.map(x => <li key={x.fila}>Fila {x.fila}: {x.motivo}</li>)}</ul>
      )}
      <p className="muted">SHA-256: <code>{r.sha256}</code></p>
    </div>
  )
}

function ResultadoConfirmado({ resultado: r }: { resultado: ResultadoCarga }) {
  const spi = r.spi3 ? Object.entries(r.spi3) : []
  return (
    <Aviso tipo={r.predicciones === 'pendientes' ? 'info' : 'ok'}>
      Carga guardada. {spi.map(([mes, valor]) => `SPI-3 de ${nombreMes(mes).toLowerCase()}: ${decimal(valor)}${valor <= -1 ? ' (sequía)' : ''}. `)}
      {r.predicciones_verificadas > 0 && `Se verificaron ${r.predicciones_verificadas} predicciones con el dato real. `}
      {r.predicciones === 'generadas' && 'Predicción del mes siguiente actualizada.'}
      {r.predicciones === 'pendientes' && 'El servicio del modelo no respondió: la predicción quedó pendiente.'}
    </Aviso>
  )
}

function Reentrenamiento() {
  const [resultado, setResultado] = useState<ResultadoReentreno | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [ranura, setRanura] = useState<'estandar' | 'mejor'>('estandar')

  async function ejecutar() {
    if (!window.confirm('¿Reentrenar el modelo? Tarda alrededor de un minuto.')) return
    setOcupado(true)
    setError(null)
    try {
      setResultado(await reentrenar(ranura))
      await actualizarDatos()
    } catch (err) {
      setError(mensajeApi(err, 'No se pudo reentrenar.'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="panel content-panel grid gap-4 mt-5">
      <TituloTarjeta icono="layers" titulo="Reentrenar el modelo"
        subtitulo="Entrena con 1993-2014 más los meses nuevos y elige umbral en 2015-2019. Solo se activa si su F1 en la prueba 2020-2025 no es menor que el del modelo activo." />
      <Selector etiqueta="Ranura" valor={ranura} onCambio={v => setRanura(v as 'estandar' | 'mejor')}>
        <option value="estandar">Estándar · todos los planes (mejor familia en validación: árbol)</option>
        <option value="mejor">Plan de pago · Agricultor Pro y Empresa (Random Forest)</option>
      </Selector>
      <button className="primary-button justify-self-start" onClick={ejecutar} disabled={ocupado}>{ocupado ? 'Entrenando…' : 'Reentrenar'}</button>
      {error && <Aviso tipo="error">{error}</Aviso>}
      {resultado && (
        <Aviso tipo={resultado.activado ? 'ok' : 'info'}>
          Versión {resultado.version} ({resultado.algoritmo}, umbral {decimal(resultado.umbral)}): F1 en prueba {decimal(resultado.metricas.prueba.f1, 3)}
          {resultado.metricas_activo_prueba && ` frente a ${decimal(resultado.metricas_activo_prueba.f1, 3)} de ${resultado.activo_anterior}`}.{' '}
          {resultado.activado ? 'Se activó.' : 'No se activó.'} {resultado.motivo}
        </Aviso>
      )}
    </section>
  )
}

function Tarjeta({ titulo, valor, ayuda }: { titulo: string; valor: string; ayuda: string }) {
  return (
    <div className="panel content-panel">
      <p className="muted">{titulo}</p>
      <p className="text-3xl font-semibold">{valor}</p>
      <p className="muted">{ayuda}</p>
    </div>
  )
}

const valor = (v: number | null) => (v === null ? '—' : decimal(v, 3))

export function PaginaDesempeno() {
  const [datos, setDatos] = useState<Desempeno | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    obtenerDesempeno().then(setDatos).catch(err => setError(mensajeApi(err, 'No se pudo obtener el desempeño.')))
  }, [])

  const m: MetricasOperacion | undefined = datos?.metricas
  const filas = datos?.filas.filter(f => f.horizonte === 1) ?? []
  return (
    <>
      <Encabezado antetitulo="MESES NUEVOS" titulo="Desempeño real"
        descripcion={`Lo que el modelo predijo frente a lo que pasó (SPI-3 ≤ −1), desde ${datos ? nombreMes(datos.desde).toLowerCase() : 'enero 2026'}. Solo cuenta la predicción a un mes; los escenarios t+2 y t+3 no se evalúan aquí.`} />
      {error && <Aviso tipo="error">{error}</Aviso>}
      {datos && m && (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Tarjeta titulo="Meses verificados" valor={String(m.n)} ayuda={`Modelo ${datos.modelo_version ?? '—'}`} />
            <Tarjeta titulo="F1" valor={valor(m.f1)} ayuda="Equilibrio entre precisión y recall." />
            <Tarjeta titulo="Recall" valor={valor(m.recall)} ayuda="Sequías reales que el modelo detectó." />
            <Tarjeta titulo="Exactitud balanceada" valor={valor(m.exactitud_balanceada)} ayuda="Promedio de aciertos en sequía y no sequía." />
          </div>
          {m.n === 0 && <div className="mt-4"><Aviso tipo="info">Todavía no hay meses nuevos verificados: aparecerán cuando se cargue el dato real del mes pronosticado.</Aviso></div>}
          {m.n > 0 && m.n < 30 && <p className="nota-honesta mt-4">Con {m.n} casos las métricas son muy inestables: un solo acierto o fallo las cambia mucho.</p>}
          {filas.length > 0 && (
            <section className="panel content-panel mt-5">
              <h2>Predicho frente a real</h2>
              <div className="table-wrap mt-3">
                <table>
                  <thead><tr><th scope="col">Mes</th><th scope="col">Estación</th><th scope="col">Probabilidad</th><th scope="col">Predijo sequía</th><th scope="col">SPI-3 real</th><th scope="col">Hubo sequía</th><th scope="col">Resultado</th></tr></thead>
                  <tbody>{filas.map(f => (
                    <tr key={`${f.mes}-${f.estacion_id}`}>
                      <td>{nombreMes(f.mes)}</td><td>{f.estacion}</td><td>{porcentaje(f.probabilidad)}</td>
                      <td>{siNo(f.predicho)}</td><td>{decimal(f.spi3_real)}</td><td>{siNo(f.real)}</td>
                      <td>{f.acierto ? 'Acierto' : 'Fallo'}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </>
  )
}
