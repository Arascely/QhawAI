import type { CSSProperties, ReactNode } from 'react'
import mapa from './data/mapa-ayacucho.json'

const shapes = {
  home: <><path d="m3 10 9-7 9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 21v-7h6v7"/></>,
  spark: <><path d="m12 3 2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4zM19 2v4m-2-2h4"/></>,
  pin: <><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,
  layers: <><path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/></>,
  database: <><ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16"/>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-13 5h2m4 0h2"/></>,
  mountain: <path d="m2 19 7-12 3 5 3-9 7 16H2Zm4-7 3 2 2-2m2-4 2 2 2-2"/>,
  alert: <><path d="M10.3 4.2a2 2 0 0 1 3.4 0l7.1 12.6a2 2 0 0 1-1.7 3H4.9a2 2 0 0 1-1.7-3z"/><path d="M12 9v4m0 3h.01"/></>,
  award: <><circle cx="12" cy="9" r="6"/><path d="m8 14-2 7 6-3 6 3-2-7m-6-5 1.5 1.5L14 8"/></>,
  map: <><path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16"/></>,
  list: <><path d="M9 6h12M9 12h12M9 18h12M3 6h1m-1 6h1m-1 6h1"/></>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6"/>,
  download: <path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>,
  user: <><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></>,
  users: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/></>,
  logout: <path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 16l4-4-4-4m4 4H3"/>,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></>,
  eyeOff: <path d="m3 3 18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7a10 10 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2"/>,
  edit: <path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16zM13.5 6.5l4 4"/>,
  chevron: <path d="m6 9 6 6 6-6"/>,
  crest: <><path d="M12 2c-2.5 2-5.5 2.5-8.5 3v7c0 4.2 3.5 7.2 8.5 10 5-2.8 8.5-5.8 8.5-10V5c-3-.5-6-1-8.5-3Z"/><path d="M12 5c-1.8 1-3.3 1.5-6 2v5c0 3 2.5 5.5 6 7.5 3.5-2 6-4.5 6-7.5V7c-2.7-.5-4.2-1-6-2Z" strokeWidth=".8"/><path d="M8.5 10.5c1.4-.3 2.6 0 3.5 1 1-.9 2.1-1.3 3.5-1V14c-1.4-.3-2.5 0-3.5 1-1-.9-2.1-1.3-3.5-1zM12 11.5V15m0-7v.5" strokeWidth="1"/></>,
} satisfies Record<string, ReactNode>
export type IconName = keyof typeof shapes
export function Icon({ name, size = 24 }: { name: IconName; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">{shapes[name]}</svg>
}

export function ProjectArt() {
  const ridges = [
    'M-30 235 36 202 87 204 123 179 164 184 245 115 270 126 323 79 362 99 410 45 447 69 480 45 530 74 561 66 625 111 690 82',
    'M-24 242 44 226 98 224 128 200 177 201 233 154 261 146 291 160 326 140 373 116 401 122 437 96 475 113 502 87 537 109 569 105 605 132 681 116',
    'M-14 251 36 246 111 238 152 221 188 226 248 195 284 198 339 157 362 163 410 146 442 161 504 129 543 150 582 145 612 157 680 137',
  ]
  return <svg className="hero-art" viewBox="0 0 660 240" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
    <defs><linearGradient id="ridge-fill" x2="0" y2="1"><stop stopColor="#d08767" stopOpacity=".19"/><stop offset="1" stopColor="#a63f46" stopOpacity="0"/></linearGradient></defs>
    <circle cx="507" cy="80" r="40" fill="#e1a475" fillOpacity=".13" stroke="#e5a983" strokeOpacity=".28"/>
    <circle cx="507" cy="80" r="48" fill="none" stroke="#e5a983" strokeOpacity=".2" strokeDasharray="1 5"/>
    {ridges.map((r, i) => <path key={r} d={`${r} V255H-30Z`} fill="url(#ridge-fill)" stroke="#edb69a" strokeOpacity={.28 + i * .08} />)}
    {Array.from({ length: 10 }, (_, i) => <path key={i} d={`M${28 + i * 26} ${253 + i * 3} Q${235 + i * 4} ${227 - i * 7} ${307 + i * 12} ${215 - i * 7} T${509 + i * 3} ${190 - i * 7} T699 ${162 - i * 7}`} fill="none" stroke="#efad8c" strokeOpacity=".19"/>)}
    <path d="m365 55 5-3 5 3m-31 11 4-2 4 2" stroke="#f1c192" opacity=".55" fill="none"/>
  </svg>
}

type MapStation = { name: string; p: number; x: number; y: number; riesgo: boolean }
export function AyacuchoMap({ stations, active, onSelect }: { stations: MapStation[]; active: number | null; onSelect: (i: number | null) => void }) {
  const station = active === null ? null : stations[active]
  const { ancho, alto } = mapa.vista
  return <div className="map-canvas" style={{ aspectRatio: `${ancho} / ${alto}` }}>
    <svg className="map-art" viewBox={`0 0 ${ancho} ${alto}`} aria-hidden="true">
      <defs>
        <pattern id="map-grid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0v30" fill="none" stroke="#dedcd0" strokeWidth=".55" /></pattern>
        <linearGradient id="map-region" x2="1" y2="1"><stop stopColor="#e2e6d6"/><stop offset=".52" stopColor="#dddcc5"/><stop offset="1" stopColor="#d8dfc9"/></linearGradient>
      </defs>
      <rect width={ancho} height={alto} fill="#f0eee3"/><rect width={ancho} height={alto} fill="url(#map-grid)" />
      <g fill="#ebe9dc" stroke="#cfcdbb" strokeWidth=".9" strokeLinejoin="round">
        {mapa.vecinos.map(v => <path key={v.nombre} d={v.d} />)}
      </g>
      <path d={mapa.departamento} fill="url(#map-region)" />
      <g fill="none" stroke="#a4ae95" strokeWidth=".85" strokeLinejoin="round">
        {mapa.provincias.map(p => <path key={p.nombre} d={p.d}><title>{p.nombre}</title></path>)}
      </g>
      <path d={mapa.departamento} fill="none" stroke="#8c9b80" strokeWidth="2" strokeLinejoin="round"/>
      <g className="map-labels" textAnchor="middle">
        {mapa.vecinos.map(v => <text key={v.nombre} x={v.etiqueta[0]} y={v.etiqueta[1]}>{v.nombre.toUpperCase()}</text>)}
      </g>
      <g className="map-provincias" textAnchor="middle">
        {mapa.provincias.map(p => <text key={p.nombre} x={p.etiqueta[0]} y={p.etiqueta[1]}>{p.nombre}</text>)}
      </g>
    </svg>
    <div className="north" aria-hidden="true"><span>N</span><svg width="17" height="22" viewBox="0 0 18 23"><path d="M9 2 16 20 9 16 2 20Z" fill="#59674c"/><path d="M9 2v14l7 4Z" fill="#a1aa91"/></svg></div>
    {stations.map((s, i) => <button key={s.name} type="button" style={{ left: `${s.x / ancho * 100}%`, top: `${s.y / alto * 100}%` } as CSSProperties} className={`map-pin ${s.riesgo ? 'map-pin-risk' : ''}`} aria-label={`${s.name}: ${s.riesgo ? 'sequía probable' : 'normal'}`} aria-pressed={active === i} title={s.name} onClick={() => onSelect(active === i ? null : i)}><i /></button>)}
    {station && <div className="map-popup" aria-live="polite"><strong>{station.name}</strong><span>{station.riesgo ? 'Sequía probable' : 'Normal'} · {station.p} %</span></div>}
    <span className="map-scale">Límites: INEI</span>
  </div>
}
