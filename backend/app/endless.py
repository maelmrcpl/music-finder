"""Mode infini : la suite d'une écoute, recalculée après chaque avis.

Le serveur ne retient rien de la personne : le navigateur envoie ses titres de départ, ses avis et ce qui a été joué,
et reçoit les prochains titres.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from . import text
from .http import SourceError
from .sources.radios import WIDTH, Radios, Video, Zone

# Un titre adoré compte autant qu'un titre de départ. Passer un titre dit peu de chose : on peut l'aimer et l'avoir trop
# entendu. Le laisser finir aussi : on n'a pas toujours les mains libres.
VERDICTS = {"depart": 1.0, "adore": 1.0, "aime": 0.4, "fini": 0.1, "passe": -0.2, "pas": -1.0}
ANCHORS = 6  # titres dont on suit les voisins : au-delà, les plus anciens ne font plus que départager
SUPPORT = 0.5  # poids des liens suivants, à côté du plus fort
AGAINST = 0.6  # poids de ce qui a déplu
APART = 4  # titres entre deux passages d'un même artiste
# Un titre sur combien va voir un peu plus loin que d'habitude.
FURTHER = {"proche": 0, "equilibre": 7, "decouverte": 3}
# Énergie mesurée par ReccoBeats, de 0 à 1, que vise chaque intensité.
INTENSITY = {"tranquille": (0.0, 0.4), "pose": (0.35, 0.65), "energique": (0.6, 0.85), "fond": (0.8, 1.0)}
UNMEASURED = 0.6  # ce qu'il reste du score d'un titre dont l'énergie est inconnue
KNOWN_SONG, KNOWN_ARTIST = 0.3, 0.6  # « Surtout du nouveau » : ce qu'il reste du score de ce qu'on connaît déjà


@dataclass
class Judged:
    """Un titre de départ, ou un titre joué et ce qu'on en a pensé."""

    artist: str
    title: str
    verdict: str
    duration: int = 0
    video: str | None = None
    discovery: bool = False  # proposé pour voir plus loin


@dataclass
class Session:
    judged: list[Judged]
    played: list[tuple[str, str]] = field(default_factory=list)  # (artiste, titre), du plus ancien au plus récent
    avoid: list[tuple[str, str]] = field(default_factory=list)  # trop entendus en ce moment
    known: list[tuple[str, str]] = field(default_factory=list)  # déjà eus ou entendus ailleurs
    discovery: str = "equilibre"
    slowed: str = "pareil"  # titres ralentis ou accélérés : « pareil » que les titres de départ, « oui » ou « non »
    intensity: str = "libre"
    fresh: bool = False  # d'abord les titres et les artistes jamais croisés


@dataclass
class Pick:
    video: Video
    score: float
    near: str  # titre de départ ou adoré dont il est le plus proche
    discovery: bool = False


class Unknown(Exception):
    """YouTube Music ne connaît aucun des titres de départ."""


