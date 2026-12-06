import { useEffect, useMemo, useState } from 'react';
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet';
import type { PathOptions } from 'leaflet';
import { api, type CapaGeoJSON } from '../api';
import { colorRiesgo, OPACIDAD_CONFIANZA } from '../colores';
import { Leyenda } from '../componentes/Leyenda';
import { useSesion } from '../sesion';

type Modo = 'calor' | 'coropletico';

interface Estaciones {
  features: {
    id: number;
    geometry: { coordinates: [number, number] };
    properties: {
      nombre: string;
      altitud_m: number;
      ultima_prediccion: { riesgo_ajustado: number; probabilidad_modelo: number; nivel_riesgo: string; fecha_objetivo: string } | null;
    };
  }[];
}

const CENTRO_AYACUCHO: [number, number] = [-13.9, -74.1];

function porcentaje(v: number): string {
  return `${Math.round(v * 100)} %`;
}

export function PaginaMapa() {
  const { tiene } = useSesion();
  const [modo, setModo] = useState<Modo>('calor');
  const [capa, setCapa] = useState<CapaGeoJSON | null>(null);
  const [estaciones, setEstaciones] = useState<Estaciones | null>(null);
  const [error, setError] = useState<string | null>(null);
  const detalleDistrital = tiene('zonas:propias') || tiene('zonas:todas');

  useEffect(() => {
    const ruta = modo === 'calor' ? '/mapa/grilla' : detalleDistrital ? '/mapa/distritos' : '/mapa/provincias';
    setError(null);
    api<CapaGeoJSON>(ruta)
      .then(setCapa)
      .catch((e: Error) => setError(e.message));
  }, [modo, detalleDistrital]);

  useEffect(() => {
    api<Estaciones>('/estaciones').then(setEstaciones).catch(() => setEstaciones(null));
  }, []);

  const estilo = useMemo(
    () =>
      (feature?: GeoJSON.Feature): PathOptions => {
        const p = feature?.properties as CapaGeoJSON['features'][number]['properties'];
        return {
          fillColor: colorRiesgo(p.riesgo_ajustado),
          fillOpacity: OPACIDAD_CONFIANZA[p.confianza],
          color: modo === 'calor' ? 'transparent' : '#555',
          weight: modo === 'calor' ? 0 : 1,
        };
      },
    [modo],
  );

  return (
    <section className="pagina-mapa">
      <div className="controles" role="group" aria-label="Tipo de mapa">
        <button aria-pressed={modo === 'calor'} onClick={() => setModo('calor')}>
          Mapa de calor
        </button>
        <button aria-pressed={modo === 'coropletico'} onClick={() => setModo('coropletico')}>
          {detalleDistrital ? 'Coroplético por distrito' : 'Coroplético por provincia'}
        </button>
      </div>
      {error && <p className="error">No se pudo cargar el mapa: {error}</p>}
      <div className="contenedor-mapa" data-testid="mapa" data-modo={modo}>
        <MapContainer center={CENTRO_AYACUCHO} zoom={7} scrollWheelZoom className="mapa">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {capa && capa.features.length > 0 && (
            <GeoJSON
              key={`${modo}-${capa.metadatos.fecha_objetivo}-${capa.features.length}`}
              data={capa as unknown as GeoJSON.FeatureCollection}
              style={estilo}
              onEachFeature={(feature, capaLeaflet) => {
                const p = feature.properties as CapaGeoJSON['features'][number]['properties'];
                capaLeaflet.bindTooltip(
                  `${p.nombre ?? 'Celda'}: riesgo ${porcentaje(p.riesgo_ajustado)} (${p.nivel_riesgo})` +
                    `${p.ajuste_enso_aplicado ? ' · ajuste El Niño' : ''} · confianza ${p.confianza}` +
                    (p.estacion_cercana ? ` · ${p.estacion_cercana} a ${p.distancia_km} km` : ''),
                );
              }}
            />
          )}
          {estaciones?.features.map((e) => (
            <CircleMarker
              key={e.id}
              center={[e.geometry.coordinates[1], e.geometry.coordinates[0]]}
              radius={6}
              pathOptions={{ color: '#222', weight: 2, fillColor: colorRiesgo(e.properties.ultima_prediccion?.riesgo_ajustado ?? 0), fillOpacity: 1 }}
            >
              <Popup>
                <strong>{e.properties.nombre}</strong> ({e.properties.altitud_m} m)
                <br />
                {e.properties.ultima_prediccion
                  ? `${e.properties.ultima_prediccion.fecha_objetivo}: riesgo ${porcentaje(e.properties.ultima_prediccion.riesgo_ajustado)} (modelo ${porcentaje(e.properties.ultima_prediccion.probabilidad_modelo)})`
                  : 'Sin predicción'}
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
        <Leyenda metadatos={capa?.metadatos ?? null} />
      </div>
      {!detalleDistrital && (
        <p className="nota">
          El mapa público muestra provincias y una grilla interpolada (IDW) con el modelo estándar. Para ver el detalle de tu
          distrito, el historial y el mejor modelo, revisa los <a href="/suscribirse">planes</a>.
        </p>
      )}
    </section>
  );
}
