"""Connexion Google, sélection synchronisée et export en playlist, avec de faux services."""

import base64
import json
import time
from dataclasses import replace
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import http as http_module
from backend.app import main
from backend.app.accounts import Store
from backend.app.cache import Cache
from backend.app.http import Http
from backend.app.oauth import SERVICES, YOUTUBE_SCOPE
from backend.app.pipeline import Finder
from backend.tests.test_pipeline import FakePool

TRACKS = [
    {"id": 1, "title": "Teardrop", "artist": "Massive Attack", "isrc": "GB1"},
    {"id": 2, "title": "Glory Box", "artist": "Portishead", "isrc": "GB2"},
    {"id": 3, "title": "Introuvable", "artist": "Personne", "isrc": None},
]
SAVED = {
    "id": 1, "title": "Teardrop", "artist": "Massive Attack", "cover": "https://img.test/x.jpg", "album": "Mezzanine",
    "link": "https://www.deezer.com/track/1", "isrc": "GB1", "bpm": 77.0, "key": "La majeur", "camelot": "11B",
    "has_preview": True, "waveform": [1, 2], "loudness": -12.0,
}


def id_token(**claims):
    body = {"iss": "https://accounts.google.com", "aud": "id-google", "exp": time.time() + 60, "sub": "g1",
            "email": "a@exemple.fr", "name": "Alex", **claims}
    return "e30." + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=") + ".sig"


class Services:
    """Google, YouTube, Spotify et SoundCloud."""

    def __init__(self):
        self.calls, self.claims, self.fail = [], {}, {}
        self.scope = YOUTUBE_SCOPE

    def __call__(self, request):
        host, path = request.url.host, request.url.path
        self.calls.append(request)
        for fragment, response in self.fail.items():
            if fragment in path:
                return response
        params = request.url.params
        if path.endswith("/token"):
            return httpx.Response(200, json={
                "access_token": "jeton", "expires_in": 3600, "scope": self.scope, "id_token": id_token(**self.claims)})
        assert request.headers["authorization"] == ("OAuth jeton" if "soundcloud" in host else "Bearer jeton")
        body = json.loads(request.content) if request.content else {}
        if path == "/youtube/v3/search":
            rows = {
                "Massive Attack Teardrop": [
                    ("cover", "Teardrop (Massive Attack Cover)", "Quelqu’un"), ("v1", "Massive Attack - Teardrop", "Massive Attack")],
                "Portishead Glory Box": [("v2", "Glory Box", "Portishead - Topic")],
            }.get(params["q"], [("x", "Autre chose", "Autre")])
            return httpx.Response(200, json={"items": [
                {"id": {"videoId": i}, "snippet": {"title": t, "channelTitle": c}} for i, t, c in rows]})
        if path == "/youtube/v3/playlists":
            assert body["status"]["privacyStatus"] == "private"
            return httpx.Response(200, json={"id": "PL1"})
        if path == "/youtube/v3/playlistItems":
            return httpx.Response(200, json={})
        if path == "/v1/search":
            rows = {
                "isrc:GB1": [{"uri": "spotify:track:1", "name": "Teardrop", "artists": [{"name": "Massive Attack"}]}],
                'track:"Glory Box" artist:"Portishead"': [
                    {"uri": "spotify:track:live", "name": "Glory Box - Live", "artists": [{"name": "Portishead"}]},
                    {"uri": "spotify:track:2", "name": "Glory Box", "artists": [{"name": "Portishead"}]}],
            }.get(params["q"], [])
            return httpx.Response(200, json={"tracks": {"items": rows}})
        if path == "/v1/me/playlists":
            assert body["public"] is False
            return httpx.Response(201, json={"id": "P", "external_urls": {"spotify": "https://open.spotify.com/playlist/P"}})
        if path == "/v1/playlists/P/items":
            return httpx.Response(201, json={"snapshot_id": "s"})
        if path == "/tracks":
            return httpx.Response(200, json=[
                {"urn": "soundcloud:tracks:9", "title": "Teardrop (sped up)", "user": {"username": "Massive Attack"}},
                {"urn": "soundcloud:tracks:1", "title": "Teardrop", "isrc": "GB1", "user": {"username": "label"}},
            ] if "Teardrop" in params["q"] else [])
        if path == "/playlists":
            return httpx.Response(201, json={"permalink_url": "https://soundcloud.com/a/sets/x", "sent": body})
        raise AssertionError(f"appel imprévu : {host}{path}")

    def sent(self, path):
        return [json.loads(r.content) for r in self.calls if r.url.path == path and r.method == "POST"]


