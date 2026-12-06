"""Riesgo de sequía: ajuste por El Niño (M4) y niveles de riesgo."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from qhawai_features.mes import Mes


class CondicionENSO(StrEnum):
    NEUTRAL = "neutral"
    NINO_DEBIL = "nino_debil"
    NINO_MODERADO = "nino_moderado"
    NINO_FUERTE = "nino_fuerte"

    @property
    def es_nino(self) -> bool:
        return self is not CondicionENSO.NEUTRAL


class NivelRiesgo(StrEnum):
    BAJO = "bajo"
    VIGILANCIA = "vigilancia"
    ALERTA = "alerta"


def nivel_riesgo(riesgo: float, umbral: float, corte_alerta: float) -> NivelRiesgo:
    """alerta si riesgo ≥ corte; vigilancia si ≥ umbral del modelo; si no, bajo."""
    if riesgo >= corte_alerta:
        return NivelRiesgo.ALERTA
    if riesgo >= umbral:
        return NivelRiesgo.VIGILANCIA
    return NivelRiesgo.BAJO


@dataclass(frozen=True, slots=True)
class ResultadoAjuste:
    riesgo_ajustado: float
    aplicado: bool
    factor: float
    condicion: CondicionENSO
    mes_enso: Mes | None


@dataclass(frozen=True, slots=True)
class AjusteENSO:
    """Regla de negocio sin reentrenar: riesgo = min(1, p × factor) si hay El Niño."""

    factor_por_defecto: float = 1.15
    factores: Mapping[CondicionENSO, float] = field(default_factory=dict)
    ventana_meses: int = 2

    def __post_init__(self) -> None:
        for f in (self.factor_por_defecto, *self.factores.values()):
            if not 1 <= f <= 2:
                raise ValueError("el factor ENSO debe estar en [1, 2]")

    def factor(self, condicion: CondicionENSO) -> float:
        if not condicion.es_nino:
            return 1.0
        return self.factores.get(condicion, self.factor_por_defecto)

    def condicion_efectiva(
        self, mes_objetivo: Mes, registros: Mapping[Mes, CondicionENSO]
    ) -> tuple[CondicionENSO, Mes | None]:
        """El registro del mes objetivo o, si falta, el más reciente dentro de la ventana."""
        for atras in range(self.ventana_meses + 1):
            mes = mes_objetivo.anterior(atras)
            if mes in registros:
                return registros[mes], mes
        return CondicionENSO.NEUTRAL, None

    def aplicar(
        self, probabilidad: float, mes_objetivo: Mes, registros: Mapping[Mes, CondicionENSO]
    ) -> ResultadoAjuste:
        if not 0 <= probabilidad <= 1:
            raise ValueError("probabilidad fuera de [0, 1]")
        condicion, mes = self.condicion_efectiva(mes_objetivo, registros)
        factor = self.factor(condicion)
        riesgo = min(1.0, round(probabilidad * factor, 4))
        return ResultadoAjuste(max(riesgo, probabilidad), condicion.es_nino, factor, condicion, mes)
