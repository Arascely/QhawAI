# M3 — Pagos simulados (Mercado Pago sandbox / FakePago)

**Requisitos:** RF-50…RF-57 · **Casos de uso:** CU-20, CU-21 · **Seguridad:** SEG-30…SEG-34

## 1. Alcance y principios

- **Solo simulación.** Por defecto `PAGO_PROVEEDOR=fake`. El adaptador `MercadoPagoSandbox` usa
  credenciales **de prueba** (usuarios y tarjetas de test de Mercado Pago, que no tienen costo).
  Si en algún momento Mercado Pago exigiera un pago real o datos fiscales, se usa solo `FakePago`.
- **Ningún dato de tarjeta pasa por QhawAI:** el usuario paga en la página del proveedor
  (Checkout Pro). Solo guardamos el id del pago, su estado, el monto y la moneda.
- No se envía el email ni el nombre del usuario al proveedor (la preferencia no lleva `payer`).
  Se identifica el pago por `external_reference` = UUID aleatorio del pago.
- **No se confía en el cuerpo del webhook:** solo se usa como aviso. El estado real se obtiene
  consultando la API del proveedor (`GET /v1/payments/{id}`).

## 2. Flujo completo

```mermaid
sequenceDiagram
    actor U as Usuario
    participant API as QhawAI API
    participant CU as CrearSuscripcion / RenovarSuscripcion
    participant PP as PagoPort
    participant MP as Mercado Pago (sandbox) o FakePago
    participant WH as POST /webhooks/{proveedor}
    participant PW as ProcesarWebhookPago

    U->>API: POST /suscripciones {plan, zonas}
    API->>CU: crear suscripción pendiente + pago pendiente (referencia_externa = UUID)
    CU->>PP: crear_preferencia(pago, plan)
    PP->>MP: POST /checkout/preferences (item, monto, PEN, external_reference, notification_url, back_urls)
    MP-->>PP: {id, sandbox_init_point}
    API-->>U: 201 {suscripcion, pago_id, checkout_url}
    U->>MP: Redirección y pago con tarjeta de prueba
    MP-->>U: Redirección a back_url (frontend)
    MP->>WH: POST webhook (x-signature, x-request-id, data.id)
    WH->>PP: verificar_firma(cabeceras, data.id) — HMAC-SHA256
    alt firma inválida o ts fuera de ventana
        WH-->>MP: 401 (se registra sha256 del cuerpo, sin procesar)
    else firma válida
        WH->>PW: procesar(evento)
        PW->>PW: INSERT evento_webhook (UNIQUE proveedor + id_solicitud) — si existe, terminar
        PW->>PP: consultar_pago(data.id)
        PP->>MP: GET /v1/payments/{id}
        MP-->>PP: {status, external_reference, transaction_amount, currency_id}
        PW->>PW: SELECT pago FOR UPDATE por referencia_externa
        PW->>PW: validar monto, moneda y referencia
        PW->>PW: transición idempotente del pago y de la suscripción
        PW->>PW: invalidar caché de permisos del usuario
        WH-->>MP: 200
    end
```

### Verificación de firma de Mercado Pago (`MercadoPagoSandbox.verificar_firma`)
1. Leer `x-signature` → `ts=<ts>,v1=<hex>` y `x-request-id`; `data.id` del query string
   (en minúsculas si es alfanumérico).
2. Construir el manifiesto `id:{data.id};request-id:{x-request-id};ts:{ts};`.
3. Calcular `HMAC-SHA256(MP_WEBHOOK_SECRETO, manifiesto)` en hex y comparar con `v1` usando
   `hmac.compare_digest`.
4. Rechazar si `|ahora − ts| > 300 s` (protege contra reenvíos). Se normaliza `ts` a segundos
   si llega en milisegundos.

> `FakePago` firma sus webhooks con el **mismo esquema** (`FAKE_PAGO_SECRETO`), así que las
> pruebas recorren el mismo código de verificación.

## 3. Estados del pago e idempotencia

```mermaid
stateDiagram-v2
    [*] --> pendiente
    pendiente --> aprobado: status approved y monto/moneda/referencia correctos
    pendiente --> rechazado: rejected
    pendiente --> cancelado: cancelled / expira 48 h
    aprobado --> reembolsado: refunded / charged_back
    rechazado --> aprobado: reintento aprobado del mismo checkout
```

