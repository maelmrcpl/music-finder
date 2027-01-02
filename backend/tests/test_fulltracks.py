"""Écoute intégrale : recherche des vidéos, contrôles, relais entre sources et article de l'artiste."""


import asyncio
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import fulltracks, main
from backend.app.accounts import Store
from backend.app.cache import Cache
from backend.app.fulltracks import FullTracks
from backend.app.http import Http, SourceError
from backend.app.sources.deezer import Deezer
from backend.app.sources.listenbrainz import ListenBrainz
from backend.app.sources.musicbrainz import MusicBrainz
from backend.app.sources.radios import Radios
from backend.app.sources.reccobeats import ReccoBeats
from backend.app.sources.spotify import SpotifyCatalog
from backend.app.sources.wikipedia import sections
from backend.tests.test_pipeline import make  # noqa: F401

OFFICIAL, BLOCKED, LIVE, FOUND = "officielle1", "interdite_1", "en-concert1", "recherchee1"
VIDEOS = {
    OFFICIAL: "Groupe - Chanson (Official Video)", LIVE: "Groupe - Chanson (Live at Wembley)",
    FOUND: "Groupe - Chanson (Audio)",
}


def track(title="Chanson", isrc="FRAAA0000001"):
    return {
        "id": 7, "title": title, "title_short": title, "isrc": isrc, "duration": 200, "rank": 5,
        "preview": "", "link": "", "artist": {"id": 70, "name": "Groupe"}, "album": {},
    }


class Web:
    """Faux internet : chaque source peut être vidée ou mise en panne."""

    def __init__(self, wikidata=(), musicbrainz=(), search=(), down=(), title="Chanson", quota=False):
        self.wikidata, self.musicbrainz, self.found = wikidata, musicbrainz, search
        self.down, self.title, self.quota, self.calls = down, title, quota, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host, params = request.url.host, request.url.params
        self.calls.append(host)
        if host in self.down:
            return httpx.Response(503)
        if host == "api.deezer.com":
            known = request.url.path == "/track/7"
            return httpx.Response(200, json=track(self.title) if known else {"error": {"code": 800}})
        if host == "query.wikidata.org":
            rows = [{"d": {"value": "70"}, "v": {"value": v}, "l": {"value": label}} for label, v in self.wikidata]
            return httpx.Response(200, json={"results": {"bindings": rows}})
        if host == "musicbrainz.org":
            relations = [{"url": {"resource": u}} for u in self.musicbrainz]
            return httpx.Response(200, json={"recordings": [{"id": "m", "relations": relations}]})
        if host == "www.youtube.com":
            video = params["url"].split("v=")[1]
            if video not in VIDEOS:
                return httpx.Response(401 if video == BLOCKED else 404)
            return httpx.Response(200, json={"title": VIDEOS[video], "author_name": "Groupe"})
        if host == "www.googleapis.com":
            assert request.headers["x-goog-api-key"] == "cle" and "key" not in params
            if self.quota:
                return httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})
            items = [{"id": {"videoId": v}, "snippet": {"title": t, "channelTitle": "Groupe"}} for v, t in self.found]
            return httpx.Response(200, json={"items": items})
        if host == "api.reccobeats.com":
            return httpx.Response(200, json={"content": [{"href": "https://open.spotify.com/track/" + "a" * 22}]})
        return httpx.Response(404)


@pytest.fixture
def build(monkeypatch):
    async def no_wait(*_):
        return None

    monkeypatch.setattr("backend.app.http.RateLimiter.wait", no_wait)
    monkeypatch.setattr("backend.app.http.asyncio.sleep", no_wait)

    def make_full(key="", store=None, **options):
        web = Web(**options)
        http, cache = Http(httpx.MockTransport(web)), Cache(":memory:")
        full = FullTracks(
            http, cache, Deezer(http, cache), ReccoBeats(http, cache), MusicBrainz(http, cache), youtube_key=key, store=store
        )
        return full, web

    return make_full


