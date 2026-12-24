"""Exécute les analyses audio dans plusieurs processus, sans bloquer le serveur."""

from __future__ import annotations

import asyncio
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import Any

from ..config import AUDIO_WORKERS


def _init() -> None:
    # Un seul fil de calcul par processus : évite de saturer la machine.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    try:
        os.nice(5)
    except OSError:
        pass
    from .analysis import warm_up

    warm_up()


def _analyze(data: bytes) -> dict[str, Any]:
    from .analysis import AudioError, analyze

    try:
        return analyze(data)
    except AudioError as exc:
        return {"error": str(exc)}
    except Exception as exc:  # un extrait corrompu ne doit pas arrêter la recherche
        return {"error": f"analyse impossible ({type(exc).__name__})"}


def _ping(delay: float) -> int:
    import time

    time.sleep(delay)
    return os.getpid()


class AudioPool:
    def __init__(self, workers: int = AUDIO_WORKERS):
        self.workers = workers
        self._pool: ProcessPoolExecutor | None = None

    def _get(self) -> ProcessPoolExecutor:
        if self._pool is None:
            self._pool = ProcessPoolExecutor(
                self.workers, mp_context=multiprocessing.get_context("spawn"), initializer=_init
            )
        return self._pool

    def start(self) -> None:
        for _ in range(self.workers):
            self._get().submit(_ping, 0.2)

    async def analyze(self, data: bytes) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(self._get(), _analyze, data)
        except BrokenProcessPool:
            self._pool = None  # un processus est mort : on repart avec un groupe neuf
            return await loop.run_in_executor(self._get(), _analyze, data)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
