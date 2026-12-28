"""Exécute les analyses audio dans plusieurs processus, sans bloquer le serveur.

Avec 0 processus, elles passent dans un fil du serveur, pour les hébergements qui n'en permettent pas.
"""

from __future__ import annotations

import asyncio
import logging
import multiprocessing
import os
import time
from concurrent.futures import Executor, ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import lru_cache
from typing import Any

from ..config import AUDIO_WORKERS

log = logging.getLogger("music-finder")


def _init() -> None:
    # Un seul fil de calcul par processus : évite de saturer la machine.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    try:
        os.nice(5)
    except (OSError, AttributeError):  # os.nice n'existe pas sous Windows
        pass
    _warm_up()


@lru_cache(maxsize=1)  # une fois par processus suffit
def _warm_up() -> None:
    from .analysis import warm_up

    try:
        warm_up()
    except Exception:  # la préparation accélère, elle n'est pas indispensable
        pass


def _analyze(data: bytes) -> dict[str, Any]:
    from .analysis import AudioError, analyze

    try:
        return analyze(data)
    except AudioError as exc:
        return {"error": str(exc)}
    except Exception as exc:  # un extrait corrompu ne doit pas arrêter la recherche
        return {"error": f"analyse impossible ({type(exc).__name__} : {exc})"}


def _ping(delay: float) -> int:
    time.sleep(delay)
    return os.getpid()


IDLE_SECONDS = 300  # au repos, les processus rendent leur mémoire (environ 300 Mo chacun)
TIME_LIMIT = 60  # secondes pour un extrait de 30 s : au-delà, le processus est bloqué
MAX_CRASHES = 3  # arrêts brutaux d'affilée avant de renoncer à l'analyse pour un moment
PAUSE_SECONDS = 60

FAILED = {"error": "l'analyse de cet extrait a échoué"}


class AudioPool:
    def __init__(self, workers: int = AUDIO_WORKERS):
        self.threaded = workers < 1
        self.workers = max(1, workers)
        self._pool: Executor | None = None
        self._slots = asyncio.Semaphore(self.workers)
        self._alone = asyncio.Lock()
        self._active = 0
        self._crashes = 0
        self._paused_until = 0.0
        self._idle_timer: asyncio.TimerHandle | None = None

    def _new(self, workers: int) -> Executor:
        if self.threaded:
            return ThreadPoolExecutor(workers, "audio", initializer=_warm_up)
        return ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"), initializer=_init)

    def _get(self) -> Executor:
        if self._pool is None:
            self._pool = self._new(self.workers)
        return self._pool

    def start(self) -> None:
        """Prépare les processus à l'avance. Appelé dès qu'une recherche commence."""
        if self._pool is None:
            for _ in range(self.workers):
                self._get().submit(_ping, 0.2)
        self._schedule_release()

    async def analyze(self, data: bytes) -> dict[str, Any]:
        self._active += 1
        try:
            async with self._slots:
                if time.monotonic() < self._paused_until:
                    return FAILED
                pool = self._get()
                result = await self._run(pool, data)
                if result is None and self._pool is pool:
                    self._pool = None  # un processus est mort : on repart avec un groupe neuf
            return result if result is not None else await self._retry_alone(data)
        finally:
            self._active -= 1
            self._schedule_release()

    async def _run(self, pool: Executor, data: bytes) -> dict[str, Any] | None:
        """Résultat, ou None si le groupe de processus s'est arrêté pendant l'analyse."""
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.wait_for(loop.run_in_executor(pool, _analyze, data), TIME_LIMIT)
        except TimeoutError:
            _kill(pool)
            if self._pool is pool:
                self._pool = None
            return FAILED
        except (BrokenProcessPool, RuntimeError):  # RuntimeError : groupe fermé entre-temps
            return None

    async def _retry_alone(self, data: bytes) -> dict[str, Any]:
        """Les extraits présents lors d'un arrêt brutal sont repris un par un, à l'écart.

        Seul le vrai coupable échoue alors, sans emporter les autres.
        """
        async with self._alone:
            if time.monotonic() < self._paused_until:
                return FAILED
            pool = self._new(1)
            try:
                result = await self._run(pool, data)
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
            if result is not None:
                self._crashes = 0
                return result
            self._crashes += 1
            if self._crashes >= MAX_CRASHES:
                log.error("L'analyse audio s'arrête à répétition : suspendue %d s.", PAUSE_SECONDS)
                self._crashes, self._paused_until = 0, time.monotonic() + PAUSE_SECONDS
            return FAILED

    def _schedule_release(self) -> None:
        if self._idle_timer:
            self._idle_timer.cancel()
        self._idle_timer = asyncio.get_running_loop().call_later(IDLE_SECONDS, self._release)

    def _release(self) -> None:
        if self._active:
            self._schedule_release()
        else:
            self.close()

    def close(self, *, force: bool = False) -> None:
        """`force` : arrêt du programme, on n'attend pas une analyse bloquée."""
        if self._idle_timer:
            self._idle_timer.cancel()
            self._idle_timer = None
        if self._pool is not None:
            if force:
                _kill(self._pool)
            else:
                self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None


def _kill(pool: Executor) -> None:
    for process in list((getattr(pool, "_processes", None) or {}).values()):
        process.kill()
    pool.shutdown(wait=False, cancel_futures=True)
