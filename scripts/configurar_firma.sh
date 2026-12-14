#!/usr/bin/env bash
# Configura la firma de commits con SSH ed25519 en ESTE repositorio (SEG-20).
#
# Uso (desde la raíz, en Git Bash o Linux/macOS):
#   ./scripts/configurar_firma.sh                  # crea ~/.ssh/qhawai_firma si no existe y configura git
#   ./scripts/configurar_firma.sh ~/.ssh/otra      # usa otra clave ed25519
#   SUBIR_A_GITHUB=1 ./scripts/configurar_firma.sh # además registra la clave pública en GitHub (gh)
#
# Qué hace:
#   1. Genera la clave (pide una frase de contraseña; la privada nunca sale de ~/.ssh).
#   2. git config --local: gpg.format=ssh, user.signingkey, commit.gpgsign y tag.gpgsign.
#   3. Crea .git/allowed_signers (fuera del control de versiones) para que
#      `git log --show-signature` verifique las firmas en tu equipo.
#   4. Opcional: `gh ssh-key add --type signing` para que GitHub muestre «Verified».
set -euo pipefail
cd "$(dirname "$0")/.."

CLAVE="${1:-$HOME/.ssh/qhawai_firma}"
PUBLICA="$CLAVE.pub"

if [[ ! -f "$CLAVE" ]]; then
  mkdir -p "$(dirname "$CLAVE")"
  # Comentario neutro: no se incrusta el correo en la clave pública.
  ssh-keygen -t ed25519 -C "qhawai-firma" -f "$CLAVE"
fi
if ! grep -q "^ssh-ed25519 " "$PUBLICA"; then
  echo "La clave $PUBLICA no es ed25519 (SEG-20 exige ed25519)." >&2
  exit 1
fi

correo="$(git config user.email || true)"
if [[ -z "$correo" ]]; then
  echo "Define primero tu correo de git: git config user.email \"...\"" >&2
  exit 1
fi

git config --local gpg.format ssh
git config --local user.signingkey "$PUBLICA"
git config --local commit.gpgsign true
git config --local tag.gpgsign true

FIRMANTES="$(git rev-parse --git-dir)/allowed_signers"
printf '%s namespaces="git" %s\n' "$correo" "$(cat "$PUBLICA")" > "$FIRMANTES"
git config --local gpg.ssh.allowedSignersFile "$FIRMANTES"

if [[ "${SUBIR_A_GITHUB:-0}" == "1" ]]; then
  gh ssh-key add "$PUBLICA" --type signing --title "Qhawai - firma de commits"
else
  echo "Falta registrarla en GitHub: Settings → SSH and GPG keys → New SSH key → Key type «Signing key»"
  echo "(o vuelve a ejecutar con SUBIR_A_GITHUB=1 si tienes gh autenticado)."
fi

echo "Firma configurada. Prueba: git commit --allow-empty -m \"chore: prueba de firma\" && git log --show-signature -1"
echo "Los commits anteriores siguen sin firma; con «Squash and merge» GitHub firma el commit que entra a main."
