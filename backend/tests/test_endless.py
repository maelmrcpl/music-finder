"""Mode infini, avec de fausses radios : deux familles de titres, dont les radios ne se recoupent presque pas."""

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.cache import Cache
from backend.app.endless import APART, Endless, Judged, Pick, Session, Unknown, _anchors, by_energy
from backend.app.http import Http
from backend.app.sources.radios import Radios
from backend.app.text import artist_names, song_name
from backend.tests.test_pipeline import make  # noqa: F401
from backend.tests.test_radios import row


def family(letter, size=30):
    return [row(f"{letter}{n:010}", f"Groupe {letter}{n}", f"{letter * 4} numero {n}") for n in range(size)]


ROCK, JAZZ = family("r"), family("j")
START = row("depart00000", "Source", "Chanson Source")


class TwoWorlds:
    """La radio du départ mêle les deux familles ; celle d'un titre cite surtout la sienne."""

    def __init__(self, extra=()):
        self.extra, self.calls = list(extra), 0
        self.rows = {r["videoId"]: r for r in (*ROCK, *JAZZ, START, *self.extra)}

    def search(self, query):
        return [r for r in self.rows.values() if song_name(r["title"]) in query.lower()][:5]

    def radio(self, video):
        self.calls += 1
        if video == START["videoId"]:
            mixed = [r for pair in zip(ROCK, JAZZ) for r in pair]
            return [*self.extra, *mixed][:50]
        if video not in self.rows:
            return []
        own, other = (ROCK, JAZZ) if video.startswith("r") else (JAZZ, ROCK)
        return [START, *(r for r in own if r["videoId"] != video), *other[:2]]

    def plug(self, radios):
        radios.enabled, radios._search, radios._radio = True, self.search, self.radio


@pytest.fixture
def endless():
    def build(world=None):
        radios = Radios(Http(httpx.MockTransport(lambda _: httpx.Response(404))), Cache(":memory:"))
        (world or TwoWorlds()).plug(radios)
        return Endless(radios)

    return build


def judged(video, verdict):
    return Judged(video["artists"][0]["name"], video["title"], verdict, 200, video["videoId"])


def families(picks):
    return "".join(p.video["id"][0] for p in picks)


async def test_les_avis_changent_la_suite(endless):
    engine = endless()
    session = Session([judged(START, "depart")])
    before = families(await engine.next(session, 8))
    assert {"r", "j"} <= set(before)
    session.judged += [judged(JAZZ[0], "adore"), judged(JAZZ[1], "aime"), judged(ROCK[0], "pas"), judged(ROCK[1], "pas"), judged(ROCK[2], "passe")]
    after = families(await engine.next(session, 8))
    assert after.count("j") >= 7 and after != before


async def test_passer_pese_moins_que_refuser(endless):
    engine = endless()

    async def best_rock(verdict):
        ranked = await engine.ranked(Session([judged(START, "depart"), judged(ROCK[0], verdict)]), 8)
        return max(p.score for p in ranked.picks if p.video["id"].startswith("r"))

    assert await best_rock("pas") < await best_rock("passe") < await best_rock("fini") < await best_rock("aime")


async def test_ni_redite_ni_autre_version_ni_artiste_de_trop_pres(endless):
    twins = [row(f"x{n:010}", "Groupe r0" if n < 3 else "Autre", t) for n, t in enumerate(
        ("Inedit un", "Inedit deux", "Inedit trois", "rrrr numero 1 (Hardstyle Remix)"))]
    engine = endless(TwoWorlds(twins))
    played = [("Groupe j5", JAZZ[5]["title"])]
    picks = await engine.next(Session([judged(START, "depart")], played, [("x", "jjjj numero 7 (Slowed)")]), 12)
    names = [song_name(p.video["title"]) for p in picks]
    assert len(set(names)) == len(names) == 12
    assert "jjjj numero 5" not in names and "jjjj numero 7" not in names, "ni déjà joué, ni trop entendu"
    artists = [artist_names(p.video["artist"])[0] for p in picks]
    assert all(len(set(artists[i : i + APART])) == APART for i in range(len(artists) - APART + 1))


async def test_la_suite_ne_s_arrete_pas(endless):
    engine, session = endless(), Session([judged(START, "depart")])
    for _ in range(8):
        for pick in await engine.next(session, 6):
            session.played.append((pick.video["artist"], pick.video["title"]))
    assert len({title for _, title in session.played}) == 48


async def test_un_titre_sur_sept_va_plus_loin(endless):
    engine = endless()

    async def places(discovery, played=()):
        picks = await engine.next(Session([judged(START, "depart")], list(played), discovery=discovery), 8)
        return [n for n, p in enumerate(picks, 1) if p.discovery]

    assert await places("proche") == []
    assert await places("equilibre") == [7]
    assert await places("decouverte") == [3, 6]
    assert await places("equilibre", [("a", "un titre"), ("b", "deux titres")]) == [5], "la place compte depuis le début"


