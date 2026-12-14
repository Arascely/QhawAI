# 02 — Casos de uso

Los diagramas de secuencia de cada módulo están en [modulos/](modulos/).

## Actores

| Actor | Descripción |
|---|---|
| **Visitante** | Sin login. Mapa público, SPI de los últimos 12 meses, planes. |
| **Agricultor** | Registrado. Ve el detalle de su(s) zona(s) según el plan y recibe alertas. |
| **Empresa** | Registrado. Ve todas las zonas, usa el mejor modelo, la API con API key y los reportes PDF. |
| **Owner** | Dueño de la plataforma (creado por CLI). Gestiona datos, modelos y ENSO; ve las métricas de modelos y de negocio. |
| **ml-service** (×2 ranuras) | Actor secundario de inferencia. |
| **Proveedor de pagos** | Mercado Pago sandbox o FakePago: recibe preferencias y envía webhooks. |
| **Worker** | Ejecuta los jobs programados (vencimientos, conciliación, limpieza). |

## Diagrama

```mermaid
flowchart LR
    V([Visitante])
    AG([Agricultor])
    EM([Empresa])
    OW([Owner])
    ML[[ml-service]]
    PP[[Proveedor de pagos]]
    WK[[Worker]]

    subgraph Consulta
        CU01(CU-01 Mapa de estaciones)
        CU02(CU-02 Serie SPI)
        CU03(CU-03 Predicciones del mes)
        CU04(CU-04 Historial de estación)
        CU23(CU-23 Mapa público)
        CU24(CU-24 Mapa distrital / zona)
        CU25(CU-25 Reporte PDF)
    end
    subgraph Cuenta
        CU10(CU-10 Registrarse)
        CU11(CU-11 Verificar email)
        CU12(CU-12 Iniciar / renovar sesión)
        CU13(CU-13 Cerrar sesión)
        CU14(CU-14 Gestionar API keys)
        CU15(CU-15 Suscribirse)
        CU16(CU-16 Renovar)
        CU17(CU-17 Cambiar zonas)
        CU19(CU-19 Recibir alerta)
        CU20(CU-20 Pagar)
    end
    subgraph Operación
        CU06(CU-06 Cargar CSV)
        CU07(CU-07 Generar predicciones)
        CU08(CU-08 Registrar modelo)
        CU09(CU-09 Activar modelo en ranura)
        CU22(CU-22 Registrar ENSO)
        CU26(CU-26 Precalcular mapa)
        CU27(CU-27 Métricas de modelo)
        CU28(CU-28 Métricas de negocio)
        CU18(CU-18 Revisar vencimientos)
        CU21(CU-21 Procesar webhook)
        CU29(CU-29 Verificar predicciones)
        CU30(CU-30 Reentrenar modelo)
    end

    V --- CU01 & CU02 & CU03 & CU23 & CU10
    AG --- CU12 & CU15 & CU16 & CU17 & CU19 & CU20 & CU24 & CU04
    EM --- CU12 & CU14 & CU15 & CU24 & CU25 & CU04
    OW --- CU06 & CU08 & CU09 & CU22 & CU27 & CU28 & CU26 & CU30
    CU06 -. include .-> CU29
    CU06 -. include .-> CU07
    CU30 -. include .-> CU09
    CU30 --- ML
    CU09 -. include .-> CU07
    CU22 -. include .-> CU26
    CU07 -. include .-> CU26
    CU26 -. include .-> CU19
    CU15 -. include .-> CU20
    CU07 --- ML
    CU09 --- ML
    CU20 --- PP
    PP --- CU21
    WK --- CU18
```

---

## Núcleo

### CU-01 Consultar mapa de estaciones
- **Actor:** cualquiera. **RF:** RF-01, RF-06, RF-63.
- **Flujo:** `GET /estaciones` → caché → si falla: estaciones activas + último SPI-3 + última predicción
  de la ranura `estandar` con su ajuste ENSO y nivel → GeoJSON → caché → 200 con `public` + ETag.
- **Alternos:** caché caída → sigue desde la BD; `If-None-Match` coincide → 304.