class Endless:
    def __init__(self, radios: Radios):
        self.radios = radios

    async def next(self, session: Session, count: int) -> list[Pick]:
        """Les `count` prochains titres, dans l'ordre."""
        return self.sequence(session, await self.ranked(session, 5 * count), count)

    async def ranked(self, session: Session, width: int) -> list[Pick]:
        """Titres pas encore entendus, du plus au moins prometteur."""
        ranked = await self._ranked(session)
        if session.slowed == "non":
            # Une recherche par titre à remplacer : seuls les mieux placés ont une chance d'être joués.
            ranked = ranked[:width]
            normal = await self.radios.unaltered([p.video for p in ranked])
            ranked = [replace(p, video=video) for p, video in zip(ranked, normal) if video]
        return ranked

    # --------------------------------------------------------------- classement

    async def _ranked(self, session: Session) -> list[Pick]:
        anchors = _anchors(session.judged)
        zones = await self._zones(anchors)
        if not any(zones):
            raise Unknown
        anchors, zones = zip(*((a, z) for a, z in zip(anchors, zones) if z))
        found = await self.radios.compare(list(zones), self._accepts(session), WIDTH * len(zones), same_speed=session.slowed == "pareil")
        others = [j for j in session.judged if j not in anchors and j.video]
        likeness = await self.radios.likeness([v for v, _ in found], [j.video for j in others])

        picks = []
        for video, near in found:
            # Les proximités affichées sont adoucies par une racine : le carré rend les écarts comparables.
            links = {n: _weight(anchors[n]) * value**2 for n, value in near.items()}
            likes = [_weight(j) * value for j, value in zip(others, likeness[video["id"]])]
            # Le lien le plus fort d'abord : une moyenne mélangerait des goûts différents.
            good = sorted([*links.values(), *(x for x in likes if x > 0)], reverse=True)
            bad = max((-x for x in likes if x < 0), default=0.0)
            score = good[0] + SUPPORT * sum(good[1:4]) / 3 - AGAINST * bad
            picks.append(Pick(video, score, anchors[max(links, key=links.get)].title))
        if session.fresh:
            _prefer_new(picks, session)
        return sorted(picks, key=lambda p: -p.score)

    async def _zones(self, anchors: list[Judged]) -> list[Zone | None]:
        """Ce qu'on écoute avec chacun. Un titre dont la radio manque n'arrête pas les autres."""
        found = await asyncio.gather(
            *(self.radios.around(a.artist, a.title, a.duration, a.video) for a in anchors), return_exceptions=True
        )
        failures = [f for f in found if isinstance(f, BaseException)]
        if failures and (len(failures) == len(found) or not all(isinstance(f, SourceError) for f in failures)):
            raise failures[0]
        return [None if isinstance(f, BaseException) else f for f in found]

    def _accepts(self, session: Session) -> Callable[[Video], bool]:
        names = {text.song_name(title) for _, title in (*session.played, *session.avoid)}
        names |= {text.song_name(j.title) for j in session.judged}
        altered = session.slowed != "pareil" or any(text.speed_change(j.title) for j in session.judged if VERDICTS[j.verdict] >= 1)
        heard: dict[str, bool] = {}

        def accepts(video: Video) -> bool:
            name = text.song_name(video["title"])
            if name not in heard:
                heard[name] = name in names or any(text.same_song(name, other) for other in names)
            return not heard[name] and not text.is_imitation(video["artist"], video["title"], speed_allowed=altered)

        return accepts

    # -------------------------------------------------------------------- ordre

    def sequence(self, session: Session, ranked: list[Pick], count: int) -> list[Pick]:
        """Une version par chanson, et jamais deux fois le même artiste de près."""
        chosen: list[Pick] = []
        every = FURTHER[session.discovery]
        # Le deuxième quart du classement : encore des voisins, mais pas les plus évidents.
        further = {p.video["id"] for p in ranked[len(ranked) // 4 : len(ranked) // 2]}
        # On vient d'écouter les artistes de départ : ils ne reviennent pas tout de suite.
        starts = [j.artist for j in session.judged if j.verdict == "depart"]
        artists = [text.artist_names(artist) for artist in (*starts, *(artist for artist, _ in session.played))]
        rest = list(ranked)
        while rest and len(chosen) < count:
            recent = {name for names in artists[-APART:] for name in names}
            apart = [p for p in rest if recent.isdisjoint(text.artist_names(p.video["artist"]))] or rest[:1]
            # Compté depuis le début de l'écoute : recalculer la suite ne déplace pas la découverte à venir.
            due = every and (len(session.played) + len(chosen) + 1) % every == 0
            surprise = next((p for p in apart if p.video["id"] in further), None) if due else None
            pick = surprise or apart[0]
            pick.discovery = surprise is not None
            chosen.append(pick)
            artists.append(text.artist_names(pick.video["artist"]))
            name = text.song_name(pick.video["title"])
            rest = [p for p in rest if not text.same_song(name, text.song_name(p.video["title"]))]
        return chosen


def by_energy(ranked: list[Pick], energies: list[float | None], intensity: str) -> list[Pick]:
    """Reclasse d'après l'intensité voulue : plus un titre en est loin, plus il recule."""
    low, high = INTENSITY[intensity]

    def fit(energy: float | None) -> float:
        if energy is None:
            return UNMEASURED
        return max(0.1, 1 - 2.5 * max(low - energy, energy - high, 0.0))

    return sorted((replace(p, score=p.score * fit(e)) for p, e in zip(ranked, energies)), key=lambda p: -p.score)


def _weight(judged: Judged) -> float:
    """Une découverte passée ne dit rien du reste : on l'avait proposée pour voir."""
    return 0.0 if judged.discovery and judged.verdict == "passe" else VERDICTS[judged.verdict]


def _prefer_new(picks: list[Pick], session: Session) -> None:
    """Fait reculer ce que la personne connaît déjà."""
    met = [*session.known, *session.played, *((j.artist, j.title) for j in session.judged)]
    artists = {name for artist, _ in met for name in text.artist_names(artist)}
    songs = {text.song_name(title) for _, title in session.known}
    for pick in picks:
        if not artists.isdisjoint(text.artist_names(pick.video["artist"])):
            pick.score *= KNOWN_SONG if text.song_name(pick.video["title"]) in songs else KNOWN_ARTIST


def _anchors(judged: list[Judged]) -> list[Judged]:
    """Titres dont on suit les voisins : ceux de départ, puis les derniers adorés."""
    starts = [j for j in judged if j.verdict == "depart"]
    # Une découverte aimée ouvre sa direction.
    loved = [j for j in judged if j.verdict == "adore" or (j.discovery and j.verdict == "aime")]
    room = max(ANCHORS // 2, ANCHORS - len(starts))
    kept = starts[: ANCHORS - min(room, len(loved))] + loved[-room:]
    return kept or judged[-ANCHORS:]


def present(pick: Pick, track: dict[str, Any]) -> dict[str, Any]:
    """Ce qu'il faut pour afficher et jouer un titre."""
    return {
        "id": track["id"], "title": track["title"], "artist": track["artist"], "album": track["album"],
        "cover": track["cover"], "link": track["link"], "duration": track["duration"], "isrc": track["isrc"],
        "has_preview": bool(track["preview"]), "video": pick.video["id"], "near": pick.near,
        "discovery": pick.discovery,
    }