async def test_une_decouverte_aimee_ouvre_sa_direction_passee_ne_coute_rien(endless):
    engine = endless()

    async def best(verdict, discovery):
        opinion = judged(ROCK[3], verdict)
        opinion.discovery = discovery
        ranked = await engine.ranked(Session([judged(START, "depart"), opinion]), 8)
        return max(p.score for p in ranked.picks if p.video["id"].startswith("r"))

    nothing = max(p.score for p in (await engine.ranked(Session([judged(START, "depart")]), 8)).picks if p.video["id"].startswith("r"))
    assert await best("passe", True) == pytest.approx(nothing, rel=0.05) and await best("passe", False) < await best("passe", True)

    liked = judged(ROCK[3], "aime")
    assert liked not in _anchors([judged(START, "depart"), liked])
    liked.discovery = True
    assert liked in _anchors([judged(START, "depart"), liked])


async def test_surtout_du_nouveau(endless):
    known = [(r["artists"][0]["name"], r["title"]) for r in (*ROCK[:4], *JAZZ[:4])]
    engine = endless()
    usual, fresh = [
        {p.video["title"] for p in await engine.next(Session([judged(START, "depart")], known=known, discovery="proche", fresh=f), 6)}
        for f in (False, True)
    ]
    titles = {title for _, title in known}
    assert usual & titles and not fresh & titles


async def test_reglage_slowed(endless):
    """« Pareil » écarte les ralentis d'un départ normal, « oui » les garde, « non » met la version normale ou passe."""
    slowed = [row("x0000000000", "Phonker", "Nuit Noire (Slowed)"), row("x0000000001", "Phonker", "Sans Original (Super Slowed)")]
    normal = row("y0000000000", "Phonker", "Nuit Noire")

    class World(TwoWorlds):
        def radio(self, video):
            return super().radio("r0000000005") if video[0] in "xy" else [r for r in super().radio(video) if r is not normal]

    engine = endless(World([*slowed, normal]))

    async def titles(choice, start=START):
        picks = await engine.next(Session([judged(start, "depart")], slowed=choice, discovery="proche"), 12)
        return {p.video["title"] for p in picks} & {r["title"] for r in (*slowed, normal)}

    assert await titles("pareil") == set()
    # Un même artiste ne revient pas dans les quatre titres, mais les deux finissent par passer.
    assert await titles("oui") == {r["title"] for r in slowed}
    assert await titles("non") == {"Nuit Noire"}


def test_intensite():
    picks = [Pick({"id": str(n)}, 1 - n / 100, "") for n in range(4)]
    energies = [0.95, 0.2, None, 0.6]
    order = lambda name: [int(p.video["id"]) for p in by_energy(picks, energies, name)]  # noqa: E731
    assert order("fond")[0] == 0 and order("fond")[-1] == 1
    assert order("tranquille")[0] == 1 and order("tranquille")[-1] == 0
    assert order("tranquille")[1] == 2, "une énergie inconnue vaut mieux qu'une mauvaise"


async def test_titres_de_depart_inconnus(endless):
    with pytest.raises(Unknown):
        await endless().next(Session([Judged("Personne", "Rien de connu", "depart")]), 3)


@pytest.fixture
def client(make, monkeypatch):  # noqa: F811
    finder, internet = make(audio=False)
    TwoWorlds().plug(finder.radios)

    async def video(video_id):
        return None if video_id == "r0000000000" else {"id": video_id, "title": "x", "channel": "y"}

    monkeypatch.setattr(finder.full, "video", video)
    main.app.state.finder = finder
    return TestClient(main.app, base_url="http://localhost")


def test_api(client):
    start = {"artist": "Source", "title": "Chanson Source", "verdict": "depart"}
    tracks = client.post("/api/radio", json={"judged": [start], "count": 5}).json()["tracks"]
    assert len(tracks) == 5 and all(t["video"] and t["near"] == "Chanson Source" for t in tracks)
    assert "r0000000000" not in {t["video"] for t in tracks}, "vidéo illisible ici : remplacée"
    calm = client.post("/api/radio", json={"judged": [start], "count": 5, "intensity": "tranquille"}).json()["tracks"]
    assert len(calm) == 5
    unknown = client.post("/api/radio", json={"judged": [start | {"title": "Inconnue"}]})
    assert unknown.status_code == 404 and "Essaie avec un autre" in unknown.json()["detail"]
    for wrong in ({"judged": []}, {"judged": [start | {"verdict": "bof"}]}, {"judged": [start | {"video": "../x"}]}):
        assert client.post("/api/radio", json=wrong).status_code == 422
    main.app.state.finder.radios.enabled = False
    assert client.post("/api/radio", json={"judged": [start]}).status_code == 503