### CU-02 Consultar serie SPI
- **Actor:** cualquiera (12 meses) o con `historico:completo` (serie completa). **RF:** RF-02, RF-02b.
- **Flujo:** valida escala y rango → estación existe → caché o `SerieRepository` → puntos ordenados.
- **Alternos:** parámetros inválidos → 422; estación inexistente → 404; sin scope en `/historico` → 401/403.

### CU-03 Consultar predicciones del mes
- **Actor:** cualquiera. **RF:** RF-03, RF-05.
- **Flujo:** `GET /predicciones?fecha` → mes por defecto = el último → caché o repositorio (ranura `estandar`) → lista.

### CU-04 Consultar historial de una estación
- **Actor:** con `historico:completo`. **RF:** RF-04.
- **Flujo:** valida la estación → ranura según `modelo:mejor` → predicciones con el observado y el acierto.

### CU-06 Cargar datos (ciclo mensual)
- **Actor:** Owner (`datos:cargar`). **RF:** RF-08…RF-16b. **Incluye:** CU-29, CU-07.
- **Flujo (CSV mensual del SENAMHI, pantalla «Carga de datos»):**
  1. El owner sube el archivo → tamaño y UTF-8 → la primera línea da estación y periodo `AAAA-MM`.
  2. `POST /admin/datos/previsualizar`: lectura (`S/D` → nulo; `-888` → 0 en lluvia, nulo en
     temperatura y humedad), validaciones (estación existe, fechas del periodo, sin repetidas) y
     resumen. **No guarda nada.**
  3. El owner pulsa «Confirmar carga» → `POST /admin/datos` → SHA-256 (409 si se repite) → transacción:
     *upsert* diario, reagregación mensual (`origen = carga`), SPI-3/6 con los **parámetros fijos**
     (ADR-32), registro de la carga → CU-29 → CU-07 con `fecha_base` = periodo → invalidar caché → resumen.
- **Alternos:** 413; 422 (formato, estación desconocida, todas las filas inválidas); 409
  `sin-parametros-spi` si no se importaron los parámetros; ml-service caído → `predicciones: "pendientes"`.
- El CSV diario genérico (varias estaciones) sigue el mismo flujo sin el paso 2.

### CU-07 Generar predicciones
- **Actor:** CU-06, CU-09, Owner o worker. **Secundario:** ml-service. **RF:** RF-13, RF-14, RF-61, RF-81.
- **Flujo:**
  1. Resuelve las ranuras y las versiones distintas asignadas.
  2. Por cada versión: las 17 variables del notebook por estación (`variables_modelo.py`) →
     `PredictorPort[ranura].predecir` (t+1).
  3. Para t+2 y t+3 rellena la lluvia futura con la climatología (≤ 2014) y vuelve a predecir:
     se guardan con `horizonte` 2 y 3 y `es_escenario = true` (ADR-34).
  4. Verifica que la versión respondida sea la asignada (si no, 409).
  5. `AjusteENSO.aplicar` → `riesgo_ajustado`, `nivel_riesgo`.
  6. Guarda las predicciones y crea o actualiza las alertas (solo t+1).
  7. CU-26 (precálculo del mapa) → invalidar caché.
- **Alternos:** estaciones sin variables completas → `omitidas`; timeout → 503; 422 del ml-service → 502.

### CU-29 Verificar predicciones anteriores
- **Actor:** CU-06. **RF:** RF-16b, RF-19c.
- **Flujo:** con el SPI-3 real del periodo cargado, cada predicción con ese `fecha_objetivo` guarda
  `spi3_real`, `sequia_real` (≤ −1), `acierto` (predicho = real) y `verificado_en`. `GET /desempeno`
  resume los aciertos de t+1 con F1, recall y exactitud balanceada (pantalla «Desempeño real»).
- **Alternos:** sin SPI-3 del mes (faltan meses de la ventana) → no se verifica.

### CU-30 Reentrenar el modelo
- **Actor:** Owner (`modelos:gestionar`), solo a pedido. **Secundario:** ml-service (`estandar`). **RF:** RF-19b, RF-25.
- **Flujo:** `POST /admin/modelos/reentrenar` → dataset con las 17 variables (1993–2014 + meses ≥ 2026
  para entrenar, 2015–2019 para elegir, 2020–2025 para evaluar) → `POST /model/train` con la versión
  siguiente `vN` → el ml-service escribe `vN.pkl`/`.json` → el backend registra los SHA-256 →
  si el F1 en prueba **no es menor** que el del activo, CU-09 en `estandar`; si no, queda registrado sin activar.
