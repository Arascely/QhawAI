"""Value object `Mes`: un mes calendario (año + mes), siempre representado por su día 1."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

_PATRON = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


@dataclass(frozen=True, order=True, slots=True)
class Mes:
    anio: int
    mes: int

    def __post_init__(self) -> None:
        if not 1 <= self.mes <= 12:
            raise ValueError(f"mes fuera de rango: {self.mes}")
        if not 1900 <= self.anio <= 2200:
            raise ValueError(f"año fuera de rango: {self.anio}")

    # ── Construcción ──
    @classmethod
    def parse(cls, texto: str) -> Mes:
        """Convierte 'YYYY-MM' en Mes. Lanza ValueError si el formato es inválido."""
        coincidencia = _PATRON.match(texto.strip())
        if not coincidencia:
            raise ValueError(f"formato de mes inválido (se espera YYYY-MM): {texto!r}")
        return cls(int(coincidencia.group(1)), int(coincidencia.group(2)))

    @classmethod
    def de_fecha(cls, fecha: date) -> Mes:
        return cls(fecha.year, fecha.month)

    # ── Aritmética ──
    def desplazar(self, meses: int) -> Mes:
        indice = self.anio * 12 + (self.mes - 1) + meses
        return Mes(indice // 12, indice % 12 + 1)

    def siguiente(self) -> Mes:
        return self.desplazar(1)

    def anterior(self, n: int = 1) -> Mes:
        return self.desplazar(-n)

    def meses_hasta(self, otro: Mes) -> int:
        """Número de meses desde `self` hasta `otro` (negativo si `otro` es anterior)."""
        return (otro.anio * 12 + otro.mes) - (self.anio * 12 + self.mes)

    def dias(self) -> int:
        """Días del calendario (considera años bisiestos)."""
        return calendar.monthrange(self.anio, self.mes)[1]

    # ── Conversión ──
    def primer_dia(self) -> date:
        return date(self.anio, self.mes, 1)

    def __str__(self) -> str:
        return f"{self.anio:04d}-{self.mes:02d}"


def rango_meses(desde: Mes, hasta: Mes) -> list[Mes]:
    """Meses entre `desde` y `hasta`, ambos inclusive."""
    if hasta < desde:
        return []
    return [desde.desplazar(i) for i in range(desde.meses_hasta(hasta) + 1)]
