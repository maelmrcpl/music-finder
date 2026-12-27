"""Départ d'une playlist : liens, listes collées, et goûts servis à tour de rôle."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import main, radio_api
from backend.app.endless import Judged, Session, _turns
from backend.app.playlists import Unreadable, parse_lines, parse_playlist, read_playlist
from backend.app.security import Throttle
from backend.app.sources.radios import _DATE, tastes
from backend.tests.test_endless import JAZZ, ROCK, START, TwoWorlds, endless, families, judged  # noqa: F401
from backend.tests.test_pipeline import OTHERS, FakeInternet, make  # noqa: F401

SPOTIFY = "37i9dQZF1DXcBWIGoYBM5M"


@pytest.mark.parametrize("text, expected", [
    ("https://www.deezer.com/fr/playlist/908622995?utm=x", ("deezer", "908622995")),
    ("https://link.deezer.com/s/abc", ("deezer_short", "https://link.deezer.com/s/abc")),
    (f"https://open.spotify.com/intl-fr/playlist/{SPOTIFY}?si=1", ("spotify", SPOTIFY)),
    (f"spotify:playlist:{SPOTIFY}", ("spotify", SPOTIFY)),
    ("https://music.youtube.com/playlist?list=PLabcdefghij_-1", ("youtube", "PLabcdefghij_-1")),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLabcdefghij", ("youtube", "PLabcdefghij")),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ", None),
    ("https://exemple.fr/playlist/12", None),
    ("https://deezer.com.exemple.fr/playlist/12", None),
])
def test_liens_de_playlist(text, expected):
    assert parse_playlist(text) == expected


def test_liste_collee():
    text = "1. Daft Punk - One More Time 5:20\n\n- 99 Luftballons\n• Nena – Leuchtturm (3:10)\n1. Daft Punk - One More Time\n---\n50 Cent - In Da Club"
    assert parse_lines(text) == ["Daft Punk - One More Time", "99 Luftballons", "Nena – Leuchtturm", "50 Cent - In Da Club"]


def test_date_prise_pour_un_artiste():
    assert all(_DATE.fullmatch(d) for d in ("12 nov. 2026", "1er févr. 2026", "il y a 3 jours", "12 k vues"))
    assert not any(_DATE.fullmatch(a) for a in ("1975", "30 Seconds To Mars", "21 Savage", "4 Non Blondes", "blink-182"))


async def test_lignes_reconnues_ou_non(make):  # noqa: F811
    finder, _ = make(catalogue=OTHERS)
    read = await read_playlist(finder, "Artiste 2 - Morceau 2\nMorceau 3\nrien de connu")
    assert [t["id"] for t in read["tracks"]] == [2, 3] and read["missing"] == ["rien de connu"]
    with pytest.raises(Unreadable, match="Aucun titre"):
        await read_playlist(finder, "rien de connu")
    with pytest.raises(Unreadable, match="Lien non reconnu"):
        await read_playlist(finder, "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ&x=https://a".replace("v=dQw4w9WgXcQ&", ""))


async def test_ligne_absente_de_deezer_cherchee_sur_youtube(make):  # noqa: F811
    finder, _ = make(catalogue=OTHERS)
    TwoWorlds().plug(finder.radios)
    finder.radios._search = lambda _: [START]
    read = await read_playlist(finder, "Source Chanson Source\nzzqx introuvable 123")
    assert [t["video"] for t in read["tracks"]] == ["depart00000"] and read["missing"] == ["zzqx introuvable 123"]


async def test_playlist_deezer_et_spotify(make, monkeypatch):  # noqa: F811
    finder, _ = make(catalogue=OTHERS)
    assert len((await read_playlist(finder, "https://www.deezer.com/playlist/71"))["tracks"]) == 7
    rows = [{"title": "Morceau 4", "subtitle": "Artiste\xa04", "duration": 200_400}, {"title": "Absent", "subtitle": "X", "duration": 1}]
    page = {"props": {"pageProps": {"state": {"data": {"entity": {"name": "Été", "trackList": rows}}}}}}
    real = FakeInternet.__call__

    def spotify(self, request):
        if request.url.host != "open.spotify.com":
            return real(self, request)
        data = page if request.url.path.endswith(SPOTIFY) else {"props": {"pageProps": {"status": 404}}}
        return httpx.Response(200, text=f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>')

    monkeypatch.setattr(FakeInternet, "__call__", spotify)
    read = await read_playlist(finder, f"https://open.spotify.com/playlist/{SPOTIFY}")
    assert read["name"] == "Été" and [t["id"] for t in read["tracks"]] == [4] and read["missing"] == ["X - Absent"]
    with pytest.raises(Unreadable, match="publique"):
        await read_playlist(finder, "https://open.spotify.com/playlist/" + "a" * 22)


async def test_playlist_youtube(make, monkeypatch):  # noqa: F811
    finder, _ = make(catalogue=OTHERS)
    TwoWorlds().plug(finder.radios)
    rows = [
        {"videoId": "a" * 11, "title": "Morceau 5", "artists": [{"name": "Artiste 5"}], "duration": "3:20"},
        {"videoId": "b" * 11, "title": "Morceau 6 - Artiste 6", "artists": [{"name": "12 nov. 2026"}], "duration": "3:20"},
        {"videoId": "c" * 11, "title": "Inconnu", "artists": [{"name": "Personne"}], "duration": "3:20"},
        {"videoId": None, "title": "Vidéo supprimée", "artists": [], "duration": None},
    ]
    monkeypatch.setattr(finder.radios, "_playlist", lambda _: [{"playlist": "Sport"}, *rows])
    tracks = (await read_playlist(finder, "https://youtube.com/playlist?list=PLabcdefghij"))["tracks"]
    assert [(t["title"], t["artist"], t["video"][0]) for t in tracks] == [
        ("Morceau 5", "Artiste 5", "a"), ("Morceau 6", "Artiste 6", "b"), ("Inconnu", "Personne", "c")]
    assert finder.full.learned(5) == "a" * 11

    def broken(_):
        raise KeyError("contents")

    monkeypatch.setattr(finder.radios, "_playlist", broken)
    with pytest.raises(Unreadable, match="publique"):
        await read_playlist(finder, "https://youtube.com/playlist?list=PLabcdefghij")


def test_gouts_reperes_puis_servis_a_tour_de_role():
    rock, jazz = [{"r1": 1.0, "r2": 1.0, f"r{n}x": 0.5} for n in range(4)], [{"j1": 1.0, "j2": 1.0, f"j{n}x": 0.5} for n in range(2)]
    assert tastes([jazz[0], *rock, jazz[1]]) == [1, 0, 0, 0, 0, 1]
    assert tastes([rock[0], jazz[0]]) == [0, 0], "deux titres : pas de quoi parler de groupes"
    songs = [Judged("a", "b", "depart")] * 6
    turns = _turns(songs, [0, 0, 0, 0, 1, 1], 0, 6)
    assert turns.count(0) == 4 and turns.count(1) == 2
    assert _turns(songs, [0, 0, 0, 0, 1, 1], 3, 3) == turns[3:], "recalculer la suite garde l'ordre des tours"


async def test_longue_liste_sans_melange(endless):  # noqa: F811
    class Apart(TwoWorlds):
        def radio(self, video):
            return [r for r in super().radio(video) if r["videoId"][0] == video[0]]

    seeds = [*ROCK[:6], *JAZZ[:3]]
    picks = await endless(Apart()).next(Session([judged(s, "depart") for s in seeds], discovery="proche"), 9)
    assert families(picks).count("r") == 6 and families(picks).count("j") == 3
    assert not {s["title"] for s in seeds} & {p.video["title"] for p in picks}


def test_api_playlist(make, monkeypatch):  # noqa: F811
    main.app.state.finder, _ = make(catalogue=OTHERS)
    client = TestClient(main.app, base_url="http://localhost")
    monkeypatch.setattr(radio_api, "PASTED", Throttle(3))
    assert client.post("/api/playlist", json={"text": "Artiste 2 - Morceau 2"}).json()["tracks"][0]["id"] == 2
    assert client.post("/api/playlist", json={"text": "???"}).status_code == 404
    assert client.post("/api/playlist", json={"text": ""}).status_code == 422
    client.post("/api/playlist", json={"text": "x"})
    assert client.post("/api/playlist", json={"text": "x"}).status_code == 429