- **Alternos:** ml-service caído → 503; el ml-service rechaza los datos (un conjunto sin casos de
  ambas clases) o la versión ya existe → 502 con el detalle del ml-service.

### CU-08 Registrar modelo
- **Actor:** Owner (`modelos:gestionar`). **RF:** RF-17.
- **Flujo:** el owner copia `vN.pkl` y `vN.json` al volumen → calcula los SHA-256 → `POST /admin/modelos` → `registrado`.

### CU-09 Activar modelo en una ranura
- **Actor:** Owner. **RF:** RF-18, RF-22, RF-80. **Incluye:** CU-07.
- **Flujo:** `POST /admin/modelos/{v}/activar?ranura=mejor` → `/model/reload` con los hashes al contenedor
  de esa ranura → verificación y carga atómica → `asignacion_modelo` + historial → regenerar.
- **Alternos:** no registrada → 404; hash distinto o artefacto inválido → 502 y el modelo anterior sigue activo.

---

## M1 · Cuenta

### CU-10 Registrarse
- **Actor:** Visitante. **RF:** RF-30, RF-31.
- **Flujo:** `POST /auth/registro {email, password, nombre, rol}` → política de contraseñas → si el email es
  nuevo: Argon2id, usuario no verificado, token de verificación y mensaje "verificar"; si ya existe:
  mensaje "ya tienes cuenta" → **202 en ambos casos**.
- **Alternos:** rol `owner` → 422; contraseña débil → 422; más de 5 registros por hora por IP → 429.

### CU-11 Verificar email
- **Actor:** usuario registrado. **RF:** RF-31.
- **Flujo:** `POST /auth/verificar-email {token}` → busca el sha256 → vigente y sin usar → marca verificado → 204.
- **Alternos:** token inválido, usado o vencido → 400 genérico; reenvío con `/auth/reenviar-verificacion`.

### CU-12 Iniciar o renovar sesión
- **Actor:** usuario. **RF:** RF-32, RF-33, RF-35.
- **Flujo:** login (límite de intentos + Argon2id) → `ResolutorPermisos` (rol, plan activo, zonas,
  verificado) → JWT de 15 min + cookie de refresh → al expirar, `POST /auth/refresh` rota el token.
- **Alternos:** credenciales inválidas → 401; límite superado → 429; refresh reusado → se revoca la familia y 401.

### CU-13 Cerrar sesión
- **Flujo:** `POST /auth/logout` → revoca la familia → borra la cookie → 204.

### CU-14 Gestionar API keys
- **Actor:** Empresa con el plan activo (`api`). **RF:** RF-38.
- **Flujo:** `POST /cuenta/api-keys {nombre}` → genera `qk_…` → guarda sha256 y prefijo → devuelve el
  secreto **una sola vez**. `DELETE` revoca.
- **Alternos:** más de 5 activas → 409; plan vencido → 403 `plan-inactivo`.

## M2 · Suscripciones

### CU-15 Suscribirse a un plan
- **Actor:** Agricultor o Empresa verificado. **RF:** RF-41, RF-44. **Incluye:** CU-20.
- **Flujo:** `POST /suscripciones {plan, zonas}` → valida el rol, el número de zonas y que los ubigeos sean de Ayacucho
  → crea la suscripción `pendiente` y el pago → `PagoPort.crear_preferencia` → `checkout_url`.
- **Alternos:** ya tiene una pendiente → 409; plan no permitido para el rol → 422; email sin verificar → 403.

### CU-16 Renovar
- **Flujo:** `POST /suscripciones/{id}/renovar` → nuevo pago → `checkout_url`; al aprobarse, `fin = max(fin, ahora) + 30 d`.

### CU-17 Cambiar zonas
- **Flujo:** `PUT /suscripciones/{id}/zonas` → valida `max_zonas` y que no haya cambiado ya en este periodo → reemplaza.
- **Alternos:** ya cambió en el periodo → 409.

