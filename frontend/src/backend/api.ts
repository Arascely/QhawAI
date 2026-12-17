// Cliente HTTP de la API de QhawAI. El access token vive solo en memoria; el refresh token va en
// una cookie HttpOnly que el navegador envía a /auth/refresh (M1).
const BASE = import.meta.env.VITE_API_URL ?? '';

let accessToken: string | null = null;

export function fijarToken(token: string | null): void {
  accessToken = token;
}

export function hayToken(): boolean {
  return accessToken !== null;
}

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    public cuerpo: { title?: string; detail?: string; errores?: { campo: string; mensaje: string }[] },
  ) {
    super(cuerpo.detail ?? cuerpo.title ?? `Error ${estado}`);
  }
}

export async function api<T>(ruta: string, opciones: RequestInit = {}): Promise<T> {
  const cabeceras = new Headers(opciones.headers);
  if (accessToken) cabeceras.set('Authorization', `Bearer ${accessToken}`);
  if (opciones.body && !(opciones.body instanceof FormData) && !(opciones.body instanceof URLSearchParams)) {
    cabeceras.set('Content-Type', 'application/json');
  }
  const respuesta = await fetch(`${BASE}${ruta}`, { ...opciones, headers: cabeceras, credentials: 'include' });
  if (respuesta.status === 204) return undefined as T;
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new ErrorApi(respuesta.status, cuerpo);
  return cuerpo as T;
}

export interface Token {
  access_token: string;
  expires_in: number;
  scope: string;
}

export function iniciarSesion(email: string, password: string, tokenHumano?: string): Promise<Token> {
  const cuerpo = new URLSearchParams({ username: email, password });
  if (tokenHumano) cuerpo.set('cf-turnstile-response', tokenHumano);
  return api<Token>('/auth/token', { method: 'POST', body: cuerpo });
}

// El refresh token rota en cada uso y reusarlo revoca toda la sesión (detección de robo, M1).
// Por eso nunca hay dos renovaciones a la vez: las llamadas simultáneas comparten la misma promesa
// (p. ej. el doble efecto de React en modo estricto, o dos pestañas del mismo componente).
let renovacionEnCurso: Promise<Token> | null = null;

export function renovarSesion(): Promise<Token> {
  renovacionEnCurso ??= api<Token>('/auth/refresh', { method: 'POST', headers: { 'X-Requested-With': 'qhawai' } })
    .finally(() => { renovacionEnCurso = null; });
  return renovacionEnCurso;
}

export function cerrarSesion(): Promise<void> {
  return api<void>('/auth/logout', { method: 'POST' });
}

// ── Tipos de la API (specs/openapi/backend.yaml) ──
export type NivelRiesgo = 'bajo' | 'vigilancia' | 'alerta';
export type Confianza = 'alta' | 'media' | 'baja';

export interface Perfil {
  email: string;
  nombre: string;
  rol: 'owner' | 'agricultor' | 'empresa';
  plan: string;
  scopes: string[];
  zonas: string[];
  email_verificado: boolean;
}

export interface Plan {
  codigo: string;
  nombre: string;
  precio_centimos: number;
  roles_permitidos: string[];
  max_zonas: number | null;
  capacidades: string[];
}

export interface Zona {
  ubigeo: string;
  nombre: string;
  provincia: string;
}

export interface MetadatosCapa {
  estado: 'ok' | 'insuficiente' | 'sin_datos';
  fecha_objetivo: string | null;
  modelo_version: string | null;
  metodo: string;
  enso?: { condicion: string; factor: number } | null;
}

export interface CapaGeoJSON {
  type: 'FeatureCollection';
  metadatos: MetadatosCapa;
  features: {
    type: 'Feature';
    geometry: { type: string; coordinates: unknown };
    properties: {
      nombre?: string;
      riesgo_ajustado: number;
      probabilidad_modelo: number;
      nivel_riesgo: NivelRiesgo;
      confianza: Confianza;
      ajuste_enso_aplicado?: boolean;
      estacion_cercana?: string;
      distancia_km: number;
    };
  }[];
}
