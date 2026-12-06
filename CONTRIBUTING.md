# Cómo contribuir

## Flujo (Spec-Driven Development)

1. Si cambia el comportamiento, **primero** actualiza `specs/` (requisitos, OpenAPI, trazabilidad).
2. Implementa con pruebas. Cobertura mínima: 70 % por servicio.
3. Abre un PR hacia `main`. Los checks `lint`, `test-*`, `build` y `codeql` deben pasar.

## Commits firmados con SSH (SEG-20)

```bash
ssh-keygen -t ed25519 -C "tu-correo" -f ~/.ssh/qhawai_firma
git config --global gpg.format ssh
git config --global user.signingkey ~/.ssh/qhawai_firma.pub
git config --global commit.gpgsign true
# En GitHub: Settings → SSH and GPG keys → New SSH key → Key type: "Signing key"
```

## Protección de `main` (SEG-21)

El dueño del repositorio aplica las reglas con `scripts/configurar_proteccion.sh`
(requiere `gh` autenticado con permisos de administración).

## Estilo

- Python: `ruff check .` y `ruff format .` (config en `ruff.toml`).
- Nombres de dominio en español; comentarios que expliquen el *porqué*.
- Mensajes de commit: `tipo(ámbito): descripción` (`feat`, `fix`, `test`, `docs`, `ci`, `chore`).
