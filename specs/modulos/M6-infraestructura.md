# M6 — Infraestructura, CDN, caché y rate limiting

**Requisitos:** RNF-20…RNF-29 · **Seguridad:** SEG-20…SEG-28, SEG-35…SEG-39

## 1. Topología

```mermaid
flowchart LR
    U[Navegador / cliente API] -->|HTTPS| CF[Cloudflare: DNS, CDN, SSL, WAF, regla de rate limit]
    CF -->|"Cloudflare Tunnel (propuesto) o Full strict + Origin CA"| VA
    subgraph Servidor de origen - docker compose
        VA[Varnish opcional, perfil varnish] --> BE[backend FastAPI]
        BE --> RD[(Redis)]
        BE --> PG[(PostgreSQL 16 + PostGIS)]
        BE -->|red interna| MLE[ml-estandar]
        BE -->|red interna| MLM[ml-mejor]
        WK[worker: jobs APScheduler] --> PG
        WK --> RD
        WK --> MLE
        WK --> MLM
        CFD[cloudflared, perfil prod] -.-> VA
    end
```

| Servicio compose | Imagen (fijada por digest) | Puertos publicados |
|---|---|---|
| `postgres` | `postgis/postgis:16-3.4@sha256:…` | ninguno (5432 solo en el perfil `dev`) |
| `redis` | `redis:7-alpine@sha256:…` (con `requirepass`) | ninguno |
| `backend` | build propio, `python:3.12-slim@sha256:…` | 8000 solo en el perfil `dev` |
| `worker` | la misma imagen que el backend, comando `qhawai worker` | ninguno |
| `ml-estandar`, `ml-mejor` | build propio de ml-service (misma imagen, distinto `MODELO_VERSION`) | ninguno |
| `varnish` (perfil `varnish`) | `varnish:7.5@sha256:…` | 8080 en el perfil `dev` |
| `cloudflared` (perfil `prod`) | `cloudflare/cloudflared@sha256:…` | ninguno (conexión saliente) |

## 2. Dominio, DNS, SSL y CDN (Cloudflare)

| Elemento | Configuración |
|---|---|
| Dominio | `<dominio>` (pendiente: el usuario lo confirma). |
| DNS | Dominio `qhawai.site`. Rutas públicas del túnel: `app.qhawai.site` → `http://frontend:8080` (nginx con el build de Vite) y `api.qhawai.site` → `http://backend:8000`. Ambos son el mismo sitio, así que la cookie `SameSite=Strict` de refresh funciona (ADR-28). |
| SSL/TLS | Modo **Full (strict)**, "Always Use HTTPS", TLS ≥ 1.2, HSTS (`max-age=31536000; includeSubDomains`) una vez estable. |
| Conexión al origen | **Propuesta: Cloudflare Tunnel** (`cloudflared`): no abre puertos en el servidor ni requiere IP pública, y funciona incluso en una PC del laboratorio. Alternativa: certificado Origin CA en un proxy (Caddy) con el firewall abierto solo a los rangos IP de Cloudflare. |
| Reglas de caché | **Elegible para caché:** `GET` a `/estaciones*`, `/predicciones` (sin id), `/mapa/provincias*`, `/mapa/grilla*`, `/planes`, `/zonas` (catálogo), `/enso`, respetando el `Cache-Control` del origen. **Bypass:** `/auth/*`, `/cuenta/*`, `/admin/*`, `/webhooks/*`, `/dev/*`, `/reportes/*`, y cualquier solicitud con cabecera `Authorization` o `X-API-Key`. |
| Clave de caché | Incluye la query string completa (ordenada). |
| Purga | `CdnCloudflare.purgar(urls)` tras cada precálculo y carga (token de API con permiso solo `Zone.Cache Purge`). |
| WAF | Reglas administradas gratuitas, y una regla de rate limiting en el edge para `/auth/*` (10 req / 10 s por IP). |

### Cabeceras del origen

| Tipo de respuesta | `Cache-Control` |
|---|---|
| Pública de datos (estaciones, predicciones, enso) | `public, max-age=60, s-maxage=300, stale-while-revalidate=600` |
| Pública de mapa | `public, max-age=300, s-maxage=3600, stale-while-revalidate=600` |
| Catálogos (planes, zonas) | `public, max-age=3600, s-maxage=86400` |
| Autenticada, admin, auth, webhooks, errores | `private, no-store` |

Todas las respuestas públicas llevan un `ETag` débil (sha256 del cuerpo) y soportan `If-None-Match` → 304.

## 3. Capas de caché

```mermaid
flowchart LR
    R[GET público] --> E{¿Hit en el edge de Cloudflare?}
    E -- sí --> OK1[Respuesta del edge]
    E -- no --> V{¿Hit en Varnish? opcional}
    V -- sí --> OK2[Respuesta de Varnish]
    V -- no --> A[FastAPI] --> RC{¿Hit en Redis?}
    RC -- sí --> OK3[JSON precomputado]
    RC -- no --> DB[PostgreSQL / capa_mapa] --> W[Escribe en Redis] --> OK3
```

- **Varnish (opcional):** VCL que hace `pass` si el método no es `GET`/`HEAD` o si hay
  `Authorization`, `X-API-Key` o `Cookie`. Respeta `s-maxage` y `stale-while-revalidate`
  (grace). Sirve para la demostración académica de caché HTTP local y para las pruebas k6 sin Cloudflare.
