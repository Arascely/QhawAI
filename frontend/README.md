# Frontend de QhawAI (esqueleto)

React 19 + Vite + TypeScript + Leaflet. Diseño simple, sin pulir; consume la API real.

| Ruta | Contenido |
|---|---|
| `/` | Mapa de Ayacucho: **mapa de calor** (grilla IDW) ↔ **coroplético** (provincias; distritos si tu plan lo permite), estaciones y leyendas de riesgo y de confianza |
| `/ingresar` | Login y registro (agricultor / empresa) |
| `/verificar?token=` | Verificación de email (el enlace aparece en el log del backend en desarrollo) |
| `/suscribirse` | Planes; suscripción con pago simulado (FakePago) |
| `/panel` | Panel del owner: ranuras de modelo, métricas de negocio, carga de CSV, estado ENSO |

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173 (proxy a la API en http://localhost:8000)
npm run build          # tsc + build de producción en dist/
npx playwright install chromium && npm run e2e   # prueba E2E (API simulada)
E2E_API_REAL=1 npm run e2e                        # contra la API real (docker compose + qhawai demo)
```

- En desarrollo, Vite sirve la API por **proxy en el mismo origen**, así la cookie de refresh
  (`HttpOnly; SameSite=Strict; Path=/auth`) funciona sin CORS. Por eso las páginas usan rutas que no
  chocan con la API (`/suscribirse`, `/panel`).
- En producción define `VITE_API_URL=https://api.<dominio>` y publica `dist/` (p. ej. Cloudflare Pages).
- Mosaicos de © OpenStreetMap.
