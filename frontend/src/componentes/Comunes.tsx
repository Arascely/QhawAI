import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'
import type { Nivel } from '../data/fuente'
import type { Estacion } from '../data/tipos'
import { Icon, type IconName } from '../Visuals'
import mapa from '../data/mapa-ayacucho.json'

export const AYUDA_SPI =
  'El SPI-3 (Índice Estandarizado de Precipitación) compara la lluvia acumulada de 3 meses con lo normal para esa época. Un valor ≤ −1 indica sequía.'

export function Ayuda({ texto = AYUDA_SPI, etiqueta = '¿Qué es el SPI-3?' }: { texto?: string; etiqueta?: string }) {
  const [abierta, setAbierta] = useState(false)
  return (
    <span className="help">
      <button type="button" aria-label={etiqueta} aria-expanded={abierta} onClick={() => setAbierta(!abierta)}
        onBlur={() => setAbierta(false)} onKeyDown={e => e.key === 'Escape' && setAbierta(false)}>
        <Icon name="info" size={17} />
      </button>
      <span role="tooltip" className={abierta ? 'visible-tip' : ''}>{texto}</span>
    </span>
  )
}

export function Estado({ riesgo }: { riesgo: boolean }) {
  return <span className={`status ${riesgo ? 'status-risk' : 'status-normal'}`}><i />{riesgo ? 'Sequía probable' : 'Normal'}</span>
}

export function TituloTarjeta({ icono, titulo, subtitulo, children }: { icono: IconName; titulo: string; subtitulo: string; children?: ReactNode }) {
  return (
    <div className="card-title">
      <div className="card-title-icon"><Icon name={icono} size={21} /></div>
      <div className="min-w-0 flex-1"><h2>{titulo}</h2><p>{subtitulo}</p></div>
      {children}
    </div>
  )
}

export function Selector({ etiqueta, valor, onCambio, children }: { etiqueta: string; valor: string; onCambio: (v: string) => void; children: ReactNode }) {
  return (
    <label className="field">
      <span>{etiqueta}</span>
      <select value={valor} onChange={e => onCambio(e.target.value)}>{children}</select>
    </label>
  )
}

interface PropsCampo extends InputHTMLAttributes<HTMLInputElement> {
  etiqueta: string
  error?: string | null
  ayuda?: string
}

export function CampoTexto({ etiqueta, error, ayuda, type, ...resto }: PropsCampo) {
  const id = useId()
  const [visible, setVisible] = useState(false)
  const esClave = type === 'password'
  return (
    <div className="field">
      <label htmlFor={id}>{etiqueta}</label>
      <div className="input-wrap">
        <input id={id} type={esClave && visible ? 'text' : type} aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : ayuda ? `${id}-ayuda` : undefined} {...resto} />
        {esClave && (
          <button type="button" className="input-icon" aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'} onClick={() => setVisible(!visible)}>
            <Icon name={visible ? 'eyeOff' : 'eye'} size={18} />
          </button>
        )}
      </div>
      {error ? <span className="field-error" id={`${id}-error`} role="alert">{error}</span>
        : ayuda && <span className="field-hint" id={`${id}-ayuda`}>{ayuda}</span>}
    </div>
  )
}

export function Aviso({ tipo, children }: { tipo: 'ok' | 'error' | 'info'; children: ReactNode }) {
  return <div className={`aviso aviso-${tipo}`} role={tipo === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Encabezado({ antetitulo, titulo, descripcion, children }: { antetitulo: string; titulo: string; descripcion: string; children?: ReactNode }) {
  return (
    <div className="page-head">
      <div><div className="eyebrow">{antetitulo}</div><h1>{titulo}</h1><p>{descripcion}</p></div>
      {children}
    </div>
  )
}

const ETIQUETA_NIVEL: Record<Nivel, string> = { bajo: 'Bajo', medio: 'Medio', alto: 'Alto' }

export function Semaforo({ nivel }: { nivel: Nivel }) {
  return (
    <div className="traffic" role="img" aria-label={`Nivel ${ETIQUETA_NIVEL[nivel].toLowerCase()}`}>
      {(['bajo', 'medio', 'alto'] as const).map(n => <span key={n} className={n === nivel ? 'traffic-active' : ''}>{ETIQUETA_NIVEL[n]}</span>)}
    </div>
  )
}

/** Proyecta lat/lon al lienzo del mapa (misma proyección que scripts/generar_mapa_ayacucho.py). */
export function posicionMapa(e: Pick<Estacion, 'lat' | 'lon'>) {
  const { oeste, norte, escala, coseno } = mapa.vista
  return { x: (e.lon - oeste) * escala * coseno, y: (norte - e.lat) * escala }
}

export function descargarCSV(nombreArchivo: string, encabezados: string[], filas: (string | number | null)[][]) {
  const escapar = (v: string | number | null) => {
    const texto = v === null ? '' : String(v)
    return /[",;\n]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto
  }
  const csv = [encabezados, ...filas].map(f => f.map(escapar).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' }))
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombreArchivo
  enlace.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const iniciales = (nombre: string) =>
  nombre.trim().split(/\s+/).slice(0, 2).map(p => p.charAt(0).toUpperCase()).join('') || '?'

export const CORREO_VALIDO = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
