// Datos de prueba mínimos con la misma forma que la API real (specs/openapi/backend.yaml).
const meta = {
  estado: 'ok',
  fecha_objetivo: '2026-04',
  ranura: 'estandar',
  modelo_version: 'ejemplo-arbol',
  metodo: 'IDW p=2',
  enso: { condicion: 'nino_moderado', mes: '2026-04', factor: 1.15 },
  generado_en: '2026-04-01T00:00:00Z',
};

function cuadrado(lon: number, lat: number, lado: number): number[][][] {
  return [[[lon, lat], [lon + lado, lat], [lon + lado, lat + lado], [lon, lat + lado], [lon, lat]]];
}

const RIESGOS: [number, 'bajo' | 'vigilancia' | 'alerta', 'alta' | 'media' | 'baja'][] = [
  [0.1, 'bajo', 'alta'],
  [0.5, 'vigilancia', 'media'],
  [0.7, 'alerta', 'alta'],
  [0.95, 'alerta', 'baja'],
];

export const grilla = {
  type: 'FeatureCollection',
  metadatos: meta,
  features: RIESGOS.map(([riesgo, nivel, confianza], i) => ({
    type: 'Feature',
    geometry: { type: 'Polygon', coordinates: cuadrado(-74.6 + i * 0.3, -13.6, 0.3) },
    properties: {
      riesgo_ajustado: riesgo, probabilidad_modelo: riesgo / 1.15, nivel_riesgo: nivel, confianza,
      distancia_km: 10 + i * 15, estacion_cercana: 'Huanta',
    },
  })),
};

export const provincias = {
  type: 'FeatureCollection',
  metadatos: meta,
  features: [
    { nombre: 'Huamanga', riesgo: 0.7, lon: -74.4 },
    { nombre: 'Lucanas', riesgo: 0.2, lon: -74.0 },
  ].map((p) => ({
    type: 'Feature',
    geometry: { type: 'MultiPolygon', coordinates: [cuadrado(p.lon, -14.0, 0.4)] },
    properties: {
      nombre: p.nombre, riesgo_ajustado: p.riesgo, probabilidad_modelo: p.riesgo, nivel_riesgo: 'alerta',
      confianza: 'media', distancia_km: 20, ajuste_enso_aplicado: true,
    },
  })),
};

export const estaciones = {
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature', id: 1, geometry: { type: 'Point', coordinates: [-74.25, -12.94] },
      properties: {
        nombre: 'Huanta', altitud_m: 2628,
        ultima_prediccion: { fecha_objetivo: '2026-04', riesgo_ajustado: 0.7, probabilidad_modelo: 0.61, nivel_riesgo: 'alerta' },
      },
    },
  ],
};