@pytest.fixture
def services(monkeypatch):
    async def no_wait(*_):
        return None

    monkeypatch.setattr(http_module.asyncio, "sleep", no_wait)
    monkeypatch.setattr(http_module.RateLimiter, "wait", no_wait)
    for name, service in list(SERVICES.items()):
        kind = "google" if name == "youtube" else name
        monkeypatch.setitem(SERVICES, name, replace(service, client_id=f"id-{kind}", client_secret="secret"))
    return Services()


@pytest.fixture
def browser(services, tmp_path):
    """Fabrique de navigateurs, chacun avec ses cookies, devant le même serveur."""
    main.app.state.finder = Finder(Http(httpx.MockTransport(services)), Cache(":memory:"), FakePool())
    main.app.state.store = Store(str(tmp_path / "accounts.sqlite"))
    yield lambda base="http://localhost:8000": TestClient(main.app, base_url=base, follow_redirects=False)
    main.app.state.store.close()
    main.app.state.store = None


def authorize(client, services, name="google", then="/?page=selection", **callback):
    """Parcours complet : départ, page du service, retour."""
    away = client.get(f"/api/connect/{name}", params={"then": then})
    assert away.status_code == 302
    asked = {k: v[0] for k, v in parse_qs(urlparse(away.headers["location"]).query).items()}
    services.claims = {"nonce": asked.get("nonce"), **services.claims}
    answer = {"code": "abc", "state": asked["state"], **callback}
    back = client.get(f"/api/connect/{name}/callback", params=answer, headers={"sec-fetch-site": "cross-site"})
    return asked, back


def run_export(client, name, tracks=TRACKS):
    response = client.post(f"/api/export/{name}", json={"name": "Ma liste", "tracks": tracks})
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


# ------------------------------------------------------------------- connexion


def test_connexion_puis_deconnexion(browser, services):
    client = browser()
    assert client.get("/api/me").json() == {"available": True, "user": None}
    asked, back = authorize(client, services)
    assert asked["redirect_uri"] == "http://localhost:8000/api/connect/google/callback"
    assert asked["code_challenge_method"] == "S256" and asked["scope"] == "openid email profile"
    assert back.headers["location"] == "/?page=selection&connexion=google"
    cookie = next(c for c in back.headers.get_list("set-cookie") if c.startswith("mf_session"))
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    user = client.get("/api/me").json()["user"]
    assert user["email"] == "a@exemple.fr" and user["name"] == "Alex" and "g1" not in user.values()

    stolen = client.cookies["mf_session"]
    client.post("/api/logout")
    assert client.get("/api/me").json()["user"] is None
    other = browser()
    other.cookies.set("mf_session", stolen)
    assert other.get("/api/me").json()["user"] is None  # la session est fermée sur le serveur aussi


def test_cookies_reserves_au_https_en_ligne(browser, services, monkeypatch):
    monkeypatch.setattr("starlette.middleware.trustedhost.TrustedHostMiddleware.__call__",
                        lambda self, *args: self.app(*args))
    client = browser("https://music-finder.exemple")
    asked, back = authorize(client, services)
    assert asked["redirect_uri"] == "https://music-finder.exemple/api/connect/google/callback"
    assert all("Secure" in c for c in back.headers.get_list("set-cookie") if c.startswith("mf_session"))


