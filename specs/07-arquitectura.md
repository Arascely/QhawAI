# 07 — Arquitectura de QhawAI

Cómo está construido el sistema: modelo C4 (contexto, contenedores, componentes), arquitectura
hexagonal del backend y modelo de dominio. Las decisiones que justifican cada pieza están en
[04-decisiones.md](04-decisiones.md); el esquema de tablas, en [03-modelo-de-datos.md](03-modelo-de-datos.md).

## 1. C4 — Nivel 1: contexto

```mermaid
flowchart LR
    visitante([Visitante<br/>sin cuenta])
    agricultor([Agricultor<br/>Gratis · Básico · Pro])
    empresa([Empresa<br/>API y reportes])
    owner([Owner<br/>administra datos y modelos])

    qhawai[[QhawAI<br/>predicción de sequía SPI-3<br/>12 estaciones de Ayacucho]]

    senamhi[(SENAMHI<br/>precipitación diaria/mensual)]
    enfen[(ENFEN<br/>estado El Niño)]
    mp[Mercado Pago<br/>sandbox / FakePago]
    cf[Cloudflare<br/>Tunnel + CDN + Turnstile]
    teselas[Esri / OpenStreetMap<br/>teselas del mapa]
    correo[Correo / WhatsApp<br/>notificaciones]

    visitante & agricultor & empresa & owner -->|HTTPS| cf --> qhawai
    owner -->|sube CSV| qhawai
    senamhi -.->|archivo CSV| owner
    enfen -.->|comunicado| owner
    qhawai -->|preferencia de pago / webhook| mp
    qhawai -->|purga de caché · siteverify Turnstile| cf
    qhawai -->|alertas| correo
    agricultor & empresa & visitante -->|teselas| teselas
```

- Los datos entran **a mano**: el owner sube el CSV del SENAMHI y registra el estado ENSO. No hay
  integración automática con SENAMHI ni con ENFEN.
- El navegador pide las teselas directamente a Esri u OSM (el backend no las sirve).

## 2. C4 — Nivel 2: contenedores

```mermaid
flowchart TB
    nav([Navegador])
    subgraph cloud[Cloudflare]
        tunel[Tunnel<br/>app.qhawai.site · api.qhawai.site]
    end
    subgraph docker[docker compose · red 172.30.0.0/24]
        cloudflared[cloudflared<br/>IP fija 172.30.0.250]
        front[frontend<br/>React 19 + Vite + Leaflet<br/>nginx-unprivileged :8080]
        api[backend<br/>FastAPI · hexagonal<br/>:8000]
        worker[worker<br/>APScheduler<br/>vencimientos · conciliación]
        mlE[ml-estandar<br/>FastAPI + scikit-learn 1.9.1<br/>infiere y entrena · volumen rw]
        mlM[ml-mejor<br/>FastAPI + scikit-learn 1.9.1<br/>solo infiere · volumen ro]
        pg[(PostgreSQL 16 + PostGIS)]
        redis[(Redis<br/>caché + rate limit GCRA)]
        migr[migrador<br/>Alembic, corre y termina]
        varnish[varnish<br/>opcional, perfil varnish]
    end
    modelos[(volumen models/<br/>vN.pkl + vN.json<br/>SHA-256 verificado)]

    nav -->|HTTPS| tunel --> cloudflared
    cloudflared -->|app| front
    cloudflared -->|api| api
    nav -.->|JS llama a api.qhawai.site| tunel
    api --> pg & redis
    api -->|HTTP JSON| mlE & mlM
    worker --> pg & redis
    mlE --- modelos
    mlM --- modelos
    migr --> pg
```

| Contenedor | Responsabilidad | Tecnología |
|---|---|---|
| `frontend` | SPA: Inicio, Predicción, Históricos, Estaciones, Modelos, Cuenta, Operación. Modo `api` o `demo` (ADR-35). | React 19, Vite, Leaflet, nginx |
| `backend` | API REST, autenticación, planes, pagos, ciclo mensual (carga → SPI → predicción → mapa). | FastAPI, SQLAlchemy 2.1, Argon2id, JWT |
| `worker` | Jobs: vencer suscripciones (cada hora) y conciliar pagos pendientes (cada 15 min). | APScheduler, mismo código que el backend |
| `ml-estandar` | Sirve el modelo de la ranura `estandar` y **entrena** versiones nuevas (ADR-33). | FastAPI, scikit-learn 1.9.1 |
| `ml-mejor` | Sirve el modelo de la ranura `mejor` (planes Pro y Empresa). Volumen de solo lectura. | Igual que el anterior |
| `postgres` | Usuarios, planes, pagos, mediciones, SPI, predicciones, versiones de modelo, geografía. | PostgreSQL 16 + PostGIS |
| `redis` | Caché *cache-aside* de consultas públicas y limitador GCRA por plan. | Redis 7 |
| `cloudflared` | Publica `app.` y `api.qhawai.site` sin abrir puertos. Es el único proxy confiable (`PROXIES_CONFIABLES`). | Cloudflare Tunnel |

