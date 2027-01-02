"""Radios de YouTube Music, avec de fausses réponses : proximité, recherche complète, repli et titres absents de Deezer."""

import threading

import httpx
import pytest

from backend.app import pipeline
from backend.app.cache import Cache
from backend.app.http import Http, SourceError
from backend.app.sources.deezer import ELSEWHERE
from backend.app.sources.radios import Radios, key
from backend.tests.test_pipeline import SOURCE, deezer_track, final, make, run  # noqa: F401


def row(video, artist, title, length="3:20"):
    return {"videoId": video, "title": title, "artists": [{"name": artist, "id": None}], "length": length}


START = row("depart00000", "Source", "Chanson Source")
NEAR = [row(f"proche{n:05}", f"Voisin {n}", f"Titre {n}") for n in range(40)]


class FakeMusic:
    """Plus le numéro d'un voisin est grand, moins sa radio ressemble à celle du titre de départ."""

    def __init__(self, found=(START,), near=NEAR, down=False, others=True):
        self.found, self.near, self.down, self.others, self.calls = list(found), list(near), down, others, []

    def search(self, query):
        self.calls.append(query)
        if self.down:
            raise ConnectionError("coupé")
        return self.found

    def radio(self, video):
        self.calls.append(video)
        rank = next((n for n, r in enumerate(self.near) if r["videoId"] == video), None)
        if rank is None:
            return self.near
        own = [row(f"{rank:03}x{n:07}", f"Autre {rank}", f"Ailleurs {rank} {n}") for n in range(2 + 2 * rank if self.others else 0)]
        return [*own, START, *self.near[: len(self.near) - rank]]

    def plug(self, radios):
        radios.enabled, radios._search, radios._radio = True, self.search, self.radio


@pytest.fixture
def listen(make):  # noqa: F811
    """Recherche complète où les radios répondent, sans écoute des extraits."""

    def build(music, **options):
        options.setdefault("catalogue", [
            deezer_track(100 + n, r["artists"][0]["name"], r["title"]) for n, r in enumerate(music.near)
        ])
        finder, internet = make(audio=False, **options)
        music.plug(finder.radios)
        return finder, internet

    return build


@pytest.fixture
def alone():
    def build(music):
        radios = Radios(Http(httpx.MockTransport(lambda _: httpx.Response(404))), Cache(":memory:"))
        music.plug(radios)
        return radios

    return build


async def test_deux_titres_aux_radios_semblables_sont_proches(alone):
    radios = alone(FakeMusic())
    zone = await radios.around("Source", "Chanson Source", 200)
    found = await radios.compare([zone], lambda _: True)
    scores = [near[0] for _, near in found]
    assert [v["title"] for v, _ in found[:3]] == ["Titre 0", "Titre 1", "Titre 2"]
    assert scores == sorted(scores, reverse=True) and 0 < scores[-1] < 0.5 < scores[0] <= 1
    assert START["videoId"] not in {v["id"] for v, _ in found}


async def test_radios_gardees_en_cache(alone):
    music = FakeMusic()
    radios = alone(music)
    await radios.around("Source", "Chanson Source", 200)
    before = len(music.calls)
    await radios.around("Source", "Chanson Source", 200)
    assert len(music.calls) == before


async def test_titre_retrouve_malgre_un_nom_ecrit_autrement(alone):
    cover, japanese = row("aaaaaaaaaaa", "Reprises", "Chanson Source", "4:10"), row("bbbbbbbbbbb", "ソース", "Chanson Source", "3:21")
    slowed, exact = row("ccccccccccc", "Source", "Chanson Source (Slowed)", "3:50"), row("ddddddddddd", "Source", "Chanson Source")

    async def video(*rows, title="Chanson Source"):
        found = await alone(FakeMusic(rows)).locate("Source", title, 200)
        return found and found["id"]

    assert await video(cover, japanese, slowed, exact) == "ddddddddddd"
    assert await video(cover, japanese, slowed, exact, title="Chanson Source (Super Slowed)") == "ccccccccccc"
    assert await video(cover, japanese) == "bbbbbbbbbbb", "la durée confirme"
    assert await video(cover) is None


async def test_reprise_de_remplissage_ecartee(alone):
    music, copy = FakeMusic(), row("copie000000", "Orchestre", "Titre 1")
    radios = alone(music)
    radios._radio = lambda video: [*NEAR[:5], copy, *NEAR[5:]] if video == START["videoId"] else music.radio(video)
    found = await radios.compare([await radios.around("Source", "Chanson Source")], lambda _: True)
    assert "copie000000" not in {v["id"] for v, _ in found} and "Titre 1" in {v["title"] for v, _ in found}


