# M2 — Planes, suscripciones, alertas y métricas de negocio

**Requisitos:** RF-40…RF-49 · **Casos de uso:** CU-15…CU-19, CU-28

## 1. Planes

Precios en **céntimos de sol** (enteros; nunca `float` para dinero). Periodo: 30 días, prepago y
sin cobro automático (la renovación es un pago nuevo).

| Código | Nombre | Precio | Roles | Zonas máx. | Capacidades (feature flags) | Límite API |
|---|---|---|---|---|---|---|
| `gratis` | Gratis | 0 | agricultor, empresa | 0 | — (mapa público) | 60 req/min |
| `agri_basico` | Agricultor Básico | 500 (S/ 5) | agricultor | 1 | `zonas_propias`, `historico_completo`, `alertas_sms`, `alertas_whatsapp` | 120 req/min |
| `agri_pro` | Agricultor Pro | 1500 (S/ 15) | agricultor | 1 | las de Básico + `modelo_mejor` | 120 req/min |
| `empresa` | Empresa | 15000 (S/ 150) | empresa | todas | `zonas_todas`, `historico_completo`, `modelo_mejor`, `api_acceso`, `reportes_pdf` | 600 req/min y 50 000 req/día por API key |

- Sin suscripción activa, un usuario registrado tiene el plan `gratis` de forma implícita.
- **Feature flag → scope** (M1): `zonas_propias→zonas:propias`, `zonas_todas→zonas:todas`,
  `historico_completo→historico:completo`, `modelo_mejor→modelo:mejor`,
  `alertas_*→alertas`, `api_acceso→api`, `reportes_pdf→reportes:pdf`.
- Los planes viven en la tabla `plan` (seed). Cambiar un precio o una capacidad **no requiere
  cambiar código**; los precios nuevos solo afectan a pagos nuevos.
- Visitante (sin login): igual que `gratis`, con límite de 60 req/min por IP.

## 2. Ciclo de vida de la suscripción

```mermaid
stateDiagram-v2
    [*] --> pendiente: POST /suscripciones
    pendiente --> activa: pago aprobado (webhook)
    pendiente --> cancelada: el usuario cancela / 48 h sin pago (job)
    activa --> activa: renovación pagada (fin += 30 días)
    activa --> vencida: fin_en < ahora (job)
    activa --> cancelada: reembolso o contracargo / el owner cancela / cambio de plan
    vencida --> activa: renovación pagada (fin = ahora + 30 días)
    cancelada --> [*]
```

Reglas:
1. Un usuario tiene como máximo **una** suscripción `activa` y **una** `pendiente`.
2. **Cambio de plan:** se crea una suscripción `pendiente` del plan nuevo. Al aprobarse su pago, la
   `activa` anterior pasa a `cancelada` (motivo `cambio_plan`) **sin prorrateo**.
3. **Renovación:** un pago nuevo sobre la misma suscripción. Al aprobarse:
   `fin_en = max(fin_en, ahora) + 30 días`.
4. Las zonas se eligen al suscribirse: entre 1 y `max_zonas` distritos de Ayacucho (Empresa no elige,
   tiene todas). Se pueden cambiar **una vez por periodo** (evita compartir una cuenta entre muchas zonas).
5. `vencida` y `cancelada` pierden las capacidades en el siguiente refresh del token (≤ 15 min).

## 3. Job de vencimientos y tareas programadas

Un servicio `worker` (mismo código que el backend, comando `qhawai worker`) ejecuta los jobs con
APScheduler. Cada job toma un `pg_try_advisory_lock` para que no corra dos veces si hay varias réplicas.

| Job | Frecuencia | Acción |
|---|---|---|
| `RevisarVencimientos` | cada hora | `activa` con `fin_en < ahora` → `vencida`; `pendiente` con más de 48 h → `cancelada` (y su pago pendiente → `cancelado`); aviso por email 3 días antes del vencimiento (una sola vez por periodo). |
| `ConciliarPagos` (M3) | cada 15 min | Consulta al proveedor los pagos `pendiente` con más de 15 min (por si se perdió un webhook). |
| `LimpiarTokens` (M1) | diario | Borra refresh y verificaciones vencidos hace más de 7 días. |

```mermaid
sequenceDiagram
    participant W as worker (APScheduler)
    participant L as PostgreSQL advisory lock
    participant CU as RevisarVencimientos
    participant S as SuscripcionRepository
    participant N as NotificacionPort
    W->>L: pg_try_advisory_lock(hash('vencimientos'))
    alt lock obtenido
        W->>CU: ejecutar(ahora = Reloj.ahora())
        CU->>S: vencer activas con fin_en < ahora
        CU->>S: cancelar pendientes > 48 h
        CU->>S: activas que vencen en ≤ 3 días sin aviso
        CU->>N: enviar(email, "vence_pronto")
        W->>L: unlock
    else otra réplica lo tiene
        W-->>W: omitir
    end
```