| Mecanismo | Qué evita |
|---|---|
| `evento_webhook UNIQUE (proveedor, id_solicitud)` | Procesar dos veces el mismo envío del webhook |
| `pago.id_pago_proveedor UNIQUE` | Que un mismo pago del proveedor se asocie a dos pagos nuestros |
| `pago.aplicado_en` | Extender la suscripción dos veces con el mismo pago |
| `SELECT … FOR UPDATE` sobre `pago` | Dos webhooks simultáneos del mismo pago |
| Transiciones monótonas | Un webhook atrasado (`pending`) no deshace un `approved` |
| Validar `monto == plan.precio` y `moneda == PEN` | Pagos manipulados o de otro importe → el pago queda `rechazado` con detalle `monto_no_coincide` y se registra el incidente |

Efectos sobre la suscripción (M2): `aprobado` → `activar` o `renovar`; `reembolsado` → `cancelar(reembolso)`.

## 4. FakePago (desarrollo y pruebas)

```mermaid
sequenceDiagram
    actor Dev as Dev / prueba E2E
    participant API as QhawAI API (ENTORNO=dev|test)
    participant FP as FakePago
    Dev->>API: POST /suscripciones → checkout_url = /dev/pagos/{pago_id}
    Dev->>API: POST /dev/pagos/{pago_id}/aprobar  (o /rechazar, /reembolsar)
    API->>FP: registrar el estado simulado (id_pago_proveedor = fake_<uuid>)
    FP->>API: POST /webhooks/fake firmado con HMAC-SHA256
    API-->>Dev: 202
```

- Las rutas `/dev/*` **solo se montan** si `ENTORNO ∈ {dev, test}`; en prod devuelven 404.
- En las pruebas unitarias, `FakePago` se usa en memoria, sin HTTP.

## 5. Comportamiento interno

| Capa | Elementos |
|---|---|
| **Dominio** | `Pago` (máquina de estados), `EstadoPagoProveedor` (VO), `Dinero`, `EventoWebhook` |
| **Casos de uso** | `IniciarPago` (lo usan `CrearSuscripcion` y `RenovarSuscripcion`), `ProcesarWebhookPago`, `ConciliarPagos` (job), `SimularPago` (solo dev) |
| **Puerto `PagoPort`** | `crear_preferencia(pago, plan) -> Preferencia(id, checkout_url)`; `verificar_firma(cabeceras, query) -> bool`; `consultar_pago(id_proveedor) -> EstadoPagoProveedor` |
| **Adaptadores** | `MercadoPagoSandbox` (httpx, `MP_ACCESS_TOKEN` de prueba, timeout 5 s), `FakePago`; router `/webhooks/{proveedor}`; router `/dev/pagos` |
| **Otros puertos** | `PagoRepository`, `EventoWebhookRepository`, `SuscripcionRepository`, `UnidadDeTrabajo` |

## 6. Endpoints

| Método y ruta | Acceso | Descripción |
|---|---|---|
| `POST /webhooks/mercadopago` | público + firma HMAC | Notificaciones de Mercado Pago. |
| `POST /webhooks/fake` | público + firma HMAC | Notificaciones de FakePago (solo dev/test). |
| `GET /cuenta/pagos` | `cuenta` | Historial de pagos del usuario. |
| `GET /cuenta/pagos/{id}` | `cuenta` (dueño) | Estado de un pago (el frontend lo consulta al volver del checkout). |
| `POST /dev/pagos/{id}/{resultado}` | solo dev/test | `resultado ∈ {aprobar, rechazar, reembolsar}`. |
| `GET /admin/pagos` | `negocio:ver` | Listado de pagos para el owner. |

Los webhooks no pasan por el limitador por plan, sino por uno por IP (120/min); se excluyen de
la caché y del CDN.

## 7. Tablas