async def test_panne_signalee_apres_deux_essais(alone, monkeypatch):
    monkeypatch.setattr("backend.app.sources.radios.asyncio.sleep", lambda _: _nothing())
    music = FakeMusic(down=True)
    radios = alone(music)
    with pytest.raises(SourceError):
        await radios.around("Source", "Chanson Source")
    assert len(music.calls) == 2 and not radios.http.health["radios"]["ok"]
    with pytest.raises(SourceError):
        await radios.around("Source", "Autre Chanson")
    assert len(music.calls) == 2, "pas de nouvel essai avant un moment"


async def _nothing():
    return None


async def test_reponse_de_forme_inattendue(alone, monkeypatch):
    monkeypatch.setattr("backend.app.sources.radios.asyncio.sleep", lambda _: _nothing())
    music = FakeMusic()
    music.search = lambda _: ["texte"]
    with pytest.raises(SourceError):
        await alone(music).locate("Source", "Chanson Source")


async def test_recherche_menee_par_les_radios(listen):
    finder, internet = listen(FakeMusic())
    events = await run(finder)
    tracks = list(final(events).values())
    assert events[-1]["warnings"] == [] and len(tracks) == pipeline.SONGS
    assert [t["title"] for t in tracks[:3]] == ["Titre 0", "Titre 1", "Titre 2"]
    assert not any("playlist" in c or "artist/" in c or "similar-recordings" in c for c in internet.calls), "elles suffisent"
    first = next(e for e in events if e["type"] == "results")
    assert not first["unmeasured"] and len(first["tracks"]) == pipeline.SONGS
    assert finder.pool.count == 0


async def test_le_reste_complete_quand_les_radios_donnent_peu(listen):
    finder, _ = listen(FakeMusic(near=NEAR[:6], others=False))
    tracks = list(final(await run(finder)).values())
    names = [t["title"] for t in tracks]
    assert names[0] == "Titre 0" and {"Morceau 2", "Morceau 5"} <= set(names)
    outside = next(t for t in tracks if t["title"] == "Morceau 2")
    assert outside["criteria"]["culture"]["score"] <= 0.5


async def test_repli_sur_les_autres_sources_en_cas_de_panne(listen):
    finder, _ = listen(FakeMusic(down=True))
    events = await run(finder)
    assert {t["title"] for t in final(events).values()} == {f"Morceau {n}" for n in range(2, 9)}
    assert any("YouTube Music" in w for w in events[-1]["warnings"])


async def test_titre_absent_de_deezer_garde_avec_sa_video(listen):
    music = FakeMusic()
    finder, internet = listen(music, catalogue=[deezer_track(100 + n, f"Voisin {n}", f"Titre {n}") for n in range(1, 40)])
    track = next(iter(final(await run(finder)).values()))
    assert track["title"] == "Titre 0" and track["id"] >= ELSEWHERE and not track["has_preview"]
    assert track["link"] == "https://www.youtube.com/watch?v=proche00000"
    before = len(internet.calls)
    assert await finder.full.find(track["id"]) == {"youtube": [], "spotify": None, "deezer": None, "complete": True, "identified": True}
    asked = {call for call in internet.calls[before:] if "listenbrainz" not in call}  # cherché par son nom chez Spotify
    assert asked == {"www.youtube.com/oembed"}, "la vidéo est vérifiée sans être cherchée"
    # On peut repartir de lui.
    music.near = [r for r in NEAR if r["videoId"] != "proche00000"]
    assert final(await run(finder, track["id"]))


async def test_autre_mise_en_ligne_du_meme_titre_ralenti(make):  # noqa: F811
    finder, _ = make(catalogue=[
        deezer_track(50, "Autre Compte", "Titre (Slowed)"), deezer_track(51, "Autre Compte", "Titre"),
        deezer_track(52, "Voisin", "Titre"), deezer_track(53, "Voisin", "Titre (Live)"),
    ])
    match = finder.deezer.match
    assert (await match("Voisin", "Titre (Slowed)", 201, insist=True))["id"] == 50
    assert await match("Voisin", "Titre (Slowed)", 260, insist=True) is None, "une autre durée : une autre vitesse"
    assert (await match("Voisin", "Titre", 230))["id"] == 52


@pytest.mark.parametrize("start, expected", [("Chanson Source", False), ("Chanson Source (Slowed)", True)])
async def test_titres_ralentis_seulement_si_on_part_de_l_un_d_eux(listen, monkeypatch, start, expected):
    from backend.tests import test_pipeline

    monkeypatch.setitem(test_pipeline.TRACKS, 1, SOURCE | {"title": start, "title_short": start})
    slowed = [row(f"ralenti{n:04}", f"Voisin {n}", f"Titre {n} (Slowed)") for n in range(3)]
    finder, _ = listen(FakeMusic([row("depart00000", "Source", start)], [*slowed, *NEAR[3:]]))
    names = [t["title"] for t in final(await run(finder)).values()]
    assert ("Titre 0 (Slowed)" in names[:3]) is expected
    assert any("Slowed" in n for n in names) is expected


