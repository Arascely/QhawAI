# E2E contra el sistema real

Playwright contra el backend de `docker compose` (`localhost:8000`). **No modifica datos**:
la carga de CSV llega solo a la vista previa y el archivo repetido es uno ya cargado.

| Prueba | Qué comprueba |
|---|---|
| API pública | `/predicciones` es pública y cacheable; `?ranura=mejor` da 403 sin plan |
| Owner: login | Inicio de sesión con Turnstile y resumen de Inicio |
| Owner: carga de CSV | Vista previa de un CSV del SENAMHI; el archivo ya cargado se rechaza por SHA-256 |
| Owner: predicción | Probabilidad de sequía de una estación con el árbol de decisión |
| Agricultor Pro | Cambia al Random Forest (umbral 70 %) |

## Cómo correrla (PowerShell, carpeta `Qhawai`)

1. Stack levantado: `docker compose --profile prod up -d`.
2. **Turnstile en modo prueba** (un navegador automático no resuelve el desafío real). En `.env`,
   guarda tu secret real aparte y pon:
   `TURNSTILE_SECRETO=1x0000000000000000000000000000000AA`
   Luego: `docker compose --profile prod up -d backend`
3. Credenciales (no se guardan en el repo). El admin se toma de `ADMIN_EMAIL` / `ADMIN_PASSWORD`
   del `.env`; si su contraseña es otra, defínela. La cuenta Pro es opcional:
   ```powershell
   $env:E2E_ADMIN_CLAVE = "..."      # solo si difiere de ADMIN_PASSWORD
   $env:E2E_PRO_EMAIL = "pro@qhawai.pe"
   $env:E2E_PRO_CLAVE = "..."
   ```
4. Correr:
   ```powershell
   cd frontend
   npx playwright test -c playwright.real.config.ts
   npx playwright show-report playwright-report-real   # reporte HTML para la evidencia
   ```
5. **Volver a la secret real** en `TURNSTILE_SECRETO` y `docker compose --profile prod up -d backend`.

La prueba levanta su propio Vite en el puerto 4174 (no toca el 5173) con la site key de prueba de
Cloudflare. Si el login falla con «no se pudo comprobar que eres una persona», falta el paso 2.
