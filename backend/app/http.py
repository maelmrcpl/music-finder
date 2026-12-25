"""Client HTTP partagé : limites de débit par source, nouvelles tentatives, état de santé."""

from __future__ import annotations

import asyncio
import random
import time
from collections import deque
from typing import Any

import httpx

from .config import USER_AGENT


class SourceError(Exception):
    """Une source externe n'a pas pu répondre. `partial` : ce qui a tout de même été obtenu."""

    def __init__(self, source: str, message: str, status: int | None = None, partial: Any = None):
        super().__init__(f"{source} : {message}")
        self.source = source
        self.message = message
        self.status = status
        self.partial = partial


class RateLimiter:
    """Fenêtre glissante : au plus `calls` appels par `period` secondes."""

    def __init__(self, calls: int, period: float, concurrency: int):
        self.calls, self.period = calls, period
        self.slots = asyncio.Semaphore(concurrency)
        self._stamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self._stamps and now - self._stamps[0] >= self.period:
                self._stamps.popleft()
            if len(self._stamps) >= self.calls:
                await asyncio.sleep(self.period - (now - self._stamps[0]))
                self._stamps.popleft()
            self._stamps.append(time.monotonic())


# (appels, période en s, appels simultanés, tentatives, délai max en s)
LIMITS: dict[str, tuple[int, float, int, int, float]] = {
    # Deezer accepte 50 appels par 5 s. Une part est réservée à ce que l'utilisateur attend
    # tout de suite (suggestions, lecture), pour ne pas passer derrière une recherche en cours.
    "deezer": (38, 5.0, 10, 4, 12),
    "deezer_direct": (10, 5.0, 4, 3, 8),
    "reccobeats": (10, 1.0, 4, 3, 15),
    "listenbrainz": (8, 1.0, 4, 3, 25),
    "musicbrainz": (1, 1.1, 1, 3, 10),
    "lastfm": (5, 1.0, 5, 2, 10),
    "itunes": (18, 60.0, 2, 1, 8),
    "youtube": (5, 1.0, 2, 2, 8),
    "audio": (30, 1.0, 10, 3, 15),
}

RETRYABLE = {429, 500, 502, 503, 504}


class Http:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT}, transport=transport, follow_redirects=False
        )
        self._limiters = {name: RateLimiter(c, p, n) for name, (c, p, n, _, _) in LIMITS.items()}
        self.health: dict[str, dict[str, Any]] = {}

    async def request(self, source: str, method: str, url: str, **kwargs: Any) -> httpx.Response:
        _, _, _, attempts, timeout = LIMITS[source]
        limiter = self._limiters[source]
        error = "erreur inconnue"
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(0.6 * 2 ** (attempt - 1) + random.random() * 0.3)
            try:
                async with limiter.slots:
                    await limiter.wait()
                    response = await self.client.request(method, url, timeout=timeout, **kwargs)
            except httpx.HTTPError as exc:
                error = f"injoignable ({type(exc).__name__})"
                continue
            if response.status_code in RETRYABLE:
                error = f"indisponible (HTTP {response.status_code})"
                continue
            if response.status_code >= 400:
                # Requête refusée : la source fonctionne, inutile d'insister.
                raise SourceError(source.removesuffix("_direct"), f"requête refusée (HTTP {response.status_code})", response.status_code)
            self._mark(source, None)
            return response
        self._mark(source, error)
        raise SourceError(source.removesuffix("_direct"), error)

    async def json(self, source: str, url: str, *, method: str = "GET", **kwargs: Any) -> Any:
        response = await self.request(source, method, url, **kwargs)
        try:
            return response.json()
        except ValueError:
            self._mark(source, "réponse illisible")
            raise SourceError(source.removesuffix("_direct"), "réponse illisible") from None

    def _mark(self, source: str, error: str | None) -> None:
        source = source.removesuffix("_direct")
        self.health[source] = {"ok": error is None, "error": error, "at": time.time()}

    async def close(self) -> None:
        await self.client.aclose()
