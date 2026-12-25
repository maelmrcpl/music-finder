import asyncio
import time

import httpx
import pytest

from backend.app.http import Http, RateLimiter, SourceError, expecting


async def test_limite_de_debit():
    limiter = RateLimiter(calls=5, period=0.2, concurrency=10)
    stamps = []

    async def call():
        await limiter.wait()
        stamps.append(time.monotonic())

    await asyncio.gather(*(call() for _ in range(12)))
    assert all(stamps[i + 5] - stamps[i] >= 0.19 for i in range(len(stamps) - 5))
    assert stamps[-1] - stamps[0] < 0.7


async def test_telechargement_borne():
    http = Http(httpx.MockTransport(lambda request: httpx.Response(200, content=b"x" * 2000)))
    assert len(await http.download("audio", "https://cdn.test/a", 5000)) == 2000
    with pytest.raises(SourceError, match="volumineux"):
        await http.download("audio", "https://cdn.test/a", 1000)


async def test_adresse_invalide():
    http = Http(httpx.MockTransport(lambda request: httpx.Response(200)))
    with pytest.raises(SourceError):
        await http.request("deezer", "GET", "https://link.deezer.com/\x01")


def test_reponse_inattendue_attribuee_a_la_source():
    with pytest.raises(SourceError) as caught:
        with expecting("lastfm"):
            {"tag": []}["autre"]
    assert caught.value.source == "lastfm"
