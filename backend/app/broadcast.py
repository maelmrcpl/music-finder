"""Partage une même recherche entre plusieurs demandeurs."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

GRACE = 3.0  # secondes avant d'abandonner une recherche que plus personne ne suit


class Broadcast:
    """Exécute un générateur une seule fois et en rejoue tous les événements à chaque abonné."""

    def __init__(self, produce: Callable[[], AsyncIterator[dict[str, Any]]], on_end: Callable[[], None]):
        self._events: list[dict[str, Any]] = []
        self._changed = asyncio.Event()
        self._error: Exception | None = None
        self._finished = False
        self._listeners = 0
        self._on_end = on_end
        self._task = asyncio.create_task(self._run(produce))

    async def _run(self, produce: Callable[[], AsyncIterator[dict[str, Any]]]) -> None:
        try:
            async for event in produce():
                self._events.append(event)
                self._wake()
        except Exception as exc:
            self._error = exc
        finally:
            self._finished = True
            self._on_end()
            self._wake()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        self._listeners += 1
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
                asyncio.get_running_loop().call_later(GRACE, self._abandon)

    def _abandon(self) -> None:
        if not self._listeners:
            self._task.cancel()