### `pago`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `UUID` | PK |
| suscripcion_id | `UUID` | FK → suscripcion |
| usuario_id | `UUID` | FK → usuario |
| proveedor | `VARCHAR(15)` | `CHECK IN ('mercadopago','fake')` |
| referencia_externa | `UUID` | UNIQUE (va como `external_reference`) |
| id_preferencia | `VARCHAR(80)` | NULL |
| id_pago_proveedor | `VARCHAR(40)` | UNIQUE, NULL hasta el primer webhook |
| monto_centimos | `INT` | `CHECK (> 0)` |
| moneda | `CHAR(3)` | DEFAULT 'PEN' |
| estado | `VARCHAR(12)` | `CHECK IN ('pendiente','aprobado','rechazado','cancelado','reembolsado')` |
| detalle_estado | `VARCHAR(60)` | NULL (p. ej. `cc_rejected_insufficient_amount`, `monto_no_coincide`) |
| aplicado_en | `TIMESTAMPTZ` | NULL (cuando extendió la suscripción) |
| creado_en, actualizado_en | `TIMESTAMPTZ` | NOT NULL |

Índices: `(suscripcion_id)`, `(usuario_id, creado_en DESC)`, `(estado, creado_en)` (conciliación).

### `evento_webhook`
| Columna | Tipo | Restricciones |
|---|---|---|
| id | `BIGSERIAL` | PK |
| proveedor | `VARCHAR(15)` | NOT NULL |
| id_solicitud | `VARCHAR(80)` | NOT NULL (`x-request-id`) |
| tipo | `VARCHAR(40)` | p. ej. `payment` |
| id_recurso | `VARCHAR(40)` | `data.id` |
| firma_valida | `BOOLEAN` | NOT NULL |
| sha256_cuerpo | `CHAR(64)` | NOT NULL |
| cuerpo | `JSONB` | NULL si la firma es inválida (no se guarda contenido no autenticado) |
| recibido_en, procesado_en | `TIMESTAMPTZ` | |
| resultado | `VARCHAR(20)` | `procesado`, `duplicado`, `ignorado`, `error` |
| error | `VARCHAR(200)` | NULL |

Restricción `UNIQUE (proveedor, id_solicitud)`; índice `(id_recurso)`. Retención: 180 días.

## 8. Reglas de negocio

1. El monto se toma de `plan.precio_centimos` **en el servidor**; el cliente nunca lo envía.
2. Solo se crea un pago si el usuario tiene el email verificado y el plan es compatible con su rol.
3. Un pago `pendiente` caduca a las 48 h (`RevisarVencimientos`).
4. Un webhook de un pago desconocido, con firma válida, se registra como `ignorado` y se responde 200
   (así el proveedor no reintenta indefinidamente).
5. Errores transitorios al consultar al proveedor → 500 para que el proveedor reintente; el evento
   queda con `resultado = error`, y `ConciliarPagos` lo recupera si hace falta.

## 9. Pruebas

| Nivel | Qué se prueba | Archivo |
|---|---|---|
| Unitario | Máquina de estados de `Pago`; un `pending` atrasado no revierte un `approved` | `tests/unit/test_pago.py` |
| Unitario | `verificar_firma` con vectores conocidos: firma correcta, un byte alterado, `ts` fuera de ventana, cabecera mal formada | `tests/unit/test_firma_mercadopago.py` |
| Unitario | `ProcesarWebhookPago` con `FakePago`: idempotencia (mismo evento 2 veces → 1 activación), monto distinto, referencia desconocida, reembolso | `tests/unit/test_procesar_webhook.py` |
| Integración | Dos webhooks concurrentes del mismo pago (dos conexiones) → una sola extensión; unicidad de `id_solicitud` | `tests/integracion/test_pagos_concurrencia.py` |
| Integración | `MercadoPagoSandbox` contra un servidor simulado (`respx`) con respuestas reales de ejemplo | `tests/integracion/test_adaptador_mercadopago.py` |
| API | `/webhooks/*` con firmas válidas e inválidas; `/dev/*` responde 404 con `ENTORNO=prod` | `tests/api/test_webhooks.py` |
| E2E | Suscripción → `/dev/pagos/{id}/aprobar` → suscripción activa → `/dev/pagos/{id}/reembolsar` → cancelada | `tests-e2e/test_flujo_pago.py` |
| Manual (opcional) | Checkout real en sandbox con tarjeta de prueba y webhook vía túnel | `docs/pagos-sandbox.md` |
