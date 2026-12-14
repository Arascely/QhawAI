"""Backend local SIN Docker ni PostgreSQL, para desarrollar el frontend en modo API.

- Repositorios en memoria (los datos se pierden al cerrar).
- ml-service real dentro del mismo proceso: carga `v1.pkl` verificando su SHA-256.
- Siembra los datos reales: parámetros SPI, histórico SENAMHI 1993-2025 y el modelo v1, y genera
  la predicción de enero 2026 (con escenarios para febrero y marzo).

Requisitos (fuera de git): el Excel del SENAMHI, spi_params.json y v1.pkl/v1.json
(scripts/entrenar_v1.py). Variables: ADMIN_EMAIL y ADMIN_PASSWORD (≥ 12 caracteres).

Uso (desde la raíz):
  ADMIN_EMAIL=admin@qhawai.pe ADMIN_PASSWORD='...' .venv/Scripts/python scripts/servidor_local.py
  cd frontend && npm run dev        → http://localhost:5173 (el proxy de Vite apunta al puerto 8000)

Para producción usa docker compose (PostgreSQL + Redis + ml-service): ver README.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MODELOS = RAIZ / "ml-service" / "models"
EXCEL = RAIZ / "ml-service" / "entrenamiento" / "datos" / "INF METEOROLOGICA DIARIA - 16209.xlsx"
VERSION = "v1"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    email, clave = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if not email or not clave or len(clave) < 12:
        print("Define ADMIN_EMAIL y ADMIN_PASSWORD (al menos 12 caracteres).")
        return 2
    for ruta in (EXCEL, MODELOS / "spi_params.json", MODELOS / f"{VERSION}.pkl"):
        if not ruta.exists():
            print(f"Falta {ruta.relative_to(RAIZ)} (ver la cabecera de este script).")
            return 2

    import uvicorn
    from fastapi.testclient import TestClient
    from qhawai.adaptadores.entrada.api.app import crear_app
    from qhawai.adaptadores.entrada.lector_historico import leer_excel_senamhi
    from qhawai.adaptadores.salida.cliente_ml import ClienteMLHttp
    from qhawai.aplicacion.casos_uso.pipeline import importar_parametros_spi
    from qhawai.config import Configuracion
    from qhawai.contenedor import crear_contenedor_memoria
    from qhawai.dominio.entidades import Usuario
    from qhawai.dominio.permisos import Rol
    from qhawai_ml.api import crear_app as crear_app_ml
    from qhawai_ml.config import ConfiguracionML
    from qhawai_ml.integridad import sha256_archivo
    from qhawai_ml.servicio import ServicioModelo

    # Secretos efímeros: se generan en cada arranque y nunca se escriben a disco.
    token_ml = secrets.token_urlsafe(32)
    config = Configuracion(
        _env_file=None, entorno="dev", jwt_secreto=os.environ.get("JWT_SECRETO") or secrets.token_urlsafe(48),
        ml_token_interno=token_ml, url_frontend="http://localhost:5173",
    )  # type: ignore[call-arg]
    c = crear_contenedor_memoria(config)

    # ml-service real en el mismo proceso (sin red): el cliente HTTP habla con su app ASGI.
    servicio_ml = ServicioModelo(MODELOS, "1.9.1")
    app_ml = crear_app_ml(servicio_ml, ConfiguracionML(modelos_dir=MODELOS, ml_token_interno=token_ml))
    for ranura in ("estandar", "mejor"):
        c.repos.predictores[ranura] = ClienteMLHttp("", token_ml, cliente=TestClient(app_ml))

    ahora = c.reloj.ahora()
    c.auth.usuarios.crear(Usuario(id=uuid.uuid4(), email=email.lower(), hash_password=c.auth.hasher.hash(clave),
                                  rol=Rol.OWNER, nombre="Administrador", email_verificado_en=ahora))  # fmt: skip

    datos_spi = json.loads((MODELOS / "spi_params.json").read_text(encoding="utf-8"))
    print("Parámetros SPI:", importar_parametros_spi(c.repos.estaciones, c.repos.mediciones, datos_spi))
    print("Leyendo el histórico del Excel (≈ 1 min)…")
    codigos = [e.codigo for e in c.repos.estaciones.listar_activas()]
    lectura = leer_excel_senamhi(EXCEL, codigos, 1993, 2025)
    resumen = c.cargar_datos(EXCEL.read_bytes(), EXCEL.name, lectura, None, origen="historico", generar=False)
    print(f"Histórico: {resumen['filas_insertadas']} días, {resumen['meses_recalculados']} meses")

    c.modelos_servicio.registrar(
        VERSION, sha256_archivo(MODELOS / f"{VERSION}.pkl"), sha256_archivo(MODELOS / f"{VERSION}.json"), None
    )
    c.modelos_servicio.activar(VERSION, "mejor", None, regenerar=False)
    _, generacion = c.modelos_servicio.activar(VERSION, "estandar", None, regenerar=True)
    for r in generacion or []:
        print(f"Predicciones {r.modelo_version}: {r.generadas} (t+1) + {r.escenarios} escenarios; "
              f"omitidas {len(r.omitidas)}")  # fmt: skip

    print("\nAPI en http://127.0.0.1:8000  ·  frontend: cd frontend && npm run dev")
    uvicorn.run(crear_app(c), host="127.0.0.1", port=8000, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