### CU-18 Revisar vencimientos (job)
- **Actor:** Worker. **RF:** RF-43.
- **Flujo:** advisory lock → vence las activas → cancela las pendientes de más de 48 h → avisa 3 días antes → libera el lock.

### CU-19 Recibir alerta de zona
- **Actor:** Agricultor (Básico o Pro). **Disparador:** CU-26. **RF:** RF-47.
- **Flujo:** para cada zona suscrita con nivel `vigilancia` o `alerta` (ranura según el plan) → clave de
  idempotencia → `NotificacionPort.enviar` por SMS o WhatsApp (consola) → registro.
- **Alternos:** sin teléfono → registrada como `fallida: sin_telefono`.

### CU-28 Consultar métricas de negocio
- **Actor:** Owner (`negocio:ver`). **RF:** RF-48.
- **Flujo:** `GET /admin/negocio/metricas?desde&hasta` → agregaciones SQL sobre `suscripcion` y `pago` → JSON.

## M3 · Pagos

### CU-20 Pagar una suscripción
- **Actor:** Agricultor o Empresa. **Secundario:** proveedor de pagos. **RF:** RF-50, RF-51.
- **Flujo:** redirección a `checkout_url` → pago con una tarjeta de prueba (o `/dev/pagos/{id}/aprobar` con FakePago)
  → el proveedor redirige al frontend → el frontend consulta `GET /cuenta/pagos/{id}`.

### CU-21 Procesar el webhook de pago
- **Actor:** proveedor de pagos. **RF:** RF-52…RF-55.
- **Flujo:** verificar el HMAC-SHA256 y `ts` → registrar el evento (si está duplicado → 200 y fin) →
  `consultar_pago` → bloquear el pago → validar monto, moneda y referencia → transición → activar o renovar la suscripción → 200.
- **Alternos:** firma inválida → 401; pago desconocido → `ignorado` y 200; error del proveedor → 500 (reintentará).

## M4 · El Niño

### CU-22 Registrar el estado ENSO
- **Actor:** Owner (`enso:gestionar`). **RF:** RF-60…RF-64. **Incluye:** CU-26.
- **Flujo:** `PUT /admin/enso/{mes}` → *upsert* → predicciones de la ventana → reaplicar el ajuste → alertas →
  CU-26 → caché y CDN → resumen.

## M5 · Mapa

### CU-23 Consultar el mapa público
- **Actor:** cualquiera. **RF:** RF-71, RF-73, RF-74.
- **Flujo:** `GET /mapa/provincias` o `/mapa/grilla` → Redis → si falla, `capa_mapa` → si no hay snapshot,
  `estado: "sin_datos"` → 200 con `public` + ETag.

### CU-24 Consultar el mapa distrital o una zona
- **Actor:** Agricultor o Empresa con `zonas:*`. **RF:** RF-72, RF-76.
- **Flujo:** `GET /mapa/distritos` → snapshot completo de la ranura según el plan → filtrar por `zonas` →
  `private, no-store`. `GET /zonas/{ubigeo}` → comprueba que la zona sea suya → detalle + 3 estaciones cercanas.
- **Alternos:** zona ajena → 403; sin scope → 401/403.

### CU-25 Generar un reporte PDF
- **Actor:** Empresa (`reportes:pdf`) u owner. **RF:** RF-78.
- **Flujo:** `GET /reportes/zonas.pdf?fecha&ubigeos` → límite de 10 por hora → caché por sha256 → `ReportePort.generar` → PDF.

### CU-26 Precalcular el mapa
- **Actor:** CU-07, CU-22, Owner (manual). **RF:** RF-75, RF-79.
- **Flujo:** por cada ranura: riesgos por estación → IDW en las celdas → distritos → provincias → `riesgo_zona` +
  `capa_mapa` (ETag) → Redis → purga del CDN → CU-19.
- **Alternos:** menos de 3 estaciones con predicción → snapshot con `estado: "insuficiente"`.

## M7 · Modelos

### CU-27 Consultar las métricas de modelo
- **Actor:** Owner (`modelos:metricas`). **RF:** RF-82.
- **Flujo:** predicciones con el observado → `EvaluadorPredicciones` por versión (modelo puro y ajustado por ENSO) +
  métricas offline del JSON + ocupación de las ranuras → JSON.