## 4. Alertas a agricultores (SMS/WhatsApp simulados)

Después de cada precálculo del mapa (M5), el caso de uso `NotificarAlertasZona` hace lo siguiente:

```mermaid
flowchart TD
    A[Precálculo del mapa terminado para fecha_objetivo] --> B[Suscripciones activas con flag alertas_*]
    B --> C[Por cada zona suscrita: riesgo_zona con el modelo que corresponde al plan]
    C --> D{nivel_riesgo}
    D -- bajo --> X[Nada]
    D -- vigilancia / alerta --> E[clave = sha256 suscripción + ubigeo + fecha_objetivo + nivel]
    E --> F{¿Ya existe en notificacion?}
    F -- sí --> X
    F -- no --> G{¿Tiene teléfono?}
    G -- no --> H[Registrar como fallida: sin_telefono]
    G -- sí --> I[NotificacionPort.enviar en canal_alertas]
    I --> J[Registrar como enviada]
```

- `NotificacionPort.enviar(Mensaje(canal, destino, plantilla, variables)) -> ResultadoEnvio`.
- **Adaptadores:** `NotificacionConsola`, que escribe un log JSON con el destino enmascarado
  (`+51******321`), y `NotificacionFalsa`, que guarda los mensajes en memoria para las pruebas.
  Más adelante se podrían añadir Twilio o WhatsApp Cloud API sin tocar el dominio.
- Si el nivel sube (`vigilancia → alerta`), se envía otra notificación; si baja, no.
- Texto de ejemplo: `QhawAI: riesgo de sequía ALTO (78 %) en Huanta para abril 2026. Ajuste El Niño aplicado.`

## 5. Métricas de negocio (owner)

`GET /admin/negocio/metricas?desde&hasta` (scope `negocio:ver`):

| Métrica | Definición |
|---|---|
| `suscriptores_activos` | Por plan, al momento de la consulta |
| `mrr_centimos` | Σ precio de los planes de las suscripciones activas |
| `ingresos_centimos` | Σ de pagos `aprobado` por mes (menos los reembolsados) |
| `altas`, `renovaciones`, `vencidas`, `cancelaciones` | Por mes |
| `churn` | vencidas o canceladas en el mes / activas al inicio del mes |
| `conversion_pago` | pagos aprobados / pagos creados |

También `GET /admin/suscripciones?estado&plan&pagina` y `GET /admin/pagos?estado&pagina`.
Los emails aparecen enmascarados en los listados (`g***@dominio`).

## 6. Comportamiento interno

| Capa | Elementos |
|---|---|
| **Dominio** | `Plan`, `Capacidad`, `Suscripcion` (máquina de estados: `activar(pago, ahora)`, `vencer(ahora)`, `cancelar(motivo)`, `renovar(pago, ahora)`), `ZonaSuscrita`, `Dinero` (VO en céntimos + moneda), `NivelRiesgo` |
| **Casos de uso** | `ListarPlanes`, `CrearSuscripcion`, `RenovarSuscripcion`, `CambiarZonas`, `CancelarSuscripcion`, `RevisarVencimientos`, `NotificarAlertasZona`, `ConsultarMetricasNegocio` |
| **Puertos** | `PlanRepository`, `SuscripcionRepository`, `NotificacionRepository`, `NotificacionPort`, `PagoPort` (M3), `DistritoRepository` (M5), `RelojPort`, `BloqueoPort` (advisory lock) |
| **Adaptadores** | Repositorios SQLAlchemy, `NotificacionConsola`, `NotificacionFalsa`, `BloqueoPostgres`, `ProgramadorAPScheduler` |

## 7. Endpoints

| Método y ruta | Scope | Descripción |
|---|---|---|
| `GET /planes` | público (cacheable) | Planes con precios y capacidades. |
| `POST /suscripciones` | `cuenta` + email verificado | `{plan, zonas[]}` → suscripción `pendiente` + pago + `checkout_url` (M3). |
| `GET /cuenta/suscripcion` | `cuenta` | Suscripción actual (activa o pendiente) y sus zonas. |
| `POST /suscripciones/{id}/renovar` | `cuenta` (dueño) | Crea un pago nuevo → `checkout_url`. |
| `PUT /suscripciones/{id}/zonas` | `cuenta` (dueño) | Cambia las zonas (una vez por periodo). |
| `POST /suscripciones/{id}/cancelar` | `cuenta` (dueño) | Solo si está `pendiente`. |
| `GET /cuenta/notificaciones` | `alertas` | Historial de alertas recibidas. |
| `GET /admin/suscripciones` | `negocio:ver` | Listado paginado. |
| `GET /admin/negocio/metricas` | `negocio:ver` | Métricas de §5. |

