"""Recherche complète avec un faux internet : aucune requête réelle."""

import json

import httpx
import numpy as np
import pytest

from backend.app import http as http_module
from backend.app import pipeline
from backend.app.cache import Cache
from backend.app.http import Http, SourceError
from backend.app.pipeline import Finder, TrackNotFound
from backend.app.text import norm


def deezer_track(i, artist, title, preview=True):
    return {
        "id": i, "title": title, "title_short": title, "isrc": f"ISRC{i:08d}", "duration": 200, "rank": 1000,
        "preview": f"https://cdnt-preview.dzcdn.net/{i}.mp3" if preview else "", "link": f"https://www.deezer.com/track/{i}",
        "artist": {"id": i * 10, "name": artist}, "album": {"title": "Album", "cover_medium": "https://img.test/x.jpg"},
    }


SOURCE = deezer_track(1, "Source", "Chanson Source")
OTHERS = [deezer_track(i, f"Artiste {i}", f"Morceau {i}") for i in range(2, 9)]
COVER = deezer_track(20, "Karaoke Hits Band", "Chanson Source (Karaoke)")
TRACKS = {t["id"]: t for t in [SOURCE, *OTHERS, COVER]}


class FakeInternet:
    def __init__(self, down=(), quota_errors=0, catalogue=()):
        self.down, self.quota_errors, self.calls, self.catalogue = set(down), quota_errors, [], catalogue

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        self.calls.append(f"{host}{path}")
        if any(name in host for name in self.down):
            return httpx.Response(503)
        if host == "api.deezer.com":
            return self.deezer(path, request.url.params)
        if host == "api.reccobeats.com":
            rows = [
                {
                    "isrc": isrc, "href": "https://open.spotify.com/track/x", "tempo": 120 + int(isrc[-2:]), "key": 9,
                    "mode": 0, "energy": 0.7, "danceability": 0.6, "valence": 0.5, "acousticness": 0.1,
                    "instrumentalness": 0.0, "speechiness": 0.05, "liveness": 0.1, "loudness": -6,
                }
                for isrc in request.url.params["ids"].split(",") if isrc.startswith("ISRC")
            ]
            return httpx.Response(200, json={"content": rows})
        if host == "labs.api.listenbrainz.org":
            return self.listenbrainz(path, json.loads(request.content))
        if host == "ws.audioscrobbler.com":
            method = request.url.params["method"]
            if method == "track.getSimilar":
                return httpx.Response(200, json={"similartracks": {"track": [
                    {"name": "Morceau 3", "match": 1.0, "artist": {"name": "Artiste 3"}},
                ]}})
            return httpx.Response(200, json={"toptags": {"tag": [{"name": "Dream Pop", "count": 100}]}})
        if host == "cdnt-preview.dzcdn.net":
            return httpx.Response(200, content=path.encode())
        return httpx.Response(404)

    def deezer(self, path, params):
        if self.quota_errors:
            self.quota_errors -= 1
            return httpx.Response(200, json={"error": {"code": 4, "message": "Quota limit exceeded"}})
        parts = path.strip("/").split("/")
        if parts[0] == "track":
            track = TRACKS.get(int(parts[1])) if parts[1].isdigit() else next(
                (t for t in TRACKS.values() if f"isrc:{t['isrc']}" == parts[1]), None)
            return httpx.Response(200, json=track or {"error": {"code": 800, "message": "no data"}})
        if path == "/search/playlist":
            return httpx.Response(200, json={"data": [{"id": n, "title": "P", "nb_tracks": 20} for n in (71, 72)]})
        if parts[0] == "playlist":
            return httpx.Response(200, json={"data": [SOURCE, COVER, *OTHERS[:5]]})
        if parts[0] == "artist":
            return httpx.Response(200, json={"data": [] if parts[2] == "related" else OTHERS[3:]})
        words = set(norm(params["q"]).split())
        return httpx.Response(200, json={"data": [t for t in self.catalogue if set(norm(t["title"]).split()) <= words]})

    def listenbrainz(self, path, rows):
        if "similar-recordings" in path:
            return httpx.Response(200, json=[
                {"recording_mbid": "m2", "recording_name": "Morceau 2", "artist_credit_name": "Artiste 2", "score": 100}])
        if "recording-search" in path:
            return httpx.Response(200, json=[
                {"recording_mbid": "m1", "recording_name": "Chanson Source", "artist_credit_name": "Source"}])
        if "acr-lookup" in path:
            return httpx.Response(200, json=[
                {"index": i, "recording_mbid": "m" + r["recording_name"].split()[-1]} for i, r in enumerate(rows)])
        if "bulk-tag-lookup" in path:
            return httpx.Response(200, json=[
                {"recording_mbid": r["recording_mbid"], "tag": tag, "tag_count": 5, "source": "recording"}
                for r in rows for tag in ("shoegaze", "rock", "noise pop")])
        return httpx.Response(200, json=[])


