import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// En desarrollo, las rutas de la API se sirven por proxy desde el mismo origen: así la
// cookie de refresh (HttpOnly, SameSite=Strict, Path=/auth) funciona sin CORS (ADR-28).
const API = process.env.VITE_PROXY_API ?? 'http://localhost:8000';
const RUTAS_API = [
  '/auth', '/cuenta', '/mapa', '/estaciones', '/planes', '/suscripciones', '/admin', '/dev',
  '/zonas', '/predicciones', '/desempeno', '/enso', '/health',
];

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(RUTAS_API.map((r) => [r, { target: API, changeOrigin: false }])),
  },
});