async def test_reglage_slowed_de_la_recherche(listen):
    slowed = [row(f"ralenti{n:04}", f"Voisin {n}", f"Titre {n} (Slowed)") for n in range(3)]
    finder, _ = listen(FakeMusic([START, NEAR[0]], [*slowed, *NEAR[3:]]))

    async def names(choice):
        return [t["title"] for t in final([e async for e in finder.similar(1, slowed=choice)]).values()]

    assert not any("Titre 1" == n or "Slowed" in n for n in await names("pareil"))
    assert {"Titre 0 (Slowed)", "Titre 1 (Slowed)"} <= set(await names("oui"))
    normal = await names("non")
    assert "Titre 0" in normal and not any("Slowed" in n for n in normal), "version normale, ou rien si elle n'existe pas"


async def test_deux_titres_par_artiste_en_tete_et_une_version_par_chanson(listen):
    same = [row(f"meme{n:07}", "Voisin 0", f"Autre titre {n}") for n in "abcd"]
    twin = row("jumeau00000", "Voisin 9", "Titre 0 (Radio Edit)")
    finder, _ = listen(FakeMusic(near=[NEAR[0], twin, *same, *NEAR[1:]]))
    tracks = list(final(await run(finder)).values())
    assert sum(t["artist"] == "Voisin 0" for t in tracks[: pipeline.TOP]) == pipeline.PER_ARTIST
    assert sum(t["title"].startswith("Titre 0") for t in tracks) == 1


async def test_proximite_a_chaque_titre_de_depart(listen):
    finder, _ = listen(FakeMusic())
    finder.radios._search = lambda q: [START if "Source" in q else row("depart00002", "Artiste 2", "Morceau 2")]
    events = [e async for e in finder.similar(1, 2)]
    track = next(iter(final(events).values()))
    assert len(track["versus"]) == 2 and all(v["culture"]["score"] > 0 for v in track["versus"])


async def test_titre_de_depart_inconnu_des_radios(listen):
    finder, internet = listen(FakeMusic())
    finder.radios._search = lambda q: [START] if "Source" in q else []
    events = [e async for e in finder.similar(1, 2)]
    assert final(events) and any("playlist" in c for c in internet.calls), "les autres sources parlent pour lui"


def test_cle_d_une_chanson():
    assert key({"artist": "Dakeyz, X", "title": "Around The World (La La La La) [Super Slowed]"}) == "dakeyz|around the world"


async def test_sans_radios_l_ancien_moteur_revient_avec_ses_poids(make, listen):  # noqa: F811
    from backend.app.scoring.engine import CLASSIC_WEIGHTS, DEFAULT_WEIGHTS

    old, _ = make()
    new, _ = listen(FakeMusic())
    assert (old.weights, new.weights) == (CLASSIC_WEIGHTS, DEFAULT_WEIGHTS)
    assert (await run(old))[1]["weights"] == CLASSIC_WEIGHTS


async def test_titre_absent_de_deezer_garde_en_base(listen, tmp_path):
    from backend.app.accounts import Store

    finder, _ = listen(FakeMusic(), catalogue=[])
    finder.deezer.store = finder.full.store = Store(str(tmp_path / "base.sqlite"))
    track = next(iter(final(await run(finder)).values()))
    await finder.deezer.save_adopted()
    elsewhere, _ = listen(FakeMusic())  # autre instance : son cache est vide
    assert await elsewhere.deezer.track(track["id"]) is None
    elsewhere.deezer.store = finder.deezer.store
    assert (await elsewhere.deezer.track(track["id"]))["title"] == track["title"]
    assert await elsewhere.full._from_radios(await elsewhere.deezer.track(track["id"])) == ["proche00000"]


async def test_radios_en_retard_sans_panne(alone, monkeypatch):
    """Serveur qui démarre, YouTube lent : on fait avec les radios arrivées à temps, même peu nombreuses."""
    monkeypatch.setattr("backend.app.sources.radios.PATIENCE", 0.3)
    music = FakeMusic()
    radios = alone(music)
    release = threading.Event()

    def slow(video):
        if video != "proche00000":
            release.wait(5)
        return music.radio(video)

    radios._radio = slow
    try:
        found = await radios._several([f"proche{n:05}" for n in range(5)])
    finally:
        release.set()
    assert list(found) == ["proche00000"]


async def test_radios_en_echec_pour_la_plupart(alone, monkeypatch):
    monkeypatch.setattr("backend.app.sources.radios.asyncio.sleep", lambda _: _nothing())
    music = FakeMusic()
    radios = alone(music)

    def broken(video):
        if video != "proche00000":
            raise ConnectionError("coupé")
        return music.radio(video)

    radios._radio = broken
    with pytest.raises(SourceError):
        await radios._several([f"proche{n:05}" for n in range(5)])
