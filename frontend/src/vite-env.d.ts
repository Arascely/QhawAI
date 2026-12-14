/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL de teselas satelitales (por defecto Esri World Imagery público). Ver .env.example. */
  readonly VITE_TESELAS_SATELITE?: string
}
