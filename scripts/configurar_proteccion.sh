#!/usr/bin/env bash
# Aplica la protección de la rama main (SEG-21). Ejecutar una vez, como dueño del repo.
# Uso: ./scripts/configurar_proteccion.sh dueño/repositorio
# Antes: crear el repo y subir la rama main (ver «Subir a GitHub» en el README).
set -euo pipefail
REPO="${1:?Uso: $0 dueño/repositorio}"

# Solo «Squash and merge»: historial lineal y el commit que entra a main lo firma GitHub,
# aunque la rama tenga commits antiguos sin firma.
gh api -X PATCH "repos/$REPO" -F allow_squash_merge=true -F allow_merge_commit=false \
  -F allow_rebase_merge=false -F delete_branch_on_merge=true > /dev/null

gh api -X PUT "repos/$REPO/branches/main/protection" \
  -H "Accept: application/vnd.github+json" \
  --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["lint", "test-shared", "test-backend", "test-ml", "build", "frontend", "analyze (python)"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 1, "dismiss_stale_reviews": true },
  "restrictions": null,
  "required_linear_history": true,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON

gh api -X POST "repos/$REPO/branches/main/protection/required_signatures" \
  -H "Accept: application/vnd.github+json"

# Secret scanning + push protection y alertas de Dependabot (SEG-25, SEG-26)
gh api -X PATCH "repos/$REPO" --input - <<'JSON'
{ "security_and_analysis": {
    "secret_scanning": { "status": "enabled" },
    "secret_scanning_push_protection": { "status": "enabled" } } }
JSON
gh api -X PUT "repos/$REPO/vulnerability-alerts"
gh api -X PUT "repos/$REPO/private-vulnerability-reporting"
echo "Protección aplicada a $REPO"
