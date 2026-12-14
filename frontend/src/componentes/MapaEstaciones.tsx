// Mapa interactivo de Ayacucho (Leaflet): capa base satelital (Esri, solo planes de pago) u
// OpenStreetMap, límites del INEI encima y las estaciones coloreadas por probabilidad de sequía.
import 'leaflet/dist/leaflet.css'
import { geoJSON, type PathOptions } from 'leaflet'
import type { Feature, FeatureCollection } from 'geojson'
import { useState } from 'react'
import { CircleMarker, GeoJSON, MapContainer, TileLayer, Tooltip } from 'react-leaflet'
import { tieneSatelite } from '../auth/planes'
import { useSesion } from '../auth/SesionContext'
import limitesJson from '../data/ayacucho-limites.json'
import { nivel, porcentaje, type Nivel } from '../data/fuente'
import type { Estacion, Prediccion } from '../data/tipos'
import { Icon } from '../Visuals'

const limites = limitesJson as unknown as FeatureCollection
const LIMITES_AYACUCHO = geoJSON(limites).getBounds()

type Capa = 'satelite' | 'osm'

/** Teselas. La satelital se puede cambiar (p. ej. con una API key de ArcGIS) con VITE_TESELAS_SATELITE. */
const CAPAS: Record<Capa, { nombre: string; url: string; atribucion: string; maxZoom: number }> = {
  satelite: {
    nombre: 'Satélite',
    url: import.meta.env.VITE_TESELAS_SATELITE
      || 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    atribucion: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community · Powered by <a href="https://www.esri.com">Esri</a>',
    maxZoom: 18,
  },
  osm: {
    nombre: 'Mapa',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    atribucion: '&copy; <a href="https://www.openstreetmap.org/copyright">colaboradores de OpenStreetMap</a>',
    maxZoom: 19,
  },
}

/** Color de cada nivel del semáforo (los mismos tonos que el resto de la app). */
export const COLOR_NIVEL: Record<Nivel | 'sinDato', string> = {
  bajo: '#3e6b48', medio: '#c8892b', alto: '#7b1e2b', sinDato: '#8a8d7c',
}

/** Relleno casi transparente del departamento (capa aparte para que la sombra del borde no lo oscurezca). */
function estiloRelleno(entidad?: Feature): PathOptions {
  return entidad?.properties?.tipo === 'departamento'
    ? { stroke: false, fillColor: '#ffffff', fillOpacity: 0.05 }
    : { stroke: false, fill: false }
}

function estiloLimite(entidad?: Feature): PathOptions {
  return entidad?.properties?.tipo === 'departamento'
    ? { color: '#ffffff', weight: 2, fill: false, className: 'limite-departamento' }
    : { color: '#ffffff', weight: 0.8, opacity: 0.75, fill: false, dashArray: '3 3' }
}

export interface PuntoMapa {
  estacion: Estacion
  prediccion: Prediccion | undefined
}

export function MapaEstaciones({ puntos, activa, onSeleccion }: {
  puntos: PuntoMapa[]
  activa: string | null
  onSeleccion: (codigo: string | null) => void
}) {
  const { usuario } = useSesion()
  const conSatelite = tieneSatelite(usuario?.plan)
  const [eleccion, setEleccion] = useState<Capa>('satelite')
  const capa: Capa = conSatelite ? eleccion : 'osm'
  const seleccionada = puntos.find(p => p.estacion.codigo === activa)

  return (
    <div className="map-canvas" role="region" aria-label="Mapa de las estaciones de Ayacucho">
      <MapContainer bounds={LIMITES_AYACUCHO} boundsOptions={{ padding: [8, 8] }} zoomSnap={0.25} scrollWheelZoom={false}
        className="mapa-leaflet">
        <TileLayer key={capa} url={CAPAS[capa].url} attribution={CAPAS[capa].atribucion} maxZoom={CAPAS[capa].maxZoom} />
        <GeoJSON data={limites} style={estiloRelleno} interactive={false} />
        <GeoJSON data={limites} style={estiloLimite} interactive={false} />
        {puntos.map(({ estacion, prediccion }) => {
          const n = prediccion ? nivel(prediccion.probabilidad) : 'sinDato'
          const elegida = estacion.codigo === activa
          return (
            <CircleMarker key={`${estacion.codigo}-${n}`} center={[estacion.lat, estacion.lon]} radius={elegida ? 11 : 8}
              className={`marcador-estacion marcador-${n}`}
              pathOptions={{ color: '#ffffff', weight: elegida ? 3 : 2, fillColor: COLOR_NIVEL[n], fillOpacity: 0.95 }}
              eventHandlers={{ click: () => onSeleccion(elegida ? null : estacion.codigo) }}>
              <Tooltip direction="top" offset={[0, -8]}>
                <strong>{estacion.nombre}</strong> · {prediccion ? porcentaje(prediccion.probabilidad) : 'sin pronóstico'}
              </Tooltip>
            </CircleMarker>
          )
        })}
      </MapContainer>
      <div className="map-capas" role="group" aria-label="Capa base del mapa">
        {(['satelite', 'osm'] as Capa[]).map(c => {
          const bloqueada = c === 'satelite' && !conSatelite
          return (
            <button key={c} type="button" aria-pressed={capa === c} disabled={bloqueada}
              title={bloqueada ? 'Disponible en planes de pago' : `Ver ${CAPAS[c].nombre.toLowerCase()}`}
              onClick={() => setEleccion(c)}>
              <Icon name={bloqueada ? 'lock' : c === 'satelite' ? 'satellite' : 'map'} size={15} />{CAPAS[c].nombre}
            </button>
          )
        })}
      </div>
      {!conSatelite && <span className="map-mejora"><Icon name="lock" size={13} />Satélite: requiere plan de pago</span>}
      {seleccionada && (
        <div className="map-popup" aria-live="polite">
          <strong>{seleccionada.estacion.nombre}</strong>
          <span>{seleccionada.prediccion ? `Probabilidad ${porcentaje(seleccionada.prediccion.probabilidad)}` : 'Sin pronóstico'}</span>
        </div>
      )}
    </div>
  )
}