`shared/qhawai_features` es una **biblioteca** (no un contenedor): cálculo de SPI y de las 17
variables del modelo. La usan el backend (al predecir) y el ml-service (al entrenar), así las
variables de entrenamiento e inferencia salen del mismo código.

## 3. C4 — Nivel 3: componentes del backend (hexagonal)

```mermaid
flowchart LR
    subgraph entrada[Adaptadores de entrada]
        rutas[API REST<br/>rutas/publicas · cuenta · negocio<br/>admin_datos · admin_modelos]
        cli[CLI<br/>cli · cli_operacion · seed]
        job[worker]
        lectores[lectores CSV<br/>senamhi · histórico · genérico]
    end
    subgraph app[Aplicación · casos de uso]
        auth[ServicioAuth]
        cons[ServicioConsultas]
        mods[ServicioModelos]
        pipe[CargarDatos · GenerarPredicciones<br/>PrecalcularMapa · RegistrarENSO]
        neg[ServicioSuscripciones · ServicioPagos]
        puertos{{Puertos<br/>Protocol}}
    end
    subgraph dom[Dominio]
        d1[permisos · suscripcion · riesgo<br/>mapa · politicas · errores]
    end
    subgraph salida[Adaptadores de salida]
        sql[repos SQL]
        mem[repos en memoria<br/>pruebas]
        ml[cliente_ml HTTP]
        red[Redis: caché y limitador]
        pag[Mercado Pago · FakePago]
        cdn[Cloudflare purga · Turnstile]
        seg[Argon2id · JWT]
    end

    rutas & cli & job & lectores --> auth & cons & mods & pipe & neg
    auth & cons & mods & pipe & neg --> dom
    auth & cons & mods & pipe & neg --> puertos
    sql & mem & ml & red & pag & cdn & seg -. implementan .-> puertos
```

### Reglas de dependencia

Las dependencias solo apuntan hacia adentro: adaptadores → aplicación → dominio.

| Capa | Carpeta | Puede importar | No puede importar |
|---|---|---|---|
| Dominio | `backend/src/qhawai/dominio/` | biblioteca estándar, el propio dominio, `qhawai_features.mes` | aplicación, adaptadores, frameworks |
| Aplicación | `backend/src/qhawai/aplicacion/` | dominio y sus puertos | adaptadores, FastAPI, SQLAlchemy, Redis, httpx, numpy… |
| Adaptadores | `backend/src/qhawai/adaptadores/` | todo lo anterior y los frameworks | — |
| Ensamblado | `contenedor.py`, `modulos.py`, `config.py` | todo | — |
| `shared` | `shared/qhawai_features/` | numpy, scipy | backend, ml-service |

`backend/tests/unit/test_arquitectura.py` lee los `import` de cada archivo (también los que están
dentro de funciones) y falla si una capa rompe la tabla. Corre en CI.

### Puertos y sus adaptadores

| Puerto (aplicación) | Adaptador real | Adaptador de prueba |
|---|---|---|
| `UsuarioRepository`, `RefreshTokenRepository`, `ApiKeyRepository`, `PlanActivoRepository` | `sql/repo_usuarios.py` | `memoria.py` |
| `MedicionRepository`, `ModeloRepository`, `PrediccionRepository`, `EnsoRepository`, `GeografiaRepository`, `MapaRepository` | `sql/repo_datos.py` | `memoria_datos.py` |
| `PlanRepository`, `SuscripcionRepository`, `PagoRepository`, `NotificacionRepository` | `sql/repo_negocio.py` | `memoria_negocio.py` |
| `PredictorPort` (inferir, entrenar, recargar) | `cliente_ml.py` (HTTP al ml-service) | `memoria_datos.py` |
| `PagoPort` | `pagos.py` (Mercado Pago sandbox / FakePago) | FakePago |
| `CachePort`, `LimitadorPort`, `BloqueoPort` | `redis_adaptadores.py` | `memoria.py` |
| `CdnPort` | `cdn.py` (purga Cloudflare) | sin efecto |
| `VerificadorHumanoPort` | `turnstile.py` (siteverify de Cloudflare) | `None` = desactivado; falso en pruebas |
| `HasherPort`, `ServicioTokens` | `seguridad.py` (Argon2id, JWT) | los mismos |

`contenedor.py` elige un juego u otro: SQL + Redis + HTTP en Docker, memoria en las pruebas
unitarias. Por eso los casos de uso se prueban sin base de datos ni red.

### Ejemplo de flujo: «ver predicciones del Random Forest»

1. `GET /predicciones?ranura=mejor` llega a `rutas/publicas.py`.
2. La dependencia `publica` arma el `Principal` desde el JWT. Si `principal.ve_modelo_mejor` es
   falso → `Prohibido` (403 `plan-insuficiente`).
3. `ServicioConsultas.predicciones_mes("mejor")` lee las predicciones guardadas
   (`PrediccionRepository`) y la versión activa (`ModeloRepository`), y añade `algoritmo`,
   `umbral` y `f1_prueba`.
4. La respuesta sale con `Cache-Control: private` (no se guarda en la CDN).

## 4. Modelo de dominio

