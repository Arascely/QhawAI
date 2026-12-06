# Pruebas de carga (k6)

| Script | Qué mide |
|---|---|
| `predicciones.js` | `GET /predicciones` (con y sin `fecha`) |
| `mapa.js` | `/mapa/provincias`, `/mapa/grilla` (GeoJSON y matriz), `/estaciones` |

Escenarios (`-e ESCENARIO=`): `humo` (1 VU, 30 s), `carga` (100 VUs, 5 min), `estres` (rampa a 400 VUs y recuperación).
Umbrales: `p(95) < 500 ms` y `http_req_failed < 1 %` (RNF-01, RNF-02).

```bash
docker compose up -d --build && docker compose run --rm backend qhawai demo
# Para que el límite por IP (60/min) no distorsione la prueba, confía en la IP de k6:
#   PROXIES_CONFIABLES=172.16.0.0/12,127.0.0.1/32  en .env  (k6 envía X-Forwarded-For aleatorio)
k6 run -e BASE_URL=http://localhost:8000 -e ESCENARIO=carga tests-load/predicciones.js
k6 run -e BASE_URL=http://localhost:8000 -e ESCENARIO=estres tests-load/mapa.js
```

En GitHub: **Actions → carga → Run workflow** (elige el escenario).