@pytest.mark.parametrize("claims", [
    {"aud": "autre-application"}, {"iss": "https://pirate.example"}, {"exp": 1}, {"nonce": "autre"},
])
def test_identite_falsifiee_refusee(browser, services, claims):
    client = browser()
    services.claims = claims
    _, back = authorize(client, services)
    assert back.headers["location"].endswith("probleme=echec") and "mf_session" not in client.cookies


def test_retour_sans_depart_refuse(browser, services):
    client = browser()
    _, back = authorize(client, services, state="invente")
    assert back.headers["location"] == "/?probleme=expire"
    # Une autorisation Spotify ne peut pas servir de connexion Google.
    away = client.get("/api/connect/spotify")
    state = parse_qs(urlparse(away.headers["location"]).query)["state"][0]
    back = client.get("/api/connect/google/callback", params={"code": "abc", "state": state})
    assert back.headers["location"] == "/?probleme=expire" and "mf_session" not in client.cookies
    assert not any(r.url.path.endswith("/token") for r in services.calls)


def test_autorisation_refusee_par_la_personne(browser, services):
    _, back = authorize(browser(), services, code="", error="access_denied")
    assert back.headers["location"] == "/?page=selection&probleme=refus"


@pytest.mark.parametrize("then", ["https://pirate.example", "//pirate.example", "/\\pirate.example", "/?x=\r\nSet-Cookie:a"])
def test_retour_vers_un_autre_site_impossible(browser, then):
    assert browser().get("/api/connect/google", params={"then": then}).status_code == 422


def test_spotify_revient_par_127_0_0_1(browser, services):
    client = browser()
    away = client.get("/api/connect/spotify")
    asked = {k: v[0] for k, v in parse_qs(urlparse(away.headers["location"]).query).items()}
    assert asked["redirect_uri"] == "http://127.0.0.1:8000/api/connect/spotify/callback"
    hop = browser("http://127.0.0.1:8000").get("/api/connect/spotify/callback", params={"code": "a", "state": asked["state"]})
    target = hop.headers["location"]
    assert target.startswith("http://localhost:8000/api/connect/spotify/callback?")
    assert client.get(target).headers["location"] == "/?connexion=spotify"


def test_sans_cle_rien_n_est_propose(browser, monkeypatch):
    for name, service in list(SERVICES.items()):
        monkeypatch.setitem(SERVICES, name, replace(service, client_id="", client_secret=""))
    client = browser()
    assert client.get("/api/me").json() == {"available": False, "user": None}
    assert client.get("/api/export").json() == {}
    assert client.get("/api/connect/google").status_code == 404


def test_sans_base_pas_de_compte_mais_l_export_reste(browser):
    client = browser()
    store, main.app.state.store = main.app.state.store, None
    assert client.get("/api/me").json()["available"] is False
    assert client.get("/api/connect/google").status_code == 404
    assert "spotify" in client.get("/api/export").json()
    main.app.state.store = store


# ------------------------------------------------------------------- sélection


def test_selection_partagee_entre_deux_appareils(browser, services):
    phone, laptop = browser(), browser()
    authorize(phone, services)
    services.claims = {}
    authorize(laptop, services)
    assert phone.get("/api/library").json() == {"version": 0, "selection": [], "recents": []}
    assert phone.put("/api/library", json={"version": 0, "selection": [SAVED], "recents": []}).json() == {"version": 1}
    # L'autre appareil part d'une version dépassée : il reçoit celle en place au lieu de l'écraser.
    late = laptop.put("/api/library", json={"version": 0, "selection": [], "recents": []})
    assert late.status_code == 409 and late.json() == {"version": 1, "selection": [SAVED], "recents": []}
    assert laptop.put("/api/library", json={"version": 1, "selection": [], "recents": []}).json() == {"version": 2}
    assert phone.get("/api/library").json()["selection"] == []


