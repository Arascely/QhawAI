# Frontend de Qhawai

**Qhawai** (quechua: «observar, vigilar») — Monitoreo de sequía · Ayacucho. UNSCH · IS-484 · 2026-II.
React 19 + Vite 8 + TypeScript + Tailwind CSS 4. Tipografías: **Outfit** (títulos, `font-heading font-extrabold`) e **Inter** (texto).

> Estado: **datos de demostración** y **autenticación simulada** en el navegador (sin servidor).

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # tsc + build de producción
npm run e2e      # Playwright (usa el build en http://localhost:4173)
```

## Usuarios de prueba

| Rol | Correo | Contraseña | Ve |
|---|---|---|---|
| Administrador | `admin@qhawai.pe` | `Admin2026` | Todo, incluida Gestión de usuarios y edición de estaciones |
| Usuario | `usuario@qhawai.pe` | `Usuario2026` | Inicio, Predicción, Estaciones, Datos históricos y Mi perfil |

Las cuentas nuevas (registro) son de rol Usuario. Usuarios, sesiones y cambios de estaciones se
guardan en el `localStorage` del navegador; las contraseñas, como SHA-256 con sal (nunca en texto).
Para empezar de cero: borra los datos del sitio en el navegador.

## Estructura

| Ruta | Rol |
|---|---|
| `src/data/tipos.ts` | **Forma de los datos** (estaciones, series, modelos, predicciones) |
| `src/data/mock.ts` | **Único archivo de datos** (demostración) + usuarios de prueba |
| `src/data/fuente.ts` | Único punto de lectura de datos para las páginas |
| `src/auth/servicioAuth.ts` | Autenticación simulada detrás de la interfaz `ServicioAuth` |
| `src/auth/SesionContext.tsx`, `src/rutas.ts`, `src/App.tsx` | Sesión, permisos por rol y rutas protegidas (`#hash`) |
| `src/componentes/` | Layout (barra lateral, encabezado, menú de usuario), piezas comunes y gráfico de series |
| `src/paginas/` | Acceso (login/registro), Consulta (Inicio, Predicción, Estaciones, Históricos), Proyecto (Modelos, Acerca), Cuenta (Perfil, Usuarios) |
| `src/backend/` | Cliente de la API real del backend (aún no se usa) |
| `recursos/QhawAILogo.png` | Logo original; `public/qhawai-logo.png` y `public/favicon.png` son versiones optimizadas |

## Cómo poner los resultados reales del modelo

El modelo se sigue mejorando; las páginas no dependen de cómo se calcule, solo de esta forma de datos
(ver `src/data/tipos.ts`):

```jsonc
{
  "esDemo": false,
  "generadoEl": "2026-12-20",
  "periodo": { "desde": "1993-01", "hasta": "2025-12" },
  "umbralMedio": 0.25,                       // inicio del nivel "medio" del semáforo
  "estaciones": [{ "codigo": "000736", "nombre": "Puquio", "provincia": "Lucanas", "distrito": "Puquio",
                   "lat": -14.70, "lon": -74.13, "altitud": 3213, "activa": true }],
  "modelos": [{ "id": "logistica", "nombre": "Regresión logística", "tipo": "principal", "descripcion": "…",
                "umbral": 0.38, "metricas": { "rocAuc": 0.91, "exactitudBalanceada": 0.82, "f1": 0.63 },
                "metricasReales": ["rocAuc", "exactitudBalanceada", "f1"],
                "matriz": [440, 43, 28, 63], "roc": [[0, 0], [0.1, 0.72], [1, 1]] }],
  "series": [{ "codigo": "000736", "mes": "2020-01", "lluvia": 152.3, "spi3": -0.42 }],
  "predicciones": [{ "codigo": "000736", "modelo": "logistica", "mesObjetivo": "2020-02",
                     "probabilidad": 0.31, "observado": false }]
}
```

1. Exporta ese JSON desde el notebook (por ejemplo `json.dump(resultados, f, ensure_ascii=False)`).
2. Guárdalo como `src/data/resultados.json`.
3. En `src/data/fuente.ts` cambia la primera importación por `import resultados from './resultados.json'`.

Con `esDemo: false` desaparece la etiqueta «Datos de demostración». Cada `modelo.tipo` es
`linea_base`, `principal` o `extension`; las métricas que no estén en `metricasReales` se marcan con *.
