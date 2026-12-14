# Frontend de Qhawai

**Qhawai** (quechua: «observar, vigilar») — Monitoreo de sequía · Ayacucho. UNSCH · IS-484 · 2026-II.
React 19 + Vite 8 + TypeScript + Tailwind CSS 4. Tipografías: **Outfit** (títulos, `font-heading font-extrabold`) e **Inter** (texto).

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 (modo API: necesita el backend en el puerto 8000)
npm run build    # tsc + build de producción
npm run e2e      # Playwright en modo demo (build en http://localhost:4173; bloquea las teselas del mapa)
```

## Modos (`VITE_MODO`)

| Modo | Login | Datos |
|---|---|---|
| `api` (por defecto) | Backend: JWT en memoria + cookie de refresh | Estaciones, predicciones, escenarios y desempeño de la API; métricas del notebook de `resultados.json` |
| `demo` | Simulado en el navegador (usuarios de abajo) | Solo `resultados.json` |

Backend local sin Docker: `scripts/servidor_local.py` (ver README raíz). Solo en modo API: páginas
**Desempeño real** (todos) y **Carga de datos** (admin). Solo en modo demo: Gestión de usuarios y cambio
de contraseña (el backend aún no tiene esos endpoints).

## Usuarios de prueba (modo demo)

| Rol | Plan | Correo | Contraseña | Ve |
|---|---|---|---|---|
| Administrador | Empresa | `admin@qhawai.pe` | `Admin2026` | Todo, incluida Gestión de usuarios y edición de estaciones |
| Usuario | Gratis | `usuario@qhawai.pe` | `Usuario2026` | Inicio, Predicción, Estaciones, Datos históricos y Mi perfil; mapa solo con OpenStreetMap |
| Usuario | Agricultor Básico | `agricultor@qhawai.pe` | `Agricultor2026` | Lo mismo que Usuario, con el mapa satelital |

Las cuentas nuevas (registro) son de rol Usuario y plan Gratis; el administrador cambia el plan en Gestión de usuarios. Usuarios, sesiones y cambios de estaciones se
guardan en el `localStorage` del navegador; las contraseñas, como SHA-256 con sal (nunca en texto).
Para empezar de cero: borra los datos del sitio en el navegador.

## Estructura

| Ruta | Rol |
|---|---|
| `src/data/resultados.json` | **Resultados del modelo** (generado; no se edita a mano) |
| `src/data/tipos.ts` | Forma de los datos (estaciones, modelos, predicciones) |
| `src/data/fuente.ts` | Único punto de lectura de datos para las páginas |
| `src/data/ayacucho-limites.json` | Límites del INEI (departamento + 11 provincias, GeoJSON simplificado) |
| `src/auth/servicioAuth.ts` | Autenticación simulada detrás de la interfaz `ServicioAuth` |
| `src/auth/planes.ts`, `src/auth/usuariosPrueba.ts` | Planes (espejo de `db/seed/planes.json`) y cuentas de prueba |
| `src/auth/SesionContext.tsx`, `src/rutas.ts`, `src/App.tsx` | Sesión, permisos por rol y rutas protegidas (`#hash`) |
| `src/componentes/MapaEstaciones.tsx` | Mapa Leaflet: satélite Esri (planes de pago) / OpenStreetMap, límites y estaciones |
| `src/componentes/` | Layout (barra lateral, encabezado, menú de usuario), piezas comunes y gráfico de series |
| `src/paginas/` | Acceso (login/registro), Consulta (Inicio, Predicción, Estaciones, Históricos), Proyecto (Modelos, Acerca), Cuenta (Perfil, Usuarios) |
| `src/backend/` | Cliente de la API real del backend (aún no se usa) |
| `recursos/QhawAILogo.png` | Logo original; `public/qhawai-logo.png` y `public/favicon.png` son versiones optimizadas |

## Actualizar los resultados del modelo

1. Exporta el JSON desde el notebook y guárdalo como `ml-service/models/resultados_modelo.json`
   (misma forma que el actual: `modelo_final`, `umbral`, `metricas`, `matriz_confusion_prueba`,
   `predicciones`, `pronostico_ene2026`…).
2. Desde la raíz del repo: `.venv/Scripts/python scripts/convertir_resultados.py`.
   El script verifica que las estaciones coincidan con `db/seed/estaciones.csv`, que `clase_real`
   sea la sequía de t+1 (supuesto S-13) y que el ROC-AUC recalculado coincida con el del notebook;
   luego escribe `src/data/resultados.json` con su SHA-256 de origen.
3. `npm run build` y `npm run e2e`.

La app muestra solo lo que trae el JSON: los modelos de `metricas` (hoy logística, árbol y Random
Forest + persistencia y clase mayoritaria) y las predicciones del modelo final. Si un modelo no
supera a la persistencia en F1, la página Modelos lo dice.

## Mapa

- Capa base **Satélite** (Esri World Imagery) por defecto en los planes de pago; **Mapa**
  (OpenStreetMap) para todos. En Gratis el botón «Satélite» aparece bloqueado.
- Encima: límites del INEI (borde blanco, relleno casi transparente) y las estaciones coloreadas
  por probabilidad (bajo < 25 %, medio hasta el umbral del modelo, alto ≥ umbral, gris = sin pronóstico).
- Las teselas se piden a servidores externos (Esri y OpenStreetMap): el navegador del usuario les
  envía su IP. Para producción con cobro, Esri exige una cuenta ArcGIS: pon la URL con tu API key en
  `VITE_TESELAS_SATELITE` (archivo `frontend/.env.local`, fuera de git).
- Para regenerar los límites: `.venv/Scripts/python scripts/generar_mapa_ayacucho.py` (ver `db/geo/README.md`).
