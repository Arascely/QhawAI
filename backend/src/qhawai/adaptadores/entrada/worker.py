"""Worker de jobs programados (M2 §3): `qhawai worker`."""

from __future__ import annotations

import logging

log = logging.getLogger("qhawai.worker")


def ejecutar_worker(c) -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler

    programador = BlockingScheduler(timezone="UTC")

    def vencimientos() -> None:
        log.info("revisar_vencimientos: %s", c.suscripciones.revisar_vencimientos())

    def conciliar() -> None:
        log.info("conciliar_pagos: %s pagos", c.pagos.conciliar())

    # Cada job toma un advisory lock dentro del caso de uso: varias réplicas no se pisan.
    programador.add_job(vencimientos, "interval", hours=1, id="vencimientos", next_run_time=None)
    programador.add_job(conciliar, "interval", minutes=15, id="conciliar")
    vencimientos()
    log.info("worker iniciado")
    programador.start()
