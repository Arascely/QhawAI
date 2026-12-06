# M1 — Usuarios, roles y permisos (RBAC con scopes en el JWT)

**Requisitos:** RF-30…RF-39 · **Casos de uso:** CU-10…CU-14 · **Seguridad:** SEG-05…SEG-08, SEG-15…SEG-18

## 1. Roles y capacidades

| Rol | Cómo se obtiene | Qué puede hacer |
|---|---|---|
| **visitante** | Sin token | Mapa público: estaciones, provincias, grilla con el modelo estándar, SPI de los últimos 12 meses, planes. |
| **agricultor** | Registro público | Según su plan (M2): detalle de su(s) distrito(s), historial, alertas, mejor modelo (Pro). |
| **empresa** | Registro público | Según su plan: todas las zonas, mejor modelo, API key, reportes PDF. |
| **owner** | **Solo por CLI** (`qhawai crear-owner`), nunca por la API | Carga de datos, gestión de modelos y ENSO, métricas de modelos, ingresos y suscriptores. Ve todo. |

> En las specs anteriores se llamaba `admin`; ahora es `owner`. Las rutas `/admin/*` se mantienen
> y exigen scopes de owner.

### Catálogo de scopes

| Scope | Concede | Origen |
|---|---|---|
| `cuenta` | Ver y editar su perfil, su suscripción, sus notificaciones | Todo usuario autenticado |
| `zonas:propias` | Detalle distrital **solo** de sus zonas suscritas | Plan (Básico, Pro) |
| `zonas:todas` | Detalle de todos los distritos | Plan Empresa; owner |
| `historico:completo` | Historial completo de SPI, predicciones y riesgo por zona | Plan (Básico/Pro: solo sus zonas; Empresa: todas); owner |
| `modelo:mejor` | Predicciones del modelo asignado a la ranura `mejor` | Plan Pro, Empresa; owner |
| `alertas` | Recibir alertas SMS/WhatsApp de sus zonas | Plan Básico, Pro |
| `api` | Crear y usar API keys | Plan Empresa |
| `reportes:pdf` | Generar reportes PDF | Plan Empresa; owner |
| `datos:cargar` | `POST /admin/datos`, regenerar predicciones | owner |
| `modelos:gestionar` | Registrar y activar modelos | owner |
| `modelos:metricas` | Métricas de los modelos | owner |
| `negocio:ver` | Ingresos, suscriptores, pagos | owner |
| `enso:gestionar` | Registrar el estado ENSO | owner |

**Regla de derivación** (servicio de dominio `ResolutorPermisos`, función pura):

```
scopes = {cuenta}
       ∪ scopes_del_rol(rol)                          # owner: todos los de la tabla
       ∪ (capacidades(plan_activo) ∩ permitidas(rol))  # M2 §2
zonas  = ["*"]                       si zonas:todas
       = ubigeos de zona_suscrita    si zonas:propias
       = []                          en otro caso
si email no verificado → scopes = {cuenta}, zonas = []
```

Las capacidades se calculan **al emitir** el token (login y refresh). Si el plan cambia, se
reflejan en el siguiente refresh (≤ 15 min). Al activarse o vencer una suscripción, el backend
responde al cliente con `X-Permisos-Cambiaron: 1` para que fuerce un refresh.

## 2. Tokens y credenciales

| Credencial | Formato | Almacenamiento | Vida |
|---|---|---|---|
| **Access token** | JWT HS256: `iss`, `aud=qhawai-api`, `sub` (UUID usuario), `rol`, `scope` (separados por espacio, RFC 9068), `plan`, `zonas`, `iat`, `exp`, `jti` | No se guarda | 15 min (`JWT_EXPIRA_MIN`) |
| **Refresh token** | 32 bytes aleatorios, base64url (opaco) | Solo `sha256(token)` en `refresh_token`; al cliente va en una cookie `qhawai_refresh` con `HttpOnly; Secure; SameSite=Strict; Path=/auth` | 30 días, **rotación en cada uso** |
| **API key** (empresa) | `qk_` + 32 bytes base64url | Solo `sha256(clave)` + prefijo visible de 8 caracteres en `api_key` | Hasta que se revoque (opcional `expira_en`) |
| **Token de verificación de email** | 32 bytes base64url | `sha256(token)` en `verificacion_email` | 24 h, un solo uso |

> SHA-256 es adecuado para refresh tokens, API keys y tokens de verificación porque son
> **aleatorios de 256 bits** (no se pueden adivinar por diccionario). Las contraseñas, que tienen
> poca entropía, usan **Argon2id**.

**Detección de robo de refresh token:** cada refresh pertenece a una `familia_id`. Si llega un
token ya usado, se **revoca toda la familia** (todas las sesiones de ese login) y se responde 401.

## 3. Flujos

### 3.1 Registro y verificación de email (simulada)