- **Redis:** *cache-aside* en los casos de uso. Si Redis cae, la API sigue funcionando (RNF-07).

## 4. Rate limiting

Algoritmo **GCRA** (equivalente a un token bucket) en Redis, con un script Lua atómico. Se
implementa como middleware detrás del puerto `LimitadorPort`.

| Identidad (en este orden) | Clave | Límite |
|---|---|---|
| API key | `rl:key:{api_key_id}` | `plan.limite_rpm` (600/min) + cuota diaria `plan.limite_diario_api` (50 000) |
| Usuario con JWT | `rl:usr:{sub}` | `plan.limite_rpm` según el claim `plan` (gratis 60, básico/pro 120, empresa 600; owner 1 200) |
| Visitante | `rl:ip:{ip}` | 60/min |
| Específicos | `rl:login:*`, `rl:registro:{ip}`, `rl:pdf:{sub}`, `rl:webhook:{ip}` | 5/15 min, 5/h, 10/h, 120/min |

- **IP real del cliente:** `CF-Connecting-IP` solo se toma en cuenta si la conexión viene de un
  proxy de confianza (`PROXIES_CONFIABLES`: el contenedor `cloudflared` o los rangos de Cloudflare).
  Si no, se usa la IP del socket.
- **Respuestas:** las cabeceras `RateLimit-Limit`, `RateLimit-Remaining` y `RateLimit-Reset` van
  siempre; al exceder → 429 con `Retry-After` y `application/problem+json`.
- **Si Redis no está disponible:** se deja pasar la solicitud (*fail-open*) y se registra una
  advertencia, porque priorizamos la disponibilidad; el límite del edge de Cloudflare sigue activo.
  La excepción es el login, que se bloquea (*fail-closed*) para no abrir una ventana a ataques de fuerza bruta.

## 5. Despliegue y secretos

- **Local:** `docker compose --profile dev up` (puertos publicados, `PAGO_PROVEEDOR=fake`,
  notificaciones por consola, `CdnNulo`).
- **Prototipo:** `docker compose --profile prod up -d` en el servidor de origen + `cloudflared`. Los secretos
  van en un `.env` del servidor (permisos 600), nunca en el repositorio; en CI se usan *GitHub Secrets*.
- **Lista de secretos** (en `.env.example` solo con marcadores): `JWT_SECRETO`, `POSTGRES_PASSWORD`,
  `REDIS_PASSWORD`, `ML_TOKEN_INTERNO`, `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRETO`,
  `FAKE_PAGO_SECRETO`, `CF_API_TOKEN`, `CF_TUNNEL_TOKEN`, `ADMIN_PASSWORD`.

## 6. Resumen de controles con SHA-256 y HMAC

| Dónde | Qué | Para qué |
|---|---|---|
| Modelos `.pkl` y `.json` | SHA-256 registrado en `modelo_version`, verificado antes de `joblib.load` | Impedir que se ejecute un modelo manipulado |
| CSV de datos | SHA-256, `UNIQUE` en `carga_datos` | Evitar cargas duplicadas y dejar auditoría |
| Shapefiles INEI | SHA-256 en `db/geo/fuentes.sha256` | Que todos carguen la misma fuente oficial |
| Refresh tokens, API keys, tokens de verificación | Solo se guarda el SHA-256 | Si se filtra la BD, no se pueden usar |
| Webhooks de pago | HMAC-SHA256 + ventana de tiempo | Autenticar al proveedor y evitar reenvíos |
| Snapshots y respuestas | ETag = SHA-256 del cuerpo | Revalidación 304 eficiente |
| GitHub Actions | `uses: …@<sha-40>` | Cadena de suministro |
| Imágenes Docker | `@sha256:<digest>` | Imágenes inmutables |
| Lockfiles | `--require-hashes` | Dependencias inmutables |
| Contraseñas | **Argon2id**, nunca SHA-256 | Resistencia a fuerza bruta |

## 7. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | GCRA con `RelojFijo` (ráfaga, recuperación, cuota diaria) contra un limitador en memoria | `tests/unit/test_limitador.py` |
| Integración | Script Lua en Redis real; concurrencia (200 solicitudes paralelas → exactamente N permitidas) | `tests/integracion/test_limitador_redis.py` |
| API | Cabeceras `RateLimit-*`, 429 con `Retry-After`, límite según plan; `CF-Connecting-IP` ignorada si el proxy no es de confianza | `tests/api/test_rate_limit.py` |
| API | Matriz de `Cache-Control`: toda ruta pública → `public`, toda autenticada → `private, no-store` | `tests/api/test_cabeceras_cache.py` |
| Integración (compose) | Varnish: hit en un GET público, pass con `Authorization` | `tests-e2e/test_varnish.py` (perfil `varnish`) |
| CI | `hadolint`, `trivy`, verificación de que todo `FROM` e `image:` usa `@sha256:` y toda `uses:` usa un SHA de 40 caracteres | `.github/workflows/ci.yml`, `scripts/verificar_fijado.py` |
| Carga (k6) | Rampa con API keys de distintos planes → aparecen 429 solo por encima del límite | `tests-load/rate_limit.js` |
| Manual | Checklist de Cloudflare: `cf-cache-status: HIT` en `/mapa/grilla` y `BYPASS` con `Authorization` | `docs/cloudflare.md` |
