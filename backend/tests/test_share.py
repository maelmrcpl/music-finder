"""Liens de partage et parrainage."""

import pytest

from backend.app import main, share_api
from backend.app.security import Throttle
from backend.tests.test_accounts import authorize, browser, services  # noqa: F401
from backend.tests.test_pipeline import make  # noqa: F401

TRACK = {"id": 1, "title": "Un", "artist": "X", "cover": "https://cdn-images.dzcdn.net/a.jpg", "duration": 200, "has_preview": True, "video": None}


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(share_api, "SHARED", Throttle(100))


def test_partage_ouvert_sans_compte(browser):  # noqa: F811
    author, friend = browser(), browser()
    sent = {"kind": "radio", "name": " Muscu ", "tracks": [TRACK], "settings": {"intensity": "fond"}}
    code = author.post("/api/share", json=sent).json()["id"]
    got = friend.get(f"/api/share/{code}").json()
    assert got["name"] == "Muscu" and got["tracks"] == [TRACK] and got["settings"]["intensity"] == "fond"
    assert friend.get("/api/share/" + "a" * 12).status_code == 404
    assert friend.get("/api/share/trop-court").status_code == 422


def test_partage_ne_garde_que_ce_qui_est_prevu(browser):  # noqa: F811
    client = browser()
    base = {"kind": "selection", "name": "S", "tracks": [TRACK]}
    code = client.post("/api/share", json=base | {"email": "a@exemple.fr", "tracks": [TRACK | {"link": "javascript:x"}]}).json()["id"]
    assert client.get(f"/api/share/{code}").json() == base | {"settings": None}
    for wrong in ({"name": ""}, {"tracks": []}, {"tracks": [TRACK] * 201}, {"tracks": [TRACK | {"cover": "https://espion.fr/x.gif"}]},
                  {"tracks": [TRACK | {"cover": "https://espion.fr/dzcdn.net/x.gif"}]}):
        assert client.post("/api/share", json=base | wrong).status_code == 422, wrong


def test_partage_limite_ou_sans_base(browser, monkeypatch):  # noqa: F811
    client = browser()
    monkeypatch.setattr(share_api, "SHARED", Throttle(1))
    base = {"kind": "selection", "name": "S", "tracks": [TRACK]}
    assert [client.post("/api/share", json=base).status_code for _ in range(2)] == [200, 429]
    store, main.app.state.store = main.app.state.store, None
    assert client.post("/api/share", json=base).status_code == 503
    main.app.state.store = store


def sign_up(client, services, sub, code=""):  # noqa: F811
    """Connexion au retour d'un lien de parrainage."""
    from urllib.parse import parse_qs, urlparse
    start = client.get(f"/api/connect/google?then=/&parrain={code}", follow_redirects=False)
    query = parse_qs(urlparse(start.headers["location"]).query)
    services.claims = {"sub": sub, "email": f"{sub}@exemple.fr", "nonce": query["nonce"][0]}
    return client.get(f"/api/connect/google/callback?code=c&state={query['state'][0]}", follow_redirects=False)


def test_parrainage_compte_les_comptes_crees(browser, services):  # noqa: F811
    author, friend, other = browser(), browser(), browser()
    assert author.get("/api/invitation").status_code == 401
    sign_up(author, services, "g1")
    mine = author.get("/api/invitation").json()
    assert mine["count"] == 0 and author.get("/api/invitation").json() == mine, "un seul code par compte"
    sign_up(friend, services, "g2", mine["code"])
    sign_up(friend, services, "g2", mine["code"])  # se reconnecter ne compte pas
    sign_up(author, services, "g1", mine["code"])  # se parrainer soi-même non plus
    sign_up(other, services, "g3", "inconnu0")
    assert author.get("/api/invitation").json()["count"] == 1
    assert friend.delete("/api/me").status_code == 200
    assert author.get("/api/invitation").json()["count"] == 0, "un compte supprimé ne laisse pas de trace"
