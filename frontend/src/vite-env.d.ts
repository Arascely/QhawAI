/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL de teselas satelitales (por defecto Esri World Imagery público). Ver .env.example. */
  readonly VITE_TESELAS_SATELITE?: string
  /** `api` (por defecto) o `demo` (sin backend: auth simulada y resultados del notebook). */
  readonly VITE_MODO?: 'api' | 'demo'
  /** Origen de la API si no se usa el proxy de Vite (vacío = mismo origen). */
  readonly VITE_API_URL?: string
  /** Site key pública de Cloudflare Turnstile (vacío = sin verificación anti-bots). */
  readonly VITE_TURNSTILE_SITE_KEY?: string
}
