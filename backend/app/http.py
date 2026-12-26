"""Client HTTP partagé : limites de débit par source, nouvelles tentatives, état de santé."""

from __future__ import annotations

import asyncio
import random
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from .config import USER_AGENT


class SourceError(Exception):
    """Une source externe n'a pas pu répondre. `partial` : ce qui a tout de même été obtenu.

    `body` : début de sa réponse, qui précise souvent la raison d'un refus.
    """

    def __init__(self, source: str, message: str, status: int | None = None, partial: Any = None, body: str = ""):
        super().__init__(f"{source} : {message}")
        self.source = source
        self.message = message
        self.status = status
        self.partial = partial
        self.body = body


@contextmanager
def expecting(source: str) -> Iterator[None]:
    """Une réponse de forme imprévue devient une panne de cette source, pas de toute la recherche."""
    try:
        yield
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        raise SourceError(source, "réponse inattendue") from exc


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
    "reccobeats": (10, 1.0, 8, 3, 15),
    "listenbrainz": (8, 1.0, 4, 3, 25),
    "musicbrainz": (1, 1.1, 1, 3, 10),
    "lastfm": (5, 1.0, 5, 2, 10),
    "itunes": (18, 60.0, 2, 1, 8),
    "youtube": (10, 1.0, 5, 2, 8),
    "wikidata": (5, 1.0, 3, 1, 12),
    "wikipedia": (10, 1.0, 4, 2, 10),
    "spotify": (5, 1.0, 2, 2, 8),
    "soundcloud": (5, 1.0, 2, 2, 10),
    "google": (10, 1.0, 5, 2, 8),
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

    async def request(self, source: str, method: str, url: str, *, once: bool = False, **kwargs: Any) -> httpx.Response:
        """`once` : ne pas insister, quand répéter la demande ferait deux fois la même chose."""
        _, _, _, attempts, timeout = LIMITS[source]
        attempts = 1 if once else attempts
        limiter = self._limiters[source]
        error, body = "erreur inconnue", ""
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(0.6 * 2 ** (attempt - 1) + random.random() * 0.3)
            try:
                async with limiter.slots:
                    await limiter.wait()
                    response = await self.client.request(method, url, timeout=timeout, **kwargs)
            except httpx.InvalidURL:
                raise SourceError(source.removesuffix("_direct"), "adresse invalide", 400) from None
            except httpx.HTTPError as exc:
                error = f"injoignable ({type(exc).__name__})"
                continue
            if response.status_code in RETRYABLE:
                error, body = f"indisponible (HTTP {response.status_code})", response.text[:2000]
                continue
            if response.status_code >= 400:
                # Requête refusée : la source fonctionne, inutile d'insister.
                raise SourceError(
                    source.removesuffix("_direct"), f"requête refusée (HTTP {response.status_code})",
                    response.status_code, body=response.text[:2000],
                )
            self._mark(source, None)
            return response
        self._mark(source, error)
        raise SourceError(source.removesuffix("_direct"), error, body=body)

    async def download(self, source: str, url: str, max_bytes: int) -> bytes:
        """Télécharge un petit fichier, en refusant de dépasser `max_bytes`."""
        _, _, _, attempts, timeout = LIMITS[source]
        limiter = self._limiters[source]
        error = "erreur inconnue"
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(0.6 * 2 ** (attempt - 1))
            try:
                async with limiter.slots:
                    await limiter.wait()
                    async with self.client.stream("GET", url, timeout=timeout) as response:
                        if response.status_code in RETRYABLE:
                            error = f"indisponible (HTTP {response.status_code})"
                            continue
                        if response.status_code != 200:
                            raise SourceError(source, f"requête refusée (HTTP {response.status_code})", response.status_code)
                        data = bytearray()
                        async for chunk in response.aiter_bytes():
                            data += chunk
                            if len(data) > max_bytes:
                                raise SourceError(source, "fichier trop volumineux")
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                error = f"injoignable ({type(exc).__name__})"
                continue
            self._mark(source, None)
            return bytes(data)
        self._mark(source, error)
        raise SourceError(source, error)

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
