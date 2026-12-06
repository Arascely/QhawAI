"""Políticas de dominio simples (contraseñas)."""

from __future__ import annotations

from qhawai.dominio.errores import ErrorValidacion

# Muestra de contraseñas muy comunes; la lista completa (10 000) se puede cargar desde archivo.
CONTRASENAS_COMUNES = frozenset(
    {
        "123456789012", "contraseña123", "password1234", "qwertyuiop12", "aaaaaaaaaaaa",
        "ayacucho2024", "ayacucho2025", "ayacucho2026", "qhawai123456", "123456123456",
    }
)  # fmt: skip

LONGITUD_MINIMA = 12


def validar_contrasena(contrasena: str, email: str = "") -> None:
    if len(contrasena) < LONGITUD_MINIMA:
        raise ErrorValidacion(f"la contraseña debe tener al menos {LONGITUD_MINIMA} caracteres")
    if contrasena.lower() in CONTRASENAS_COMUNES:
        raise ErrorValidacion("la contraseña es demasiado común")
    if email and contrasena.lower() == email.lower():
        raise ErrorValidacion("la contraseña no puede ser igual al email")
