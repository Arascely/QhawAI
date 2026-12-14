"""Datos diarios SINTÉTICOS para desarrollo, demo y pruebas (no son datos reales de SENAMHI)."""

from __future__ import annotations

import csv
import io
import random
from collections.abc import Iterable
from datetime import date, timedelta


def generar_csv(
    codigos: Iterable[str],
    desde: date = date(1993, 1, 1),
    hasta: date = date(2026, 3, 31),
    semilla: int = 7,
    sequia_final: bool = True,
    huecos: bool = True,
) -> bytes:
    """Lluvia diaria con estacionalidad andina (lluvias dic–mar), algunos `S/D`/`-888` y huecos.

    Si `sequia_final`, los últimos 4 meses son muy secos en la mitad de las estaciones,
    para que el mapa muestre riesgo alto en el sur.
    """
    rng = random.Random(semilla)  # noqa: S311 - datos sintéticos, no criptografía
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\n")
    escritor.writerow(["estacion_codigo", "fecha", "precipitacion_mm", "temp_max_c", "temp_min_c"])
    codigos = list(codigos)
    inicio_seco = hasta - timedelta(days=120)
    for indice, codigo in enumerate(codigos):
        factor = 0.7 + 0.6 * rng.random()
        seca = sequia_final and indice >= len(codigos) // 2
        dia = desde
        while dia <= hasta:
            humedo = dia.month in (12, 1, 2, 3)
            prob = (0.6 if humedo else 0.08) * (0.15 if seca and dia >= inicio_seco else 1)
            lluvia = round(rng.expovariate(1 / (8 * factor)), 1) if rng.random() < prob else 0.0
            r = rng.random()
            if huecos and r < 0.003:
                dia += timedelta(days=1)  # fila ausente
                continue
            valor: str = (
                "S/D" if huecos and r < 0.006 else ("-888" if huecos and r < 0.008 else str(lluvia))
            )
            escritor.writerow(
                [
                    codigo,
                    dia.isoformat(),
                    valor,
                    f"{18 + 4 * rng.random():.1f}",
                    f"{4 + 3 * rng.random():.1f}",
                ]
            )
            dia += timedelta(days=1)
    return salida.getvalue().encode()


def parametros_sinteticos(contenido: bytes, hasta_anio: int = 2014) -> dict:
    """Parámetros gamma con el formato de `spi_params.json`, ajustados sobre datos SINTÉTICOS.

    Solo para demo y pruebas: la app NUNCA ajusta parámetros con datos reales; los reales los
    exporta el notebook (ajuste 1993-2014) y se cargan con `qhawai importar-parametros-spi`.
    """
    from collections import defaultdict

    from qhawai_features.agregacion import ConfigAgregacion, agregar_serie, normalizar_valor
    from qhawai_features.mes import Mes
    from qhawai_features.spi import CalculadorSPIGammaMLE, PeriodoCalibracion

    diarios: dict[str, dict[date, float | None]] = defaultdict(dict)
    for fila in csv.DictReader(io.StringIO(contenido.decode())):
        valor = "0" if fila["precipitacion_mm"] == "-888" else fila["precipitacion_mm"]
        diarios[fila["estacion_codigo"]][date.fromisoformat(fila["fecha"])] = normalizar_valor(
            valor
        )
    periodo = PeriodoCalibracion(Mes(1993, 1), Mes(hasta_anio, 12))
    calculador = CalculadorSPIGammaMLE()
    estaciones = {}
    for codigo, dias in diarios.items():
        mensual = {
            m: v.precipitacion_mm for m, v in agregar_serie(dias, ConfigAgregacion()).items()
        }
        estaciones[codigo] = {
            f"spi{k}": {
                str(m): {"q": p.prob_cero, "alfa": p.alfa, "beta": p.beta}
                for m, p in calculador.calibrar(mensual, k, periodo).items()
            }
            for k in (3, 6)
        }
    return {"periodo_ajuste": f"1993-{hasta_anio}", "escalas": [3, 6], "estaciones": estaciones}
