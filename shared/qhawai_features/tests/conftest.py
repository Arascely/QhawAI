import random
from datetime import date, timedelta

import pytest


@pytest.fixture
def serie_diaria_sintetica():
    """30 años de lluvia diaria sintética con estacionalidad andina (lluvias dic–mar)."""
    rng = random.Random(42)
    inicio, fin = date(1993, 1, 1), date(2022, 12, 31)
    datos = {}
    dia = inicio
    while dia <= fin:
        humedo = dia.month in (12, 1, 2, 3)
        prob = 0.6 if humedo else 0.08
        datos[dia] = round(rng.expovariate(1 / 8), 1) if rng.random() < prob else 0.0
        dia += timedelta(days=1)
    return datos
