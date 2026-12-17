# 06 — Seguridad

Principio general: **SHA-256 sirve para verificar integridad e identidad de archivos, no para
guardar contraseñas.** Para contraseñas se usa una función de derivación lenta con sal (Argon2id).

## 1. Aplicación

| ID | Requisito | Implementación | Verificación |
|---|---|---|---|
| SEG-01 | **Integridad del modelo.** El ml-service nunca deserializa un `.pkl` sin verificar antes su SHA-256 contra el valor registrado. | Hash esperado guardado en `modelo_version.sha256_artefacto` (registrado por el admin) y enviado en `/model/reload`; al arrancar se toma de `MODELO_SHA256`. Lectura por bloques; comparación con `hmac.compare_digest`. Si no hay hash → no se carga. | `ml-service/tests/test_integridad.py`: un byte cambiado → 422 y el modelo anterior sigue activo. |
| SEG-02 | **Integridad de los metadatos** del modelo (umbral, orden de features). | Igual que SEG-01 con `sha256_metadatos`. | Ídem. |
| SEG-03 | **Sin path traversal** al cargar modelos. | `version` validada con `^[A-Za-z0-9._-]{1,40}$`; la ruta resuelta debe estar dentro de `MODELOS_DIR`; se rechazan enlaces simbólicos. Volumen en **solo lectura** en `ml-mejor`; en `ml-estandar` es de escritura solo para que `/model/train` cree versiones **nuevas** (nunca sobrescribe; la carga sigue exigiendo el SHA-256 registrado, SEG-01). | Prueba con `../x` y con un symlink · `test_contrato_ml.py` (no sobrescribe). |
| SEG-04 | **Cargas duplicadas.** | SHA-256 del CSV, `UNIQUE` en `carga_datos.sha256` → 409 (también el CSV mensual del SENAMHI; la vista previa avisa con `duplicado`). | `test_ciclo_mensual.py`, `test_pipeline_sql.py`. |
| SEG-05 | **Contraseñas con Argon2id** (`argon2-cffi`, parámetros por defecto OWASP: m=19 MiB, t=2, p=1). Nunca SHA-256 simple. | Rehash automático si cambian los parámetros. Contraseña mínima de 12 caracteres al crear el admin. | Prueba unitaria del adaptador de hash. |
| SEG-06 | **JWT HS256** con secreto `JWT_SECRETO` de ≥ 32 bytes aleatorios (la app no arranca si es más corto). | Claims `sub`, `rol`, `scope`, `plan`, `zonas`, `iss`, `aud`, `iat`, `exp` (15 min), `jti`. Al decodificar se fija `algorithms=["HS256"]` (rechaza `none` y cambio de algoritmo) y se validan `iss`, `aud` y `exp`. Migrar a RS256 solo requiere cambiar el adaptador `ServicioTokens`. | `test_auth.py`: token expirado, firma alterada, `alg: none`, `aud` incorrecta. |
| SEG-07 | **Fuerza bruta en login.** | 5 intentos fallidos / 15 min por `sha256(ip+email)` en Redis → 429. Verificación contra un hash ficticio si el usuario no existe (tiempo constante). | `test_auth.py`. |
| SEG-08 | **Autorización por scopes** (M1). | Toda ruta declara `Security(principal, scopes=[…])` o `publica=True`; las rutas con ubigeo comprueban además el claim `zonas`. | `test_matriz_permisos.py` recorre **todas** las rutas: sin token → 401, scope faltante → 403. |
| SEG-09 | **Validación de entradas.** | Pydantic en todos los cuerpos; CSV ≤ 10 MB leído en streaming; límites de rango; consultas SQL siempre parametrizadas (SQLAlchemy). | Pruebas de API. |
| SEG-10 | **ml-service aislado.** | Sin puertos publicados fuera del perfil `dev`; `/model/reload` exige `X-Token-Interno` (comparación en tiempo constante). | Revisión de `docker-compose.yml`. |
| SEG-11 | **Cabeceras HTTP.** | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Strict-Transport-Security` (detrás de TLS), CORS restringido a `CORS_ORIGENES`. | `test_cabeceras.py`. |
| SEG-12 | **Secretos fuera del repo.** | Solo `.env.example` con marcadores; `.env` en `.gitignore`; en CI se usan *GitHub Secrets*. | Secret scanning + `gitleaks` en CI. |
| SEG-13 | **Logs sin datos sensibles.** | No se registran `Authorization`, contraseñas ni tokens. | Prueba de logs. |
| SEG-14 | **Contenedores con privilegios mínimos.** | Usuario no root, sistema de archivos de solo lectura donde se pueda, sin herramientas de compilación en la imagen final (multi-stage). | Revisión del Dockerfile. |
| SEG-15 | **Secretos aleatorios guardados solo como SHA-256**: refresh tokens, API keys, tokens de verificación. | `secrets.token_urlsafe(32)`; en la BD solo `sha256`; búsqueda por hash. | `test_repos_usuarios.py` |
| SEG-16 | **Rotación de refresh token con detección de reuso.** | Familia de tokens; si se reusa uno ya usado → se revoca la familia. Cookie `HttpOnly; Secure; SameSite=Strict; Path=/auth`; `/auth/refresh` exige `X-Requested-With`. | `test_renovar_sesion.py` |
| SEG-17 | **Sin enumeración de usuarios.** | Registro, reenvío y login con la misma respuesta y un tiempo similar; IDs `UUID`. | `test_auth.py` |
| SEG-18 | **Escalada de privilegios.** | El rol `owner` no se puede pedir en el registro ni asignar por la API; la suscripción solo da los scopes permitidos para el rol. | `test_resolutor_permisos.py` |

## 1b. Pagos (M3)

| ID | Requisito | Implementación |
|---|---|---|
| SEG-30 | Webhooks autenticados con **HMAC-SHA256**. | Manifiesto `id;request-id;ts`, `hmac.compare_digest`, ventana de 300 s, secreto `MP_WEBHOOK_SECRETO`. |
| SEG-31 | No confiar en el cuerpo del webhook. | El estado, el monto y la referencia se confirman con la API del proveedor. |
| SEG-32 | Montos definidos en el servidor. | El precio sale de la tabla `plan`; un pago con otro monto → `rechazado: monto_no_coincide`. |
| SEG-33 | Sin datos de tarjeta ni del pagador. | Checkout alojado por el proveedor; la preferencia no lleva `payer`. |
| SEG-34 | Rutas de simulación inaccesibles en producción. | `/dev/*` solo se monta con `ENTORNO ∈ {dev, test}`; prueba de que en prod devuelve 404. |

## 1c. Infraestructura (M6)

| ID | Requisito | Implementación |
|---|---|---|
| SEG-35 | Rate limiting por plan, API key e IP. | GCRA en Redis; el login se bloquea si Redis falla (*fail-closed*); regla adicional en el edge de Cloudflare para `/auth/*`. |
| SEG-36 | IP real del cliente confiable. | `CF-Connecting-IP` solo desde proxies de confianza. |
| SEG-37 | Sin fugas por la caché. | Una URL = una variante; `private, no-store` en rutas autenticadas; bypass en Cloudflare y Varnish con `Authorization` o `X-API-Key`. |
| SEG-38 | TLS de extremo a extremo. | Cloudflare Full (strict) + Tunnel (u Origin CA); HSTS. |
| SEG-39 | Datos geográficos íntegros. | SHA-256 del shapefile verificado antes de cargarlo. |
| SEG-40 | Anti-bots en login y registro. | Cloudflare Turnstile (modo *Managed*): el frontend envía el token (`cf-turnstile-response` en el login, `turnstile_token` en el registro) y el backend lo valida en `siteverify` con la IP del cliente **antes** de Argon2 y después del rate limit. Falla cerrada (503) si Cloudflare no responde. Se activa con `TURNSTILE_SECRETO`; la secret key nunca llega al frontend. ADR-39. |

## 2. Repositorio y cadena de suministro

| ID | Requisito | Cómo |
|---|---|---|
| SEG-20 | **Commits firmados con SSH ed25519.** | `scripts/configurar_firma.sh`: crea la clave ed25519, configura el repo (`gpg.format ssh`, `user.signingkey`, `commit.gpgsign`, `tag.gpgsign`, `allowed_signers`) y, con `SUBIR_A_GITHUB=1`, la registra como *Signing key*. Instrucciones en `CONTRIBUTING.md`. ⏳ Historial actual sin firmar. |
| SEG-21 | **Rama `main` protegida.** | Ruleset: PR obligatorio (≥ 1 aprobación), checks obligatorios (`lint`, `test-backend`, `test-ml`, `build`, `codeql`), commits firmados, historial lineal, sin *force push*. Script `gh api` en `scripts/configurar_proteccion.sh` (también deja solo «Squash and merge», que GitHub firma). |
| SEG-22 | **Actions fijadas por SHA completo.** | `uses: actions/checkout@<sha-40> # v4.x.y`. Dependabot actualiza el SHA y el comentario. `permissions:` mínimos por job (`contents: read` por defecto). |
| SEG-23 | **Imágenes Docker por digest.** | `FROM python:3.12-slim@sha256:…`, `postgis/postgis:16-3.4@sha256:…`, `redis:7-alpine@sha256:…`, `varnish`, `cloudflared` en Dockerfiles y compose. Dependabot (`docker`) los actualiza; `scripts/verificar_fijado.py` falla en CI si falta algún digest o SHA. |
| SEG-24 | **Dependencias fijadas.** | Lockfile con hashes (`uv lock` / `pip-compile --generate-hashes`); `pip install --require-hashes` en las imágenes. `scikit-learn` fijado a la **misma versión del entrenamiento**. |
| SEG-25 | **Dependabot** para `pip` (backend, ml-service), `docker` y `github-actions`. | `.github/dependabot.yml`, semanal. |
| SEG-26 | **Secret scanning + push protection** y **CodeQL** (Python, `security-extended`). | Ajustes del repositorio + `.github/workflows/codeql.yml`. |
| SEG-27 | **SECURITY.md**. | Versiones soportadas, cómo reportar (GitHub *Private vulnerability reporting*), plazo de respuesta. |
| SEG-28 | **Análisis en CI.** | `pip-audit` sobre los lockfiles y `trivy` sobre las imágenes construidas (falla en CRITICAL). |