```mermaid
classDiagram
    direction LR
    class Usuario {
        id: UUID
        email
        rol: Rol
        email_verificado_en
        activo
    }
    class Rol {
        <<enum>>
        owner
        agricultor
        empresa
    }
    class Plan {
        codigo: gratis|agri_basico|agri_pro|empresa
        precio_centimos
        capacidades
        limite_rpm
        max_zonas
        es_pago()
    }
    class Suscripcion {
        estado: EstadoSuscripcion
        zonas
        inicio_en / fin_en
        activar_o_renovar()
        vencer()
        cancelar()
        vigente()
    }
    class Pago {
        estado: EstadoPago
        monto_centimos
        referencia_externa
        transicionar()
    }
    class Principal {
        rol
        scopes
        plan
        zonas
        ve_modelo_mejor
    }
    class AjusteENSO {
        factor 1,15
        ventana_meses 2
        aplicar()
    }
    class NivelRiesgo {
        <<enum>>
        bajo
        vigilancia
        alerta
    }
    class InterpoladorIDW {
        potencia 2
        minimo_estaciones 3
    }
    class Confianza {
        <<enum>>
        alta
        media
        baja
    }

    Usuario "1" --> "0..*" Suscripcion
    Suscripcion "*" --> "1" Plan
    Suscripcion "1" --> "0..*" Pago
    Usuario --> Rol
    Plan ..> Principal : capacidades → scopes
    AjusteENSO ..> NivelRiesgo : riesgo ajustado
    InterpoladorIDW ..> Confianza
```

### Reglas que viven en el dominio

| Regla | Dónde |
|---|---|
| **Permisos = rol ∩ plan.** Cada capacidad del plan se vuelve un *scope* (`modelo_mejor` → `modelo:mejor`), pero solo si el rol lo admite (`PERMITIDOS_POR_ROL`). Así un agricultor nunca recibe `api` aunque el plan lo traiga. El owner tiene todos. | `dominio/permisos.py` |
| **Suscripción:** `pendiente → activa → vencida/cancelada`. Renovar suma `periodo_dias` desde el fin vigente; las zonas se cambian una vez por periodo. | `dominio/suscripcion.py` |
| **Pago monótono:** `pendiente → aprobado → reembolsado`, `rechazado → aprobado`. Un webhook atrasado no revierte un aprobado. | `TRANSICIONES_PAGO` |
| **Nivel de riesgo:** `alerta` si riesgo ≥ corte (0,7); `vigilancia` si ≥ umbral del modelo; si no, `bajo`. | `dominio/riesgo.py` |
| **Ajuste El Niño:** con El Niño activo en los 2 meses previos, `riesgo = min(1, p × 1,15)`; `es_sequia` sigue siendo la salida pura del modelo. | `AjusteENSO` |
| **Mapa:** IDW de potencia 2 con al menos 3 estaciones; la confianza baja con la distancia a la estación más cercana. | `dominio/mapa.py` |
| **Contraseñas:** longitud mínima, no estar en la lista de comunes y no ser igual al correo; se guardan con Argon2id (adaptador). | `dominio/politicas.py` |

Las entidades del ciclo de datos (`VersionModelo`, `ModeloAsignado`, `PrediccionRegistro`,
`Instancia`) están junto a sus puertos en `aplicacion/puertos_datos.py`: son estructuras de
intercambio sin reglas propias.

### Ranuras de modelo y planes

| Plan | Precio | Mapa satelital | Modelo |
|---|---|---|---|
| Gratis | S/ 0 | no (OSM) | `estandar` = Árbol de decisión v1 |
| Agricultor Básico | S/ 5 | sí | `estandar` |
| Agricultor Pro | S/ 15 | sí | `estandar` o `mejor` (selector) |
| Empresa | S/ 150 | sí | `estandar` o `mejor` |

`mejor` lleva hoy el **Random Forest v5** (ADR-37). Cada ranura tiene su propio contenedor, versión,
umbral y predicciones guardadas; el owner activa versiones por ranura.

## 5. Ciclo mensual

```mermaid
sequenceDiagram
    actor O as Owner
    participant B as backend
    participant S as qhawai_features
    participant ML as ml-estandar / ml-mejor
    participant DB as PostgreSQL
    participant C as Redis + CDN
    O->>B: POST /admin/datos (CSV SENAMHI)
    B->>DB: mediciones diarias → meses válidos (≥ 90 % días)
    B->>S: SPI-3/SPI-6 con parámetros fijos (1993-2014)
    B->>DB: serie SPI
    B->>B: sincronizar_predictor (versión y SHA-256 del ml-service)
    B->>ML: /predecir (17 variables por estación) — una vez por ranura
    ML-->>B: probabilidad, clase con el umbral del modelo
    B->>DB: predicciones t+1 (+ escenarios t+2, t+3)
    B->>DB: mapa precalculado (provincias, grilla, distritos)
    B->>C: invalidar claves y purgar URLs públicas
```

Reentrenar (`POST /admin/modelos/reentrenar?ranura=…`) usa siempre `ml-estandar` (único con volumen
escribible). Para `mejor` fija la familia `random_forest`; la versión nueva solo se activa sola si
su F1 en prueba no es menor que el del modelo activo de esa ranura.