async def test_video_officielle_trouvee_et_gardee(build):
    full, web = build(wikidata=[("Chanson", OFFICIAL)])
    expected = {"youtube": [OFFICIAL], "spotify": "a" * 22, "deezer": 7, "complete": True, "identified": True}
    assert await full.find(7) == expected
    assert "musicbrainz.org" not in web.calls, "inutile de chercher plus loin"
    before = len(web.calls)
    assert await full.find(7) == expected and len(web.calls) == before


async def test_video_non_integrable_ecartee_puis_relais(build):
    full, _ = build(wikidata=[("Chanson", BLOCKED)], musicbrainz=["https://open.spotify.com/x", f"https://youtu.be/{OFFICIAL}"])
    assert (await full.find(7))["youtube"] == [OFFICIAL]


async def test_concert_jamais_pris_pour_l_original(build):
    full, _ = build(wikidata=[("Chanson (live)", LIVE), ("Chanson", LIVE)])
    assert (await full.find(7))["youtube"] == []


async def test_version_live_sans_la_video_de_l_original(build):
    full, _ = build(wikidata=[("Chanson", OFFICIAL)], title="Chanson (Live)")
    assert (await full.find(7))["youtube"] == []


async def test_recherche_youtube_seulement_avec_une_cle(build):
    found = [("autre_titre", "Groupe - Tout autre chose"), (FOUND, VIDEOS[FOUND])]
    full, web = build(search=found)
    assert (await full.find(7))["youtube"] == [] and "www.googleapis.com" not in web.calls
    full, _ = build(key="cle", search=found)
    assert (await full.find(7))["youtube"] == [FOUND]


async def test_quota_epuise_mis_en_pause(build):
    full, web = build(key="cle", quota=True)
    assert (await full.find(7))["youtube"] == []
    full.cache.set("full_videos", "1|7", None, -1)
    await full.find(7)
    assert web.calls.count("www.googleapis.com") == 1


async def test_panne_gardee_moins_longtemps_qu_une_absence(build):
    async def seconds(**options):
        full, _ = build(**options)
        kept = []
        original = full.cache.set
        full.cache.set = lambda ns, k, v, ttl: (kept.append(ttl) if ns == "full_videos" else None, original(ns, k, v, ttl))
        assert (await full.find(7))["youtube"] == []
        return kept[-1]

    assert await seconds(down=["musicbrainz.org"]) == fulltracks.OUTAGE < await seconds()


async def test_recherche_trop_lente_menee_a_terme(build, monkeypatch):
    """On répond sans vidéo, mais la recherche déjà payée n'est pas perdue."""
    full, web = build(key="cle", search=[(FOUND, VIDEOS[FOUND])])
    monkeypatch.setattr(fulltracks, "PATIENCE", 0.01)
    release, real = asyncio.Event(), full._from_youtube

    async def slow(track, who):
        await release.wait()
        return await real(track, who)

    monkeypatch.setattr(full, "_from_youtube", slow)
    first = await full.find(7)
    assert first["youtube"] == [] and not first["complete"]
    release.set()
    await asyncio.gather(*full._warming)
    assert (await full.find(7))["youtube"] == [FOUND]
    assert web.calls.count("www.googleapis.com") == 1


async def test_une_seule_recherche_pour_des_demandes_simultanees(build):
    full, web = build(key="cle", search=[(FOUND, VIDEOS[FOUND])])
    found = await asyncio.gather(*(full.find(7) for _ in range(5)))
    assert all(f["youtube"] == [FOUND] for f in found) and web.calls.count("www.googleapis.com") == 1


async def test_absence_partagee_entre_instances(build, tmp_path):
    store = Store(str(tmp_path / "comptes.sqlite"))
    full, _ = build(key="cle", store=store)
    assert (await full.find(7))["youtube"] == []
    await asyncio.gather(*full._warming)
    other, web = build(key="cle", store=store)
    assert (await other.find(7))["youtube"] == [] and "www.googleapis.com" not in web.calls
    store.close()


