#!/usr/bin/env bash
# Regenera los lockfiles con hashes (Python 3.12, Linux) usados por los Dockerfiles.
# Uso: ./scripts/generar_locks.sh   (requiere `pip install uv`)
# uv conserva las versiones ya fijadas en los .lock; para subirlas: UV_UPGRADE=1 ./scripts/generar_locks.sh
set -euo pipefail
cd "$(dirname "$0")/.."
extra=$(mktemp)
printf "setuptools>=75\n" > "$extra"
uv pip compile backend/pyproject.toml shared/qhawai_features/pyproject.toml "$extra" \
  --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes --no-header \
  -o backend/requirements.lock
uv pip compile ml-service/pyproject.toml "$extra" \
  --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes --no-header \
  -o ml-service/requirements.lock
rm -f "$extra"
# El archivo temporal deja su ruta en los comentarios «# via -r …» (incluye el usuario del sistema).
sed -i -E 's|# via -r .*/(tmp[^/]*\|extra\.in)$|# via -r extra.in (setuptools)|' \
  backend/requirements.lock ml-service/requirements.lock