## 8. Tablas

### `plan`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `SMALLSERIAL` | PK |
| codigo | `VARCHAR(20)` | UNIQUE |
| nombre | `VARCHAR(60)` | NOT NULL |
| precio_centimos | `INT` | `CHECK (>= 0)` |
| moneda | `CHAR(3)` | DEFAULT 'PEN' |
| periodo_dias | `SMALLINT` | DEFAULT 30 |
| roles_permitidos | `VARCHAR(12)[]` | NOT NULL |
| max_zonas | `SMALLINT` | NULL = todas |
| capacidades | `TEXT[]` | NOT NULL |
| limite_rpm | `INT` | NOT NULL |
| limite_diario_api | `INT` | NULL |
| activo | `BOOLEAN` | DEFAULT true |

### `suscripcion`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `UUID` | PK |
| usuario_id | `UUID` | FK → usuario |
| plan_id | `SMALLINT` | FK → plan |
| estado | `VARCHAR(10)` | `CHECK IN ('pendiente','activa','vencida','cancelada')` |
| inicio_en, fin_en | `TIMESTAMPTZ` | NULL mientras está pendiente; `CHECK (fin_en > inicio_en)` |
| zonas_cambiadas_en | `TIMESTAMPTZ` | NULL |
| aviso_vencimiento_en | `TIMESTAMPTZ` | NULL |
| cancelada_en | `TIMESTAMPTZ` | NULL |
| motivo_cancelacion | `VARCHAR(30)` | NULL |
| creada_en, actualizada_en | `TIMESTAMPTZ` | NOT NULL |

Índices:
- `UNIQUE (usuario_id) WHERE estado = 'activa'`
- `UNIQUE (usuario_id) WHERE estado = 'pendiente'`
- `(estado, fin_en)` (job de vencimientos)
- `(plan_id, estado)` (métricas)

### `zona_suscrita`
| Columna | Tipo | Restricciones |
|---|---|---|
| suscripcion_id | `UUID` | FK → suscripcion ON DELETE CASCADE |
| distrito_ubigeo | `CHAR(6)` | FK → distrito |

PK `(suscripcion_id, distrito_ubigeo)`; índice `(distrito_ubigeo)`. El máximo de zonas
(`max_zonas`) se valida en `CrearSuscripcion` y en `CambiarZonas`.

### `notificacion`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| usuario_id | `UUID` | FK → usuario |
| canal | `VARCHAR(10)` | `CHECK IN ('email','sms','whatsapp')` |
| plantilla | `VARCHAR(40)` | NOT NULL |
| clave_idempotencia | `CHAR(64)` | UNIQUE (sha256) |
| referencia | `JSONB` | `{ubigeo, fecha_objetivo, nivel}` (sin el teléfono) |
| estado | `VARCHAR(10)` | `CHECK IN ('enviada','fallida')` |
| error | `VARCHAR(60)` | NULL |
| creada_en | `TIMESTAMPTZ` | NOT NULL |

Índice `(usuario_id, creada_en DESC)`.

## 9. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | Máquina de estados de `Suscripcion`: todas las transiciones válidas e inválidas, renovación antes y después del vencimiento | `tests/unit/test_suscripcion.py` |
| Unitario | `CrearSuscripcion`: rol no permitido, demasiadas zonas, email sin verificar, ya hay una pendiente | `tests/unit/test_crear_suscripcion.py` |
| Unitario | `RevisarVencimientos` con `RelojFijo` (justo antes y después de `fin_en`, aviso único) | `tests/unit/test_revisar_vencimientos.py` |
| Unitario | `NotificarAlertasZona`: idempotencia, subida de nivel, falta de teléfono, canal preferido | `tests/unit/test_notificar_alertas.py` |
| Integración | Índices únicos parciales (dos activas → `IntegrityError`); advisory lock con dos ejecuciones concurrentes | `tests/integracion/test_repos_suscripciones.py` |
| API | Endpoints de §7 con `FakePago`; métricas con datos sembrados | `tests/api/test_suscripciones.py`, `test_metricas_negocio.py` |
| E2E | Suscribirse a Básico → pago falso aprobado → refresh → acceso a `/zonas/{ubigeo}` → cargar CSV con sequía → aparece una notificación en el log | `tests-e2e/test_flujo_suscripcion.py` |
