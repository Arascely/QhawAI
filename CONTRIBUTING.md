# Cómo contribuir

## Flujo (Spec-Driven Development)

1. Si cambia el comportamiento, **primero** actualiza `specs/` (requisitos, OpenAPI, trazabilidad).
2. Implementa con pruebas. Cobertura mínima: 70 % por servicio.
3. Abre un PR hacia `main`. Los checks `lint`, `test-*`, `build` y `codeql` deben pasar.

## Commits firmados con SSH (SEG-20)

```bash
./scripts/configurar_firma.sh                    # clave ~/.ssh/qhawai_firma + git config local del repo
SUBIR_A_GITHUB=1 ./scripts/configurar_firma.sh   # además la registra en GitHub como «Signing key» (gh)
git log --show-signature -1                      # debe decir «Good "git" signature»
```

El script solo configura este repositorio (`git config --local`). Los commits anteriores quedan
sin firma; `main` solo acepta «Squash and merge», y ese commit lo firma GitHub.

## Protección de `main` (SEG-21)

El dueño del repositorio aplica las reglas con `scripts/configurar_proteccion.sh`
(requiere `gh` autenticado con permisos de administración).

## Estilo

- Python: `ruff check .` y `ruff format .` (config en `ruff.toml`).
- Nombres de dominio en español; comentarios que expliquen el *porqué*.
- Mensajes de commit: `tipo(ámbito): descripción` (`feat`, `fix`, `test`, `docs`, `ci`, `chore`).
