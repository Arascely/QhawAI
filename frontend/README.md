# Frontend de QhawAI

React 19 + Vite 8 + TypeScript + Tailwind CSS 4. La base visual viene del diseño
"Predicción de Sequía en Ayacucho" (exportado de Figma Make) e integrado al monorepo.

**Estado:** las secciones usan **datos de demostración** (lo indica la etiqueta en pantalla).
El siguiente paso es conectarlas con la API del backend (ver `PROGRESO.md`).

| Sección (`#hash`) | Contenido |
|---|---|
| `#inicio` | Resumen regional, mapa esquemático de Ayacucho con las 12 estaciones (Sequía / Normal) y lista de estado |
| `#prediccion` | Estación + mes + modelo → probabilidad de sequía en t+1 con semáforo |
| `#estaciones` | Lluvia mensual y SPI-3 (12 meses) con la línea de −1 |
| `#modelos` | Tabla (accuracy, precision, recall, F1, AUC), curvas ROC y matriz de confusión |
| `#historicos` | Registros filtrables por estación y año, descarga en CSV |
| `#proyecto` | Objetivo, datos SENAMHI, metodología y autores |

Diseño: barra lateral colapsable (☰, quedan solo los íconos), encabezado UNSCH · IS-484,
paleta pergamino `#F4EBD9`, guindo `#7B1E2B`, verde `#3E6B48`, texto `#3B2F2F`, ámbar `#C8892B`,
tipografías Lora (títulos) e Inter (texto), tooltips del SPI-3 y diseño responsive.

| Archivo | Rol |
|---|---|
| `src/App.tsx` | Estructura, secciones y datos de demostración |
| `src/Visuals.tsx` | Íconos, ilustración andina y mapa esquemático |
| `src/index.css` | Tema Tailwind (paleta, tipografías) y estilos de componentes |
| `src/api.ts`, `src/sesion.tsx` | Cliente de la API y sesión (JWT + refresh por cookie), listos para conectar |
| `e2e/mapa.spec.ts` | Playwright: mapa coloreado, sidebar, semáforo, CSV y menú móvil |

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173 (proxy a la API en http://localhost:8000)
npm run build          # tsc + build de producción en dist/
npx playwright install chromium && npm run e2e
```