class FakePool:
    def __init__(self):
        self.count = 0

    def start(self):
        pass

    async def analyze(self, data):
        self.count += 1
        if data == b"/5.mp3":
            return {"error": "extrait corrompu"}
        rng = np.random.default_rng(len(data))
        return {
            "tempo": 121.0, "key": 9, "mode": 0, "key_clarity": 0.6, "brightness": 1.0, "percussiveness": 1.0,
            "dynamics": 0.2, "descriptors": rng.normal(size=42).tolist(), "embedding": rng.normal(size=1280).tolist(),
            "styles": [[0, 0.5]],
        }


@pytest.fixture
def make(monkeypatch):
    async def no_sleep(*_):
        return None

    monkeypatch.setattr(http_module.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(http_module.RateLimiter, "wait", no_sleep)  # testé à part, dans test_http.py

    def build(key="", audio=True, **options):
        internet = FakeInternet(**options)
        monkeypatch.setattr(pipeline, "LASTFM_API_KEY", key)
        monkeypatch.setattr(pipeline, "YOUTUBE_RADIOS", False)  # testées à part, dans test_radios.py
        monkeypatch.setattr(pipeline, "AUDIO_ANALYSIS", audio)
        return Finder(Http(httpx.MockTransport(internet)), Cache(":memory:"), FakePool()), internet

    return build


async def run(finder, track_id=1, **kwargs):
    return [e async for e in finder.similar(track_id, **kwargs)]


def final(events):
    tracks = {}
    for e in events:
        if e["type"] == "results":
            tracks = {t["id"]: t for t in e["tracks"]}
        if e["type"] == "update":
            tracks |= {t["id"]: t for t in e["tracks"]}
    return tracks


async def test_recherche_complete(make):
    finder, _ = make()
    events = await run(finder)
    tracks = final(events)
    assert set(tracks) == {t["id"] for t in OTHERS}, "ni la source, ni le karaoké"
    assert events[-1]["type"] == "done" and events[-1]["warnings"] == []
    assert tracks[2]["criteria"]["culture"]["score"] > tracks[8]["criteria"]["culture"]["score"]
    assert all(0 <= t["score"] <= 1 for t in tracks.values())
    assert not tracks[5]["analysed"] and tracks[5]["criteria"]["texture"]["confidence"] == 0
    assert tracks[4]["analysed"] and tracks[4]["criteria"]["texture"]["confidence"] == 1
    json.dumps(events)  # tout est sérialisable


async def test_homonymes_de_playlist_ecartes(make, monkeypatch):
    homonym = deezer_track(30, "Autre Artiste", "Dreams")
    renamed = SOURCE | {"title": "Dreams", "title_short": "Dreams"}
    monkeypatch.setitem(TRACKS, 1, renamed)
    monkeypatch.setitem(TRACKS, 30, homonym)
    monkeypatch.setattr(f"{__name__}.SOURCE", renamed)
    monkeypatch.setattr(f"{__name__}.OTHERS", [homonym, *OTHERS])
    finder, _ = make()
    tracks = final(await run(finder))
    assert 30 not in tracks and 3 in tracks


async def test_second_appel_depuis_le_cache(make):
    finder, internet = make()
    first = final(await run(finder))
    calls, analysed = len(internet.calls), finder.pool.count
    events = await run(finder)
    assert events[-1]["cached"] and final(events) == first
    assert (len(internet.calls), finder.pool.count) == (calls, analysed)


@pytest.mark.parametrize("down, name", [
    ("listenbrainz", "ListenBrainz"), ("reccobeats", "ReccoBeats"),
])
async def test_une_source_en_panne_n_arrete_rien(make, down, name):
    finder, _ = make(down=[down])
    events = await run(finder)
    assert len(final(events)) == len(OTHERS)
    assert any(name in w for w in events[-1]["warnings"])


async def test_extraits_indisponibles(make):
    finder, _ = make(down=["dzcdn"])
    events = await run(finder)
    assert len(final(events)) == len(OTHERS)
    assert any("texture" in w for w in events[-1]["warnings"])


async def test_deezer_en_panne(make):
    finder, _ = make(down=["deezer"])
    with pytest.raises(SourceError):
        await run(finder)


async def test_quota_deezer_reessaye(make):
    finder, _ = make(quota_errors=2)
    assert len(final(await run(finder))) == len(OTHERS)


async def test_titre_inconnu(make):
    finder, _ = make()
    with pytest.raises(TrackNotFound):
        await run(finder, 999)


async def test_lastfm_enrichit_les_tags(make):
    finder, internet = make(key="cle-de-test")
    tracks = final(await run(finder))
    assert "dream pop" in tracks[3]["tags"]
    assert any("audioscrobbler" in c for c in internet.calls)


async def test_sans_cle_lastfm_aucun_appel(make):
    finder, internet = make()
    await run(finder)
    assert not any("audioscrobbler" in c for c in internet.calls)


async def test_interruption_en_cours_de_route(make):
    finder, _ = make()
    stream = finder.similar(1)
    async for event in stream:
        if event["type"] == "results":
            break
    await stream.aclose()
    assert len(final(await run(finder))) == len(OTHERS)


async def test_cache_calcul_unique_et_erreurs_non_gardees():
    import asyncio

    cache, count = Cache(":memory:"), 0

    async def slow():
        nonlocal count
        count += 1
        await asyncio.sleep(0.01)
        return {"n": count}

    assert await asyncio.gather(*(cache.remember("t", "k", 60, slow) for _ in range(5))) == [{"n": 1}] * 5

    async def broken():
        raise SourceError("test", "panne")

    with pytest.raises(SourceError):
        await cache.remember("t", "autre", 60, broken)
    assert await cache.remember("t", "autre", 60, slow) == {"n": 2}
    cache.set("t", "vieux", 1, ttl=-1)
    assert "vieux" not in cache.get_many("t", ["vieux"])


def test_versions_reperees_a_l_oreille():
    rng = np.random.default_rng(3)

    def candidate(title, key, base):
        c = pipeline.Candidate("X", title, deezer={"duration": 213}, recco={"tempo": 166.0, "key": key, "mode": 1})
        c.audio = {"descriptors": base[:42].tolist(), "embedding": base.tolist(), "tempo": 166.0, "key": 1, "mode": 1}
        c.profile.texture = pipeline.calibration.load().texture_vectors(c.audio)
        return c

    base, unrelated = rng.normal(size=1280), rng.normal(size=1280)
    source = candidate("Original", 1, base)
    same_band = candidate("Autre langue", 5, base + rng.normal(size=1280) * 0.02)
    assert pipeline._without_versions(source, [same_band, candidate("Autre", 5, unrelated)])[0].title == "Autre"


async def test_abandon_sans_effet_sur_les_autres():
    """Celui qui a lancé un calcul partagé s'en va : les autres le reçoivent quand même."""
    import asyncio

    cache, release = Cache(":memory:"), asyncio.Event()

    async def slow():
        await release.wait()
        return "ok"

    first = asyncio.create_task(cache.remember("t", "k", 60, slow))
    second = asyncio.create_task(cache.remember("t", "k", 60, slow))
    await asyncio.sleep(0)
    first.cancel()
    await asyncio.sleep(0)
    release.set()
    assert await second == "ok"
    with pytest.raises(asyncio.CancelledError):
        await first


async def test_panne_partielle_signalee_puis_reparee(make):
    finder, internet = make()
    real = internet.deezer

    def flaky(path, params):
        return httpx.Response(503) if path in ("/playlist/72/tracks", "/artist/10/radio") else real(path, params)

    internet.deezer = flaky
    events = await run(finder)
    assert any("Deezer" in w for w in events[-1]["warnings"])
    again = await run(finder)
    assert again[-1]["cached"] and again[-1]["warnings"] == events[-1]["warnings"], "l'avertissement reste visible"
    internet.deezer = real
    assert (await run(finder, refresh=True))[-1]["warnings"] == []


async def test_extrait_de_la_source_absent_signale(make, monkeypatch):
    finder, internet = make()
    real = FakeInternet.__call__

    def without_source(self, request):
        return httpx.Response(404) if request.url.path == "/1.mp3" else real(self, request)

    monkeypatch.setattr(FakeInternet, "__call__", without_source)
    events = await run(finder)
    assert any("titre de départ" in w for w in events[-1]["warnings"])


async def test_relance_reinterroge_les_sources(make):
    finder, internet = make()
    await run(finder)
    before = len(internet.calls)
    await run(finder, refresh=True)
    assert any("similar-recordings" in c for c in internet.calls[before:])


async def test_l_isrc_trouve_ailleurs_est_garde(make, monkeypatch):
    """« Partir de ce titre » doit retrouver l'ISRC, même si la liste Deezer l'omettait."""
    bare = [t | {"isrc": None} for t in OTHERS]
    monkeypatch.setattr(f"{__name__}.OTHERS", bare)
    finder, _ = make()
    await run(finder)
    assert (await finder.deezer.track(4))["isrc"] == "ISRC00000004"


@pytest.mark.parametrize("content", [None, "texte", [1, 2]])
async def test_reponse_de_forme_inattendue(make, monkeypatch, content):
    real = FakeInternet.__call__

    def strange(self, request):
        if request.url.host == "api.reccobeats.com":
            return httpx.Response(200, json={"content": content} if content != [1, 2] else content)
        return real(self, request)

    monkeypatch.setattr(FakeInternet, "__call__", strange)
    finder, _ = make()
    events = await run(finder)
    assert len(final(events)) == len(OTHERS)
    assert any("ReccoBeats" in w for w in events[-1]["warnings"])


async def test_lastfm_avec_un_seul_element(make, monkeypatch):
    real = FakeInternet.__call__

    def single(self, request):
        if request.url.host == "ws.audioscrobbler.com":
            if request.url.params["method"] == "track.getSimilar":
                track = {"name": "Morceau 3", "match": "1", "artist": {"name": "Artiste 3"}}
                return httpx.Response(200, json={"similartracks": {"track": track}})
            return httpx.Response(200, json={"toptags": {"tag": {"name": "Dream Pop", "count": 100}}})
        return real(self, request)

    monkeypatch.setattr(FakeInternet, "__call__", single)
    finder, _ = make(key="cle-de-test")
    events = await run(finder)
    assert events[-1]["warnings"] == [] and "dream pop" in final(events)[3]["tags"]


def test_versions_traduites_reperees():
    def candidate(artist, title, duration, tempo, key=4):
        return pipeline.Candidate(
            artist, title, deezer={"duration": duration}, recco={"tempo": tempo, "key": key, "mode": 0}
        )

    source = candidate("YOASOBI", "アイドル", 213, 166.0)
    english, cover = candidate("YOASOBI", "Idol", 213, 166.01), candidate("Akano", "Idol (French)", 214, 166.0)
    chance = candidate("Nina Simone", "Feeling Good", 213, 166.0)  # mêmes chiffres, autre chanson
    monster_a, monster_b = candidate("YOASOBI", "怪物", 206, 170.0), candidate("YOASOBI", "Monster", 206, 170.0)
    other = candidate("Ado", "うっせぇわ", 204, 178.0)
    short_cover = candidate("Sati Akura", "IDOL", 90, 166.02, key=9)
    kept = pipeline._without_versions(source, [english, cover, monster_a, monster_b, short_cover, chance, other])
    assert kept == [monster_a, chance, other]


def test_cache_abime_mis_de_cote(tmp_path):
    path = tmp_path / "cache.sqlite"
    path.write_bytes(b"pas une base" * 500)
    cache = Cache(path)
    cache.set("t", "k", 1, 60)
    assert cache.get("t", "k") == 1
    assert len(list(tmp_path.glob("*.abime-*"))) == 1
    with cache._db:
        cache._db.execute("UPDATE entries SET value = x'00'")
    assert "k" not in cache.get_many("t", ["k"])


async def test_quelques_extraits_en_panne_raccourcissent_le_cache(make, monkeypatch):
    real, kept = FakeInternet.__call__, {}

    def flaky(self, request):
        return httpx.Response(404) if request.url.path in ("/3.mp3", "/4.mp3") else real(self, request)

    monkeypatch.setattr(FakeInternet, "__call__", flaky)
    finder, _ = make()
    original = finder.cache.set
    monkeypatch.setattr(finder.cache, "set", lambda ns, key, value, ttl: (kept.setdefault(ns, ttl), original(ns, key, value, ttl)))
    assert (await run(finder))[-1]["warnings"] == []
    assert kept["results"] == 3600


def test_cache_verrouille_jamais_ecarte(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "cache.sqlite"
    Cache(path).set("t", "k", 1, 60)
    real, attempts = Cache._open, []

    def locked(target):
        attempts.append(target)
        if target == path:
            error = sqlite3.OperationalError("database is locked")
            error.sqlite_errorcode = sqlite3.SQLITE_BUSY
            raise error
        return real(target)

    monkeypatch.setattr(Cache, "_open", staticmethod(locked))
    Cache(path).set("t", "autre", 2, 60)  # fonctionne en mémoire
    monkeypatch.undo()
    assert Cache(path).get("t", "k") == 1 and not list(tmp_path.glob("*.abime-*"))


async def test_plusieurs_titres_de_depart(make):
    finder, _ = make()
    events = [e async for e in finder.similar(1, 2)]
    source = [e for e in events if e["type"] == "source"][-1]
    assert [t["id"] for t in source["tracks"]] == [1, 2]
    tracks = final(events)
    assert 1 not in tracks and 2 not in tracks and tracks
    assert any("avec «" in c["text"] for t in tracks.values() for c in t["criteria"].values())
    again = [e async for e in finder.similar(1, 2)]
    assert again[-1]["cached"] and final(again) == tracks


async def test_un_des_titres_de_depart_inconnu(make):
    finder, _ = make()
    with pytest.raises(TrackNotFound, match="Un des titres"):
        [e async for e in finder.similar(1, 999)]


async def test_premiers_titres_sans_attendre_les_mesures(make):
    finder, _ = make()
    events = await run(finder)
    first = next(e for e in events if e["type"] == "results")
    assert first["unmeasured"] and first["tracks"]
    assert not any(e.get("unmeasured") for e in events[events.index(first) + 1:])
    assert events[1]["type"] == "source", "le titre de départ s'affiche avant ses mesures"


async def test_recherche_approfondie(make, monkeypatch):
    monkeypatch.setattr(pipeline, "SHORTLIST_SIZE", 3)
    finder, _ = make()
    short, deep = final(await run(finder)), final(await run(finder, depth=2))
    assert len(short) == 3 < len(deep)
    assert (await run(finder))[-1]["stats"]["more"]


async def test_sans_ecoute_des_extraits(make):
    finder, internet = make(audio=False)
    events = await run(finder)
    tracks = final(events)
    assert len(tracks) == len(OTHERS) and events[-1]["warnings"] == [] and events[-1]["stats"]["analysed"] == 0
    assert all(t["criteria"]["texture"]["confidence"] == 0 and t["score"] > 0 for t in tracks.values())
    assert finder.pool.count == 0 and not any("dzcdn" in c for c in internet.calls)
    assert not any(e["listening"] for e in events if e["type"] == "source")


async def test_chaque_extrait_ecoute_une_seule_fois(make):
    finder, _ = make()
    await run(finder)
    assert finder.pool.count == len(OTHERS) + 1  # avec le titre de départ, malgré l'écoute anticipée