def test_chacun_sa_selection(browser, services):
    one, two = browser(), browser()
    authorize(one, services)
    services.claims = {"sub": "g2", "email": "b@exemple.fr"}
    authorize(two, services)
    one.put("/api/library", json={"version": 0, "selection": [SAVED], "recents": []})
    assert two.get("/api/library").json()["selection"] == []


PROFILE = {
    "id": "jeu", "name": "Jeu", "changed": 5, "deleted": False,
    "station": {
        "seeds": [{"id": 1, "title": "Un", "artist": "X", "cover": "", "duration": 200, "has_preview": True, "video": None, "near": "", "discovery": False}],
        "opinions": [], "played": [{"title": "Deux", "artist": "Y"}],
        "settings": {"discovery": "equilibre", "fresh": False, "slowed": "pareil", "intensity": "fond", "straight": True},
    },
}


def test_profils_enregistres(browser, services):
    client = browser()
    assert client.get("/api/profiles").status_code == 401
    authorize(client, services)
    assert client.get("/api/profiles").json() == {"version": 0, "profiles": [], "tired": []}
    sent = {"profiles": [PROFILE], "tired": [{"track": PROFILE["station"]["seeds"][0], "until": 9, "changed": 1}]}
    assert client.put("/api/profiles", json={"version": 0, **sent}).json() == {"version": 1}
    late = client.put("/api/profiles", json={"version": 0, "profiles": [], "tired": []})
    assert late.status_code == 409 and late.json() == {"version": 1, **sent}
    for wrong in ({"id": "../x"}, {"name": "x" * 50}, {"station": PROFILE["station"] | {"played": [{"title": "a", "artist": "b"}] * 301}}):
        assert client.put("/api/profiles", json={"version": 1, "profiles": [PROFILE | wrong], "tired": []}).status_code == 422


def test_selection_reservee_aux_connectes(browser):
    client = browser()
    assert client.get("/api/library").status_code == 401
    assert client.put("/api/library", json={"version": 0, "selection": [], "recents": []}).status_code == 401
    assert client.delete("/api/me").status_code == 401


def test_lien_dangereux_refuse(browser, services):
    client = browser()
    authorize(client, services)
    bad = SAVED | {"link": "javascript:alert(1)"}
    assert client.put("/api/library", json={"version": 0, "selection": [bad], "recents": []}).status_code == 422


def test_suppression_du_compte(browser, services, tmp_path):
    client = browser()
    authorize(client, services)
    client.put("/api/library", json={"version": 0, "selection": [SAVED], "recents": []})
    client.put("/api/profiles", json={"version": 0, "profiles": [PROFILE], "tired": []})
    assert client.delete("/api/me").status_code == 200
    counts = main.app.state.store._do(
        lambda run: [run(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "sessions", "libraries", "profiles")])
    assert counts == [0, 0, 0, 0]


def test_ecritures_refusees_depuis_un_autre_site(browser, services):
    client = browser()
    authorize(client, services)
    for origin in ("cross-site", "same-site"):
        headers = {"sec-fetch-site": origin}
        assert client.delete("/api/me", headers=headers).status_code == 403
        assert client.post("/api/logout", headers=headers).status_code == 403
    assert client.get("/api/me").json()["user"]


def test_base_injoignable(browser, services, tmp_path):
    client = browser()
    authorize(client, services)
    main.app.state.store.close()
    main.app.state.store.url = str(tmp_path)  # un dossier : ouverture impossible
    response = client.get("/api/library")
    assert response.status_code == 503 and "indisponibles" in response.json()["detail"]


def test_session_expiree(browser, services, monkeypatch):
    client = browser()
    authorize(client, services)
    now = time.time()
    monkeypatch.setattr("backend.app.accounts.time.time", lambda: now + 61 * 86_400)
    assert client.get("/api/me").json()["user"] is None


# ---------------------------------------------------------------------- export