```mermaid
sequenceDiagram
    actor U as Usuario
    participant API as FastAPI /auth
    participant CU as RegistrarUsuario
    participant R as UsuarioRepository
    participant H as HasherPort (Argon2id)
    participant N as NotificacionPort (consola)

    U->>API: POST /auth/registro {email, password, rol, nombre}
    API->>CU: ejecutar(datos)
    CU->>R: existe(email)?
    alt email nuevo
        CU->>H: hash(password)
        CU->>R: guardar(usuario no verificado)
        CU->>R: guardar verificación (sha256(token), expira 24 h)
        CU->>N: enviar(email, "verificar", enlace con token)
        Note over N: Se escribe en el log, enmascarado
    else email ya registrado
        CU->>N: enviar(email, "ya_tienes_cuenta")
    end
    API-->>U: 202 (misma respuesta en ambos casos)
    U->>API: POST /auth/verificar-email {token}
    API->>CU: VerificarEmail: busca sha256(token), sin usar y vigente
    API-->>U: 204
```

### 3.2 Login, refresh con rotación y logout

```mermaid
sequenceDiagram
    actor U as Cliente
    participant A as /auth
    participant P as ResolutorPermisos
    participant RT as RefreshTokenRepository

    U->>A: POST /auth/token (email, password)
    A->>A: límite de intentos + Argon2id verify
    A->>P: scopes(rol, plan activo, zonas, verificado)
    A->>RT: guardar sha256(refresh), familia nueva
    A-->>U: 200 {access_token} + Set-Cookie qhawai_refresh
    U->>A: POST /auth/refresh (cookie)
    A->>RT: buscar sha256(cookie)
    alt vigente y sin usar
        A->>RT: marcar usado, emitir nuevo en la misma familia
        A-->>U: 200 {access_token} + nueva cookie
    else ya usado (reuso)
        A->>RT: revocar familia
        A-->>U: 401
    end
    U->>A: POST /auth/logout
    A->>RT: revocar familia
    A-->>U: 204 + borra cookie
```

### 3.3 Autorización de cada solicitud

```mermaid
flowchart LR
    R[Solicitud] --> B{¿Authorization: Bearer?}
    B -- sí --> J[Validar JWT: firma HS256, iss, aud, exp] --> P[Principal: usuario, rol, scopes, zonas, plan]
    B -- no --> K{¿X-API-Key?}
    K -- sí --> AK[sha256 → api_key activa → plan Empresa vigente] --> P
    K -- no --> V[Principal visitante: sin scopes]
    P --> D[Dependencia requiere_scopes de la ruta]
    V --> D
    D -- falta scope --> E403[401 si es visitante, 403 si está autenticado]
    D -- ok --> Z{¿La ruta recibe un ubigeo?}
    Z -- sí --> ZC[Comprobar ubigeo ∈ zonas o zonas = *] --> H[Handler]
    Z -- no --> H
```

Implementación en FastAPI: `Security(principal_actual, scopes=[...])` con `SecurityScopes`.
Toda ruta debe declarar sus scopes (o `publica=True`); una prueba de arquitectura lo verifica.

## 4. Comportamiento interno (hexagonal)

| Capa | Elementos |
|---|---|
| **Dominio** | `Usuario`, `Rol`, `Scope`, `Principal`, `ResolutorPermisos`, `PoliticaContrasena` (≥ 12 caracteres, no está en la lista de 10 000 más comunes, distinta del email) |
| **Casos de uso** | `RegistrarUsuario`, `VerificarEmail`, `ReenviarVerificacion`, `IniciarSesion`, `RenovarSesion`, `CerrarSesion`, `ActualizarPerfil`, `CrearApiKey`, `RevocarApiKey`, `AutenticarApiKey` |
| **Puertos** | `UsuarioRepository`, `RefreshTokenRepository`, `VerificacionRepository`, `ApiKeyRepository`, `SuscripcionRepository` (M2), `HasherPort`, `ServicioTokens`, `GeneradorSecretos`, `NotificacionPort`, `RelojPort`, `LimitadorPort` |
| **Adaptadores** | `Argon2Hasher` (argon2-cffi), `JwtHs256` (PyJWT), `SecretosOS` (`secrets.token_urlsafe`), `RelojSistema`/`RelojFijo` (tests), repositorios SQLAlchemy, `LimitadorRedis`, routers FastAPI `/auth`, `/cuenta` |

## 5. Endpoints

| Método y ruta | Scope | Descripción |
|---|---|---|
| `POST /auth/registro` | público | Crea un usuario `agricultor` o `empresa` (nunca owner). Siempre responde 202. |
| `POST /auth/verificar-email` | público | Consume el token de verificación. |
| `POST /auth/reenviar-verificacion` | público | Siempre 202; máximo 3 por hora por email. |
| `POST /auth/token` | público | Login → access token + cookie de refresh. |
| `POST /auth/refresh` | cookie | Rotación del refresh token. Exige la cabecera `X-Requested-With: qhawai` (CSRF). |
| `POST /auth/logout` | cookie | Revoca la familia del refresh token. |
| `GET /cuenta` | `cuenta` | Perfil, rol, plan, scopes y zonas efectivas. |
| `PATCH /cuenta` | `cuenta` | `nombre`, `telefono` (E.164), `canal_alertas` (`sms`, `whatsapp`). |
| `GET /cuenta/api-keys` | `api` | Lista las API keys (solo prefijo, sin el secreto). |
| `POST /cuenta/api-keys` | `api` | Crea una key; **el secreto se muestra una sola vez**. Máximo 5 activas. |
| `DELETE /cuenta/api-keys/{id}` | `api` | Revoca una key. |

