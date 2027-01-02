"""API HTTP, avec le faux internet de test_pipeline."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.broadcast import Broadcast
from backend.app.cache import Cache
from backend.tests.test_pipeline import OTHERS, final, make, run  # noqa: F401


@pytest.fixture
def client(make, monkeypatch):  # noqa: F811
    finder, internet = make()
    main.app.state.finder = finder
    monkeypatch.setattr(main, "SEARCHES", main.Throttle(1000))
    test_client = TestClient(main.app, base_url="http://localhost", follow_redirects=False)
    test_client.internet = internet
    return test_client


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_flux_de_resultats(client):
    response = client.get("/api/similar/stream?track_id=1")
    assert response.headers["content-type"].startswith("text/event-stream")
    received = events(response)
    assert received[-1]["type"] == "done" and len(final(received)) == len(OTHERS)
    track = next(iter(final(received).values()))
    assert {"isrc", "popularity", "waveform", "loudness"} <= track.keys()


def test_reponse_unique_pour_les_scripts(client):
    body = client.get("/api/similar?track_id=1").json()
    scores = [t["score"] for t in body["tracks"]]
    assert len(scores) == len(OTHERS) and scores == sorted(scores, reverse=True)


def test_titre_inconnu(client):
    assert events(client.get("/api/similar/stream?track_id=999"))[-1]["type"] == "failure"
    assert client.get("/api/similar?track_id=999").status_code == 404
    assert client.get("/api/preview/999").status_code == 404


def test_extrait_redirige(client):
    response = client.get("/api/preview/2")
    assert response.status_code == 302 and response.headers["location"] == "https://cdnt-preview.dzcdn.net/2.mp3"


@pytest.mark.parametrize("path", [
    "/api/search", "/api/search?q=", "/api/search?q=" + "a" * 301, "/api/similar?track_id=abc",
    "/api/similar?track_id=-1", "/api/preview/abc", "/api/similar?track_id=99999999999999999999999",
])
def test_demandes_invalides(client, path):
    response = client.get(path)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


def test_lien_non_reconnu(client):
    response = client.get("/api/search", params={"q": "https://exemple.fr/track/1"})
    assert response.status_code == 422 and "Lien non reconnu" in response.json()["detail"]


def test_adresse_inconnue(client):
    response = client.get("/api/nimporte/quoi")
    assert response.status_code == 404 and response.json() == {"detail": "Adresse inconnue."}


def test_source_en_panne(make):  # noqa: F811
    main.app.state.finder, _ = make(down=["deezer"])
    response = TestClient(main.app, base_url="http://localhost").get("/api/search?q=test")
    assert response.status_code == 502 and "Deezer ne répond pas" in response.json()["detail"]


def test_en_tetes_de_securite(client):
    for path in ("/api/health", "/api/nimporte", "/api/similar/stream?track_id=1"):
        headers = client.get(path).headers
        assert "default-src 'self'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"


def test_hote_etranger_refuse(client):
    assert client.get("/api/health", headers={"host": "pirate.example"}).status_code == 400


async def test_recherches_simultanees_partagees(make):  # noqa: F811
    alone, internet_alone = make()
    await run(alone)
    finder, internet = make()
    results = await asyncio.gather(*(run(finder) for _ in range(4)))
    assert all(final(r) == final(results[0]) for r in results)
    assert len(internet.calls) == len(internet_alone.calls)
    assert finder._running == {}


async def test_diffusion_abandonnee_sans_auditeur(monkeypatch):
    monkeypatch.setattr("backend.app.broadcast.GRACE", 0.01)
    ended = []

    async def endless():
        while True:
            yield {"n": 1}
            await asyncio.sleep(0.001)

    broadcast = Broadcast(endless, lambda: ended.append(True))
    stream = broadcast.listen()
    await anext(stream)
    await stream.aclose()
    await asyncio.sleep(0.05)
    assert ended == [True]


def test_cache_borne(tmp_path):
    cache = Cache(tmp_path / "c.sqlite")
    import os

    for i in range(600):
        cache.set("t", str(i), os.urandom(1000).hex(), ttl=1000 + i)
    assert cache.trim(10_000_000) == 0
    assert cache.trim(500_000, compact=True) > 0 and cache.size() <= 500_000
    left = cache.get_many("t", map(str, range(600)))
    assert "599" in left and "0" not in left


def test_page_introuvable_servie_par_l_interface(tmp_path):
    (tmp_path / "index.html").write_text("<title>Music Finder</title>")
    from unittest.mock import patch

    from starlette.applications import Starlette
    from starlette.routing import Mount

    with patch.object(main, "FRONTEND_DIST", tmp_path):
        site = TestClient(Starlette(routes=[Mount("/", main.Frontend(directory=tmp_path, html=True))]))
        assert site.get("/").status_code == 200
        missing = site.get("/inconnu")
        assert missing.status_code == 404 and "Music Finder" in missing.text
        assert "Music Finder" not in site.get("/assets/x.js").text


def test_autre_site_refuse(client):
    assert client.get("/api/search?q=x", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.get("/api/health", headers={"sec-fetch-site": "same-origin"}).status_code == 200


@pytest.mark.parametrize("query", ["https://[", "https://deezer.com\u2100/track/1", "https://link.deezer.com/\x01"])
def test_lien_mal_forme(client, query):
    response = client.get("/api/search", params={"q": query})
    assert response.status_code in (404, 422) and isinstance(response.json()["detail"], str)


def test_methode_non_autorisee(client):
    assert client.post("/api/search?q=x").json() == {"detail": "Méthode non autorisée."}


async def test_abonne_prevenu_si_la_recherche_est_arretee():
    from backend.app.broadcast import Interrupted

    async def endless():
        while True:
            yield {"n": 1}
            await asyncio.sleep(0.001)

    broadcast = Broadcast(endless, lambda: None)
    with pytest.raises(Interrupted):
        async for _ in broadcast.listen():
            broadcast.stop()


async def test_trop_de_recherches(make, monkeypatch):  # noqa: F811
    from backend.app import pipeline

    monkeypatch.setattr(pipeline, "MAX_SEARCHES", 0)
    finder, _ = make()
    with pytest.raises(pipeline.TooBusy):
        await run(finder)


async def test_arret_avant_le_premier_pas():
    from backend.app.broadcast import Interrupted

    async def never():
        yield {"n": 1}

    broadcast = Broadcast(never, lambda: None)
    broadcast.stop()
    with pytest.raises(Interrupted):
        await asyncio.wait_for(anext(broadcast.listen()), 1)


def test_karaokes_seuls_menent_a_l_original(client, monkeypatch):
    asked = []

    async def search(query, limit, direct=False):
        asked.append(query)
        original = {"id": 1, "title": "Lemon", "artist": "Kenshi Yonezu", "album": "", "cover": "", "duration": 255}
        copy = original | {"id": 2, "title": "Lemon -3KEY(karaoke) [Originally Performed By Kenshi Yonezu]", "artist": "Karaoke Manekineko"}
        return [original] if "Kenshi" in query else [copy]

    monkeypatch.setattr(main.app.state.finder.deezer, "search", search)
    tracks = client.get("/api/search", params={"q": "米津玄師 Lemon"}).json()["tracks"]
    assert [t["id"] for t in tracks] == [1, 2] and asked[1] == "Kenshi Yonezu Lemon"


def test_services_de_plusieurs_titres(client):
    found = client.get("/api/services?track_id=1&track_id=1&track_id=999999999").json()
    assert set(found) == {"1", "999999999"} and set(found["1"]) == {"spotify", "deezer", "identified"}
    assert found["999999999"] == {"spotify": None, "deezer": None, "identified": True}
    for bad in ("", "?track_id=0", "?track_id=abc", "?" + "&".join(f"track_id={i}" for i in range(1, 14))):
        assert client.get(f"/api/services{bad}").status_code == 422, bad


def test_services_limites_par_visiteur(client, monkeypatch):
    monkeypatch.setattr(main, "LOOKUPS", main.Throttle(3))
    assert client.get("/api/services?track_id=1&track_id=2").status_code == 200
    assert client.get("/api/services?track_id=3&track_id=4").status_code == 429
