# Política de seguridad — QhawAI

## Versiones soportadas

| Versión | Soporte |
|---|---|
| `main` (última) | ✅ |
| Ramas antiguas | ❌ |

## Cómo reportar una vulnerabilidad

1. **No abras un issue público.**
2. Usa **GitHub → Security → Report a vulnerability** (Private vulnerability reporting).
3. Incluye: componente afectado, pasos para reproducir, impacto y, si puedes, una propuesta de corrección.

Respondemos en un máximo de **5 días hábiles** y publicamos el arreglo y el aviso (GHSA) una vez corregido.

## Alcance

Backend (`/backend`), servicio de inferencia (`/ml-service`), paquete compartido (`/shared`),
infraestructura (`docker-compose.yml`, `.github/`) y frontend (`/frontend`).
Los pagos y notificaciones son **simulados**: no hay dinero real ni SMS reales en juego.

## Controles implementados

Resumen en [`specs/06-seguridad.md`](specs/06-seguridad.md) y [`specs/modulos/M6-infraestructura.md`](specs/modulos/M6-infraestructura.md#6-resumen-de-controles-con-sha-256-y-hmac):
verificación SHA-256 de modelos antes de deserializarlos, Argon2id para contraseñas, JWT con
scopes, refresh tokens rotados, webhooks con HMAC-SHA256, Actions fijadas por SHA, imágenes por
digest y dependencias con hashes.