## 6. Tablas

### `usuario` (reemplaza la versión anterior)
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `UUID` | PK, `gen_random_uuid()` (no enumerable) |
| email | `CITEXT` | UNIQUE, NOT NULL |
| hash_password | `VARCHAR(255)` | NOT NULL (`$argon2id$…`) |
| rol | `VARCHAR(12)` | `CHECK IN ('owner','agricultor','empresa')` |
| nombre | `VARCHAR(120)` | NOT NULL |
| telefono_e164 | `VARCHAR(16)` | NULL, `CHECK (~ '^\+[1-9][0-9]{7,14}$')` |
| canal_alertas | `VARCHAR(10)` | `CHECK IN ('sms','whatsapp')` DEFAULT 'whatsapp' |
| email_verificado_en | `TIMESTAMPTZ` | NULL |
| activo | `BOOLEAN` | DEFAULT true |
| creado_en, ultimo_login_en | `TIMESTAMPTZ` | |

Índice: `(rol) WHERE activo`.

### `verificacion_email`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| usuario_id | `UUID` | FK → usuario ON DELETE CASCADE |
| sha256_token | `CHAR(64)` | UNIQUE |
| expira_en | `TIMESTAMPTZ` | NOT NULL |
| usado_en | `TIMESTAMPTZ` | NULL |

### `refresh_token`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| usuario_id | `UUID` | FK → usuario ON DELETE CASCADE |
| familia_id | `UUID` | NOT NULL |
| sha256_token | `CHAR(64)` | UNIQUE |
| emitido_en, expira_en | `TIMESTAMPTZ` | NOT NULL |
| usado_en, revocado_en | `TIMESTAMPTZ` | NULL |

Índices: `(familia_id)`, `(usuario_id) WHERE revocado_en IS NULL`. Un job borra los vencidos hace más de 7 días.

### `api_key`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `UUID` | PK |
| usuario_id | `UUID` | FK → usuario ON DELETE CASCADE |
| nombre | `VARCHAR(60)` | NOT NULL |
| prefijo | `CHAR(8)` | NOT NULL (se muestra como `qk_ab12cd34…`) |
| sha256_clave | `CHAR(64)` | UNIQUE |
| creada_en | `TIMESTAMPTZ` | NOT NULL |
| ultimo_uso_en, expira_en, revocada_en | `TIMESTAMPTZ` | NULL |

Índice: `(usuario_id) WHERE revocada_en IS NULL`.

## 7. Reglas de negocio

1. Registro: solo los roles `agricultor` y `empresa`. El owner se crea por CLI con `ADMIN_EMAIL` y `ADMIN_PASSWORD`.
2. Respuestas que no revelan si un email existe (registro, reenvío y login devuelven el mismo mensaje y tardan lo mismo).
3. Sin email verificado: se puede iniciar sesión, pero solo con el scope `cuenta`; no se puede suscribir ni pagar.
4. Una API key solo funciona mientras el usuario tenga el plan Empresa **activo**. Si vence, la key responde 403 `plan-inactivo`, pero no se borra.
5. El cambio de contraseña o la desactivación de la cuenta revocan todos los refresh tokens y las API keys.
6. Límites: login 5 fallos / 15 min por `sha256(ip+email)`; registro 5 por hora por IP; reenvío de verificación 3 por hora por email.

## 8. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | Matriz rol × plan × verificado → scopes/zonas (parametrizada, incluye todas las combinaciones) | `tests/unit/test_resolutor_permisos.py` |
| Unitario | Rotación de refresh token y revocación de la familia al reusar (repos en memoria, `RelojFijo`) | `tests/unit/test_renovar_sesion.py` |
| Unitario | Política de contraseñas; respuesta idéntica para un email existente | `tests/unit/test_registrar_usuario.py` |
| Integración | Repositorios contra PostgreSQL (unicidad de `CITEXT`, `sha256_token`) y `Argon2Hasher` (rehash si cambian los parámetros) | `tests/integracion/test_repos_usuarios.py` |
| API | Cada endpoint de `/auth` y `/cuenta`; JWT expirado, firma alterada, `alg: none`, `aud` incorrecta → 401 | `tests/api/test_auth.py` |
| API | **Todas las rutas** declaran scopes o `publica=True`; para cada ruta protegida, visitante → 401 y scope faltante → 403 | `tests/api/test_matriz_permisos.py` |
| API | API key: válida, revocada, de un plan vencido | `tests/api/test_api_keys.py` |
| E2E | Registro → leer el token del log de notificaciones falsas → verificar → login → refresh → logout → el refresh viejo falla | `tests-e2e/test_flujo_cuenta.py` |
