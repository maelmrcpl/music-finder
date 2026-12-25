"""Partage une même recherche entre plusieurs demandeurs."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

GRACE = 3.0  # secondes avant d'abandonner une recherche que plus personne ne suit


class Interrupted(Exception):
    """La recherche a été arrêtée avant la fin."""


class Broadcast:
    """Exécute un générateur une seule fois et en rejoue tous les événements à chaque abonné."""

    def __init__(self, produce: Callable[[], AsyncIterator[dict[str, Any]]], on_end: Callable[[], None]):
        self._events: list[dict[str, Any]] = []
        self._changed = asyncio.Event()
        self._error: Exception | None = None
        self._finished = False
        self._listeners = 0
        self._on_end: Callable[[], None] | None = on_end
        self._timer: asyncio.TimerHandle | None = None
        self._task = asyncio.create_task(self._run(produce))

    async def _run(self, produce: Callable[[], AsyncIterator[dict[str, Any]]]) -> None:
        try:
            async for event in produce():
                self._events.append(event)
                self._wake()
        except asyncio.CancelledError:
            # Un abonné encore présent doit savoir que la suite ne viendra pas.
            self._error = Interrupted("Recherche interrompue.")
        except Exception as exc:
            self._error = exc
        finally:
            self._finished = True
            self._retire()
            self._wake()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        self._listeners += 1
        if self._timer:
            self._timer.cancel()
            self._timer = None
        position = 0
        try:
            while True:
                changed = self._changed
                while position < len(self._events):
                    position += 1
                    yield self._events[position - 1]
                if self._finished and position >= len(self._events):
                    if self._error:
                        raise self._error
                    return
                if changed is self._changed:
                    await changed.wait()
        finally:
            self._listeners -= 1
            if not self._listeners and not self._finished:
                self._timer = asyncio.get_running_loop().call_later(GRACE, self.stop)

    def _retire(self) -> None:
        if self._on_end:
            self._on_end()
            self._on_end = None

    def stop(self) -> asyncio.Task:
        """Abandonne la recherche. Elle n'est plus proposée au partage dès cet instant."""
        self._retire()
        if not self._finished:
            # Prévenir ici : une tâche annulée avant son premier pas n'exécute rien.
            self._error, self._finished = Interrupted("Recherche interrompue."), True
            self._wake()
        self._task.cancel()
        return self._task