def test_export_demande_d_abord_l_autorisation(browser):
    client = browser()
    assert client.get("/api/export").json()["youtube"] == {"connected": False}
    assert client.post("/api/export/youtube", json={"name": "x", "tracks": TRACKS}).status_code == 401
    assert client.post("/api/export/tidal", json={"name": "x", "tracks": TRACKS}).status_code == 404


def test_export_youtube(browser, services):
    client = browser()
    asked, _ = authorize(client, services, "youtube")
    assert asked["scope"] == YOUTUBE_SCOPE
    assert client.get("/api/export").json()["youtube"] == {"connected": True}
    events = run_export(client, "youtube")
    assert events[-1] == {
        "type": "done", "url": "https://www.youtube.com/playlist?list=PL1", "added": 2, "missing": [3], "note": ""}
    videos = [b["snippet"]["resourceId"]["videoId"] for b in services.sent("/youtube/v3/playlistItems")]
    assert videos == ["v1", "v2"]  # la reprise en tête des résultats est écartée
    # Un second export ne consomme pas à nouveau le quota de recherche.
    searches = sum(r.url.path.endswith("/search") for r in services.calls)
    run_export(client, "youtube")
    assert sum(r.url.path.endswith("/search") for r in services.calls) == searches


def test_export_youtube_case_decochee(browser, services):
    client = browser()
    services.scope = "openid"
    _, back = authorize(client, services, "youtube")
    assert back.headers["location"].endswith("probleme=refus")
    assert client.get("/api/export").json()["youtube"] == {"connected": False}


def test_export_spotify(browser, services):
    client = browser()
    authorize(client, services, "spotify")
    events = run_export(client, "spotify")
    assert events[-1]["url"] == "https://open.spotify.com/playlist/P" and events[-1]["missing"] == [3]
    assert services.sent("/v1/playlists/P/items") == [{"uris": ["spotify:track:1", "spotify:track:2"]}]


def test_export_soundcloud(browser, services):
    client = browser()
    authorize(client, services, "soundcloud")
    events = run_export(client, "soundcloud")
    assert events[-1]["added"] == 1 and events[-1]["missing"] == [2, 3]
    assert services.sent("/playlists")[0]["playlist"]["tracks"] == [{"urn": "soundcloud:tracks:1"}]


def test_limite_atteinte_pendant_l_ajout(browser, services):
    """La playlist existe déjà : on la rend, avec la liste de ce qui n'y est pas."""
    client = browser()
    authorize(client, services, "youtube")
    services.fail["/playlistItems"] = httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})
    last = run_export(client, "youtube")[-1]
    assert last["type"] == "done" and last["added"] == 0 and sorted(last["missing"]) == [1, 2, 3]
    assert "demain" in last["note"]


def test_limite_atteinte_avant_tout(browser, services):
    client = browser()
    authorize(client, services, "youtube")
    services.fail["/search"] = httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})
    last = run_export(client, "youtube")[-1]
    assert last["type"] == "failure" and "demain" in last["message"]
    assert not services.sent("/youtube/v3/playlists")


@pytest.mark.parametrize("name, answer, words, reconnect", [
    ("spotify", httpx.Response(401), "expiré", True),
    ("spotify", httpx.Response(403), "autoriser", False),
    ("spotify", httpx.Response(503), "ne répond pas", False),
    ("youtube", httpx.Response(401, json={"error": {"errors": [{"reason": "youtubeSignupRequired"}]}}), "chaîne", False),
])
def test_refus_expliques(browser, services, name, answer, words, reconnect):
    client = browser()
    authorize(client, services, name)
    services.fail["/playlists"] = answer
    last = run_export(client, name)[-1]
    assert last["type"] == "failure" and words in last["message"] and last["reconnect"] is reconnect


def test_deconnexion_efface_les_autorisations(browser, services):
    client = browser()
    authorize(client, services, "spotify")
    client.post("/api/logout")
    assert client.get("/api/export").json()["spotify"] == {"connected": False}