async def test_part_de_recherches_par_visiteur(build, monkeypatch):
    monkeypatch.setattr(fulltracks, "SHARE", 1)
    full, web = build(key="cle")
    full._searches[int(time.time() // 86_400), "a"] = 1  # part déjà utilisée
    assert not (await full.find(7, "a"))["complete"] and "www.googleapis.com" not in web.calls
    web.found = [(FOUND, VIDEOS[FOUND])]
    assert (await full.find(7, "b"))["youtube"] == [FOUND], "le refus fait à l'un ne prive pas les autres"


async def test_verification_en_panne_ne_perd_pas_les_autres_videos(build, monkeypatch):
    full, _ = build(wikidata=[("Chanson", BLOCKED), ("Chanson", OFFICIAL)])
    real = full.video

    async def flaky(video):
        if video == BLOCKED:
            raise SourceError("youtube", "panne")
        return await real(video)

    monkeypatch.setattr(full, "video", flaky)
    assert (await full.find(7))["youtube"] == [OFFICIAL]


async def test_resultats_partages_par_la_base(build, tmp_path):
    store = Store(str(tmp_path / "comptes.sqlite"))
    full, _ = build(wikidata=[("Chanson", OFFICIAL)], store=store)
    await full.find(7)
    await asyncio.gather(*full._warming)
    other, web = build(store=store)  # autre instance, cache vide
    assert (await other.find(7))["youtube"] == [OFFICIAL] and "query.wikidata.org" not in web.calls
    await asyncio.gather(*other._warming)
    store.keep("vieux", 1, -1)
    assert store.recall("vieux") is None
    store.close()


async def test_video_venue_des_radios_jamais_cherchee(build):
    full, web = build()
    assert (await full.find(7))["youtube"] == []
    full.learn({7: OFFICIAL})
    before = len(web.calls)
    assert (await full.find(7))["youtube"] == [OFFICIAL], "l'absence notée avant ne compte plus"
    assert set(web.calls[before:]) == {"www.youtube.com"} and await full.known_videos(7) == [OFFICIAL]


async def test_video_des_radios_non_integrable_relayee(build):
    full, _ = build(wikidata=[("Chanson", OFFICIAL)])
    full.learn({7: BLOCKED})
    assert (await full.find(7))["youtube"] == [OFFICIAL]


async def test_video_cherchee_sur_youtube_music(build):
    full, web = build()
    full.radios = Radios(full.http, full.cache)
    full.radios._search = lambda _: [{"videoId": OFFICIAL, "title": "Chanson", "artists": [{"name": "Groupe"}], "duration": "3:20"}]
    assert (await full.find(7))["youtube"] == [OFFICIAL] and "query.wikidata.org" not in web.calls


async def test_ailleurs_sans_chercher_de_video(build):
    full, web = build()
    assert await full.elsewhere(7) == {"spotify": "a" * 22, "deezer": 7, "identified": True}
    assert "www.youtube.com" not in web.calls and "query.wikidata.org" not in web.calls
    assert await full.elsewhere(999) == {"spotify": None, "deezer": None, "identified": True}


async def test_correspondance_spotify_en_panne(build):
    full, web = build(wikidata=[("Chanson", OFFICIAL)], down=("api.reccobeats.com",))
    assert await full.elsewhere(7) == {"spotify": None, "deezer": 7, "identified": False}, "une panne n'est pas une absence"
    asked = web.calls.count("api.reccobeats.com")
    found = await full.find(7)
    assert found["youtube"] == [OFFICIAL] and found["complete"] and not found["identified"]
    assert web.calls.count("api.reccobeats.com") == asked, "en panne il y a un instant : on ne fait pas attendre pour elle"
    web.down, full._unmatched_until = (), 0.0
    assert (await full.elsewhere(7))["identified"]
    full._unmatched_until = time.time() + 20
    assert (await full.elsewhere(7))["identified"], "déjà connue : la panne n'y change rien"


async def test_titre_inconnu(build):
    full, _ = build()
    assert await full.find(999) is None


# ------------------------------------------------------------------- article

ARTICLE = """Groupe est un groupe.
== Histoire ==
=== Débuts ===
Premier.
Second.
== Discographie ==
=== Albums ===
1994 : Album
== Style ==
Texte.
== Notes et références ==
Rien
== Vide =="""


def test_article_decoupe_sans_annexes():
    assert [(s["title"], s["level"], len(s["paragraphs"])) for s in sections(ARTICLE)] == [
        ("", 1, 1), ("Histoire", 2, 0), ("Débuts", 3, 2), ("Style", 2, 1),
    ]


# ---------------------------------------------------------------------- API


def test_api(make, monkeypatch):  # noqa: F811
    finder, _ = make()
    main.app.state.finder = finder
    client = TestClient(main.app, base_url="http://localhost")
    monkeypatch.setattr(finder.http, "client", httpx.AsyncClient(transport=httpx.MockTransport(Web(wikidata=[("Chanson", OFFICIAL)]))))
    assert client.get("/api/full/7").json()["youtube"] == [OFFICIAL]
    assert client.get("/api/full/999").status_code == 404
    assert client.get("/api/full/abc").status_code == 422
    good = client.get("/api/video", params={"url": f"https://www.youtube.com/watch?v={OFFICIAL}"})
    assert good.json() == {"id": OFFICIAL, "title": VIDEOS[OFFICIAL], "channel": "Groupe"}
    assert client.get("/api/video", params={"url": f"https://youtu.be/{BLOCKED}"}).status_code == 404
    for wrong in ("https://exemple.fr/v", "https://www.deezer.com/track/7", "javascript:alert(1)", "http://127.0.0.1/"):
        assert client.get("/api/video", params={"url": wrong}).status_code == 422


def test_api_article(make, monkeypatch):  # noqa: F811
    finder, _ = make()
    main.app.state.finder = finder

    def web(request):
        if request.url.host == "query.wikidata.org":
            rows = [{"t": {"value": f"Groupe ({code})"}, "w": {"value": f"https://{code}.wikipedia.org/"}} for code in ("en", "fr")]
            return httpx.Response(200, json={"results": {"bindings": rows}})
        if request.url.host == "fr.wikipedia.org":
            return httpx.Response(200, json={"query": {"pages": [{"title": "Groupe (fr)", "extract": ARTICLE}]}})
        return Web()(request)

    monkeypatch.setattr(finder.http, "client", httpx.AsyncClient(transport=httpx.MockTransport(web)))
    body = TestClient(main.app, base_url="http://localhost").get("/api/artist/7").json()
    assert (body["title"], body["lang"], len(body["sections"])) == ("Groupe", "fr", 4)
    assert body["url"] == "https://fr.wikipedia.org/wiki/Groupe_%28fr%29"


def test_robot_ralenti(make, monkeypatch):  # noqa: F811
    from backend.app.security import Throttle

    main.app.state.finder, _ = make()
    monkeypatch.setattr(main, "LOOKUPS", Throttle(2))
    monkeypatch.setattr(main, "SEARCHES", Throttle(1))
    client = TestClient(main.app, base_url="http://localhost")
    codes = [client.get("/api/video", params={"url": "https://exemple.fr"}).status_code for _ in range(3)]
    assert codes == [422, 422, 429]
    assert "done" in client.get("/api/similar/stream?track_id=1").text
    assert "Trop de recherches" in client.get("/api/similar/stream?track_id=1").text


@pytest.mark.parametrize("address, expected", [
    ("2001:db8:1:2:3::4", "2001:db8:1:2::/64"), ("203.0.113.9", "203.0.113.9"), ("::ffff:203.0.113.9", "203.0.113.9"), ("testclient", "testclient"),
])
def test_visiteur_reconnu_par_son_reseau(address, expected):
    from starlette.requests import Request

    from backend.app.security import visitor

    assert visitor(Request({"type": "http", "headers": [], "client": (address, 1)})) == expected


async def test_videos_connues_sans_recherche_payante(build):
    full, web = build(key="cle", search=[(FOUND, VIDEOS[FOUND])])
    assert await full.known_videos(7) == [] and "www.googleapis.com" not in web.calls
    assert (await full.find(7))["youtube"] == [FOUND], "l'absence n'a pas été retenue"
    assert await full.known_videos(7) == [FOUND] and await full.known_videos(999) == []


async def test_musicbrainz_occupe_ne_coute_pas_de_recherche(build):
    full, web = build(key="cle")
    full._asking_musicbrainz = 2
    for _ in range(3):
        assert not (await full.find(7))["complete"]
    assert "www.googleapis.com" not in web.calls


def test_limite_selon_le_cout():
    from backend.app.security import Throttle

    limit = Throttle(10)
    assert limit.allows("a", 8) and not limit.allows("a", 8) and limit.allows("a", 2) and limit.allows("b", 8)


# ------------------------------------------------------- correspondance Spotify


def by_name(recco=(), names=(), catalogue=(), down=()):
    """Les trois sources de correspondance, et le journal des appels."""
    calls = []

    def web(request):
        host, path = request.url.host, request.url.path
        calls.append(host)
        if host in down:
            return httpx.Response(503)
        if host == "api.deezer.com":
            return httpx.Response(200, json=track())
        if host == "api.reccobeats.com":
            return httpx.Response(200, json={"content": [{"href": f"https://open.spotify.com/track/{i}"} for i in recco]})
        if host == "labs.api.listenbrainz.org":
            return httpx.Response(200, json=[{"spotify_track_ids": list(names)}])
        if host == "accounts.spotify.com":
            assert request.headers["authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "jeton", "expires_in": 3600})
        if host == "api.spotify.com":
            assert request.headers["authorization"] == "Bearer jeton" and path == "/v1/search"
            items = [{"uri": f"spotify:track:{i}", "name": "Chanson", "artists": [{"name": "Groupe"}]} for i in catalogue]
            return httpx.Response(200, json={"tracks": {"items": items}})
        return httpx.Response(404)

    def make_full(key=False):
        http, cache = Http(httpx.MockTransport(web)), Cache(":memory:")
        return FullTracks(
            http, cache, Deezer(http, cache), ReccoBeats(http, cache), MusicBrainz(http, cache),
            listenbrainz=ListenBrainz(http, cache), spotify=SpotifyCatalog(http, cache, "id", "secret") if key else None,
        )

    return make_full, calls


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def no_wait(*_):
        return None

    monkeypatch.setattr("backend.app.http.RateLimiter.wait", no_wait)


async def test_inconnu_de_reccobeats_retrouve_par_son_nom():
    make_full, calls = by_name(names=["b" * 22])
    full = make_full()
    for _ in range(2):
        assert await full.elsewhere(7) == {"spotify": "b" * 22, "deezer": 7, "identified": True}
    assert calls.count("labs.api.listenbrainz.org") == 1, "réponse gardée"


async def test_avec_la_cle_du_site_la_recherche_de_spotify_passe_avant():
    make_full, calls = by_name(names=["b" * 22], catalogue=["c" * 22])
    full = make_full(key=True)
    assert (await full.elsewhere(7))["spotify"] == "c" * 22
    assert "labs.api.listenbrainz.org" not in calls
    await full.spotify._access()
    assert calls.count("accounts.spotify.com") == 1, "un jeton sert jusqu'à son terme"


async def test_connu_de_reccobeats_rien_d_autre_n_est_demande():
    make_full, calls = by_name(recco=["a" * 22], names=["b" * 22])
    assert (await make_full().elsewhere(7))["spotify"] == "a" * 22
    assert "labs.api.listenbrainz.org" not in calls


async def test_recherche_par_nom_en_panne_ou_illisible(monkeypatch):
    monkeypatch.setattr("backend.app.http.asyncio.sleep", lambda *_: _nothing())
    make_full, _ = by_name(down=("labs.api.listenbrainz.org",))
    assert await make_full().elsewhere(7) == {"spotify": None, "deezer": 7, "identified": True}
    make_full, _ = by_name(names=["../../pas un titre"])
    assert (await make_full().elsewhere(7))["spotify"] is None
    make_full, _ = by_name(names=["b" * 22], down=("api.reccobeats.com",))
    assert await make_full().elsewhere(7) == {"spotify": "b" * 22, "deezer": 7, "identified": True}


async def _nothing():
    return None
