import type { CSSProperties, ReactNode } from 'react'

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

const region = 'M280 21 308 26 313 43 327 48 322 71 341 84 331 108 347 124 354 143 340 163 354 178 347 195 366 204 368 223 388 230 391 247 413 249 432 269 447 273 444 291 456 309 445 331 418 337 386 325 368 333 343 315 324 319 306 309 283 320 262 303 237 307 233 289 213 277 208 254 187 244 197 225 180 207 198 188 187 173 203 158 197 142 218 129 215 110 234 100 231 86 252 77 251 56 267 49 265 33Z'
const boundary = [
  'M251 56 274 64 291 80 331 82', 'M231 86 250 101 278 111 291 80',
  'M215 110 241 122 259 117 278 111 305 123 321 109 331 108',
  'M197 142 218 149 241 142 241 122M218 149 219 172 197 187',
  'M241 142 265 151 291 143 305 123M265 151 263 172 246 182 219 172',
  'M291 143 302 166 322 173 340 163M302 166 284 184 263 172',
  'M180 207 217 218 246 203 246 182M246 203 273 214 284 184',
  'M322 173 310 188 316 217 347 195M273 214 295 228 316 217 338 228 368 223',
  'M187 244 224 239 242 253 277 245 295 228M277 245 286 267 270 283 237 307',
  'M316 217 326 242 315 259 286 267M326 242 351 252 388 230',
  'M315 259 327 279 324 319M351 252 348 275 327 279M348 275 378 285 386 325',
  'M378 285 400 277 413 249M400 277 419 294 456 309',
]

type MapStation = { name: string; p: number; x: number; y: number; riesgo: boolean }
export function AyacuchoMap({ stations, active, onSelect }: { stations: MapStation[]; active: number | null; onSelect: (i: number | null) => void }) {
  const station = active === null ? null : stations[active]
  return <div className="map-canvas">
    <svg className="map-art" viewBox="0 0 600 350" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <pattern id="map-grid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0v30" fill="none" stroke="#dedcd0" strokeWidth=".55" /></pattern>
        <clipPath id="ayacucho-outline"><path d={region} /></clipPath>
        <linearGradient id="map-region" x2="1" y2="1"><stop stopColor="#e2e6d6"/><stop offset=".52" stopColor="#dddcc5"/><stop offset="1" stopColor="#d8dfc9"/></linearGradient>
      </defs>
      <rect width="600" height="350" fill="#f0eee3"/><rect width="600" height="350" fill="url(#map-grid)" />
      <g fill="none" stroke="#d8d8c8" strokeWidth="1">
        <path d="M0 113 53 94 93 97 126 75 179 68 204 43 265 33M0 235l44 3 38-32 47-4 51 5M0 312l62-7 35 21 44-26 72-23M322 71l42-12 29 11 34-21 39 4 44-28 90-10M354 143l45-7 35 19 41-14 53 16 72-27M368 223l53-7 34 18 33-20 54 19 58-5M445 331l53-15 37 16 36-7 29 12"/>
        {Array.from({length: 12}, (_, i) => <path key={i} d={`M${-25+i*11} ${267+i*10} Q${80+i*9} ${173+i*11} ${107+i*13} ${222+i*7} T${237+i*12} ${227+i*5} T${440+i*13} ${189+i*7} T${638+i*10} ${221+i*8}`} opacity=".52" />)}
      </g>
      <path d={region} fill="url(#map-region)" stroke="#8c9b80" strokeWidth="2" strokeLinejoin="round"/>
      <g clipPath="url(#ayacucho-outline)">
        {Array.from({length: 19}, (_, i) => <path key={i} d={`M${124+i*9} 357 Q${109+i*14} ${289-i*4} ${182+i*14} ${223-i*1.5} T${236+i*11} ${126-i*6} T${332+i*12} ${11-i*3}`} fill="none" stroke="#a8b29a" opacity=".29" />)}
        {boundary.map(d => <path key={d} d={d} fill="none" stroke="#a4ae95" strokeWidth=".85" />)}
        <path d="M300 25q-19 25-4 54t-13 45q-29 34-11 64t-18 52q-11 19 13 34t50 49" fill="none" stroke="#f5f1de" strokeWidth="2" strokeDasharray="4 3"/>
      </g>
      <g className="map-labels" textAnchor="middle"><text x="117" y="64">HUANCAVELICA</text><text x="486" y="103">CUSCO</text><text x="491" y="187">APURÍMAC</text><text x="97" y="212">ICA</text><text x="510" y="306">AREQUIPA</text><text className="region-label" x="249" y="234">AYACUCHO</text></g>
    </svg>
    <div className="north" aria-hidden="true"><span>N</span><svg width="17" height="22" viewBox="0 0 18 23"><path d="M9 2 16 20 9 16 2 20Z" fill="#59674c"/><path d="M9 2v14l7 4Z" fill="#a1aa91"/></svg></div>
    {stations.map((s, i) => <button key={s.name} type="button" style={{ '--pin-x': `${s.x / 6}%`, top: `${s.y / 3.5}%` } as CSSProperties} className={`map-pin ${s.riesgo ? 'map-pin-risk' : ''}`} aria-label={`${s.name}: ${s.riesgo ? 'sequía probable' : 'normal'}`} aria-pressed={active === i} title={s.name} onClick={() => onSelect(active === i ? null : i)}><i /></button>)}
    {station && <div className="map-popup" aria-live="polite"><strong>{station.name}</strong><span>{station.riesgo ? 'Sequía probable' : 'Normal'} · {station.p} %</span></div>}
    <span className="map-scale">Mapa esquemático</span>
  </div>
}
