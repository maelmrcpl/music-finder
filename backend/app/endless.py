"""Mode infini : la suite d'une écoute, recalculée après chaque avis.

Le serveur ne retient rien de la personne : le navigateur envoie ses titres de départ, ses avis et ce qui a été joué,
et reçoit les prochains titres.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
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


@dataclass
class Judged:
    """Un titre de départ, ou un titre joué et ce qu'on en a pensé."""

    artist: str
    title: str
    verdict: str
    duration: int = 0
    video: str | None = None


@dataclass
class Session:
    judged: list[Judged]
    played: list[tuple[str, str]] = field(default_factory=list)  # (artiste, titre), du plus ancien au plus récent
    avoid: list[tuple[str, str]] = field(default_factory=list)  # trop entendus en ce moment


@dataclass
class Pick:
    video: Video
    score: float
    near: str  # titre de départ ou adoré dont il est le plus proche


class Unknown(Exception):
    """YouTube Music ne connaît aucun des titres de départ."""


class Endless:
    def __init__(self, radios: Radios):
        self.radios = radios

    async def next(self, session: Session, count: int) -> list[Pick]:
        """Les `count` prochains titres, dans l'ordre."""
        return self._sequence(session, await self._ranked(session), count)

    # --------------------------------------------------------------- classement

    async def _ranked(self, session: Session) -> list[Pick]:
        """Titres pas encore entendus, du plus au moins prometteur."""
        anchors = _anchors(session.judged)
        zones = await self._zones(anchors)
        if not any(zones):
            raise Unknown
        anchors, zones = zip(*((a, z) for a, z in zip(anchors, zones) if z))
        found = await self.radios.compare(list(zones), self._accepts(session), WIDTH * len(zones))
        others = [j for j in session.judged if j not in anchors and j.video]
        likeness = await self.radios.likeness([v for v, _ in found], [j.video for j in others])

        picks = []
        for video, near in found:
            # Les proximités affichées sont adoucies par une racine : le carré rend les écarts comparables.
            links = {n: VERDICTS[anchors[n].verdict] * value**2 for n, value in near.items()}
            likes = [VERDICTS[j.verdict] * value for j, value in zip(others, likeness[video["id"]])]
            # Le lien le plus fort d'abord : une moyenne mélangerait des goûts différents.
            good = sorted([*links.values(), *(x for x in likes if x > 0)], reverse=True)
            bad = max((-x for x in likes if x < 0), default=0.0)
            score = good[0] + SUPPORT * sum(good[1:4]) / 3 - AGAINST * bad
            picks.append(Pick(video, score, anchors[max(links, key=links.get)].title))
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
        altered = any(text.speed_change(j.title) for j in session.judged if VERDICTS[j.verdict] >= 1)
        heard: dict[str, bool] = {}

        def accepts(video: Video) -> bool:
            name = text.song_name(video["title"])
            if name not in heard:
                heard[name] = name in names or any(text.same_song(name, other) for other in names)
            return not heard[name] and not text.is_imitation(video["artist"], video["title"], speed_allowed=altered)

        return accepts

    # -------------------------------------------------------------------- ordre

    def _sequence(self, session: Session, ranked: list[Pick], count: int) -> list[Pick]:
        """Une version par chanson, et jamais deux fois le même artiste de près."""
        chosen: list[Pick] = []
        # On vient d'écouter les artistes de départ : ils ne reviennent pas tout de suite.
        starts = [j.artist for j in session.judged if j.verdict == "depart"]
        artists = [text.artist_names(artist) for artist in (*starts, *(artist for artist, _ in session.played))]
        rest = list(ranked)
        while rest and len(chosen) < count:
            recent = {name for names in artists[-APART:] for name in names}
            pick = next((p for p in rest if recent.isdisjoint(text.artist_names(p.video["artist"]))), rest[0])
            chosen.append(pick)
            artists.append(text.artist_names(pick.video["artist"]))
            name = text.song_name(pick.video["title"])
            rest = [p for p in rest if not text.same_song(name, text.song_name(p.video["title"]))]
        return chosen


def _anchors(judged: list[Judged]) -> list[Judged]:
    """Titres dont on suit les voisins : ceux de départ, puis les derniers adorés."""
    starts = [j for j in judged if j.verdict == "depart"]
    loved = [j for j in judged if j.verdict == "adore"]
    room = max(ANCHORS // 2, ANCHORS - len(starts))
    kept = starts[: ANCHORS - min(room, len(loved))] + loved[-room:]
    return kept or judged[-ANCHORS:]


def present(pick: Pick, track: dict[str, Any]) -> dict[str, Any]:
    """Ce qu'il faut pour afficher et jouer un titre."""
    return {
        "id": track["id"], "title": track["title"], "artist": track["artist"], "album": track["album"],
        "cover": track["cover"], "link": track["link"], "duration": track["duration"], "isrc": track["isrc"],
        "has_preview": bool(track["preview"]), "video": pick.video["id"], "near": pick.near,
    }
