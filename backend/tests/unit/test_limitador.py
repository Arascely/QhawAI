from qhawai.adaptadores.salida.transversales import LimitadorMemoria, gcra


class RelojManual:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_rafaga_y_rechazo():
    reloj = RelojManual()
    lim = LimitadorMemoria(reloj)
    resultados = [lim.consumir("k", 5, 60) for _ in range(6)]
    assert [r.permitido for r in resultados] == [True] * 5 + [False]
    assert resultados[4].restante == 0
    assert resultados[5].reinicio_s > 0


def test_recupera_con_el_tiempo():
    reloj = RelojManual()
    lim = LimitadorMemoria(reloj)
    for _ in range(5):
        lim.consumir("k", 5, 60)
    assert not lim.consumir("k", 5, 60).permitido
    reloj.t += 12  # intervalo = 60/5
    assert lim.consumir("k", 5, 60).permitido


def test_claves_independientes():
    lim = LimitadorMemoria(RelojManual())
    for _ in range(5):
        lim.consumir("a", 5, 60)
    assert lim.consumir("b", 5, 60).permitido


def test_gcra_restante():
    r, tat = gcra(None, 0.0, 10, 60)
    assert r.permitido and r.restante == 9 and tat == 6.0
