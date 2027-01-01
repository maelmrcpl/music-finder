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
from .sources.radios import WIDTH, Radios, Video, Zone, tastes

# Un titre adoré compte autant qu'un titre de départ. Passer un titre dit peu de chose : on peut l'aimer et l'avoir trop
# entendu. Le laisser finir aussi : on n'a pas toujours les mains libres.
VERDICTS = {"depart": 1.0, "adore": 1.0, "aime": 0.4, "fini": 0.1, "passe": -0.2, "pas": -1.0}
PRECISE = 6  # titres de départ que l'on étudie un par un ; au-delà, on compare seulement leurs radios
ANCHORS = 60  # titres de départ et adorés suivis au plus
BROAD = 120  # titres comparés pour une longue liste, tous groupes confondus
PER_GROUP = (15, 35)
FAMILIAR = 0.6  # longue liste : ce qu'il reste du score d'un artiste qui y est déjà
OTHER_SPEED = 0.6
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
    group: int = 0  # goût auquel il se rattache, parmi ceux des titres de départ
    discovery: bool = False


# Un titre trouvé, ses liens pondérés avec les titres de départ, et son groupe.
Found = tuple[Video, list[tuple[float, Judged]], int]


@dataclass
class Ranking:
    picks: list[Pick]  # du plus au moins prometteur
    turns: list[int]  # groupe à servir à chacune des prochaines places


class Unknown(Exception):
    """YouTube Music ne connaît aucun des titres de départ."""


class Endless:
    def __init__(self, radios: Radios):
        self.radios = radios

    async def next(self, session: Session, count: int) -> list[Pick]:
        """Les `count` prochains titres, dans l'ordre."""
        return self.sequence(session, await self.ranked(session, count), count)

    async def ranked(self, session: Session, count: int, width: int | None = None) -> Ranking:
        """Titres pas encore entendus. `width` : seulement les mieux placés."""
        anchors = _anchors(session.judged)
        ranking = await self._ranked(session, anchors, count)
        if len(ranking.picks) < count:
            # Le voisinage est épuisé : on repart aussi de ce qui a été écouté sans déplaire.
            more = [j for j in session.judged if j not in anchors and j.verdict != "pas"][-2 * PRECISE:]
            if more:
                ranking = await self._ranked(session, [*anchors, *more], count)
        if session.fresh:
            _prefer_new(ranking.picks, session)
        ranking.picks.sort(key=lambda p: -p.score)
        if session.slowed == "non":
            # Une recherche par titre à remplacer : seuls les mieux placés ont une chance d'être joués.
            picks = _best(ranking.picks, width or 5 * count)
            normal = await self.radios.unaltered([p.video for p in picks])
            ranking.picks = [replace(p, video=video) for p, video in zip(picks, normal) if video]
        elif width:
            ranking.picks = _best(ranking.picks, width)
        return ranking

    # --------------------------------------------------------------- classement

    async def _ranked(self, session: Session, anchors: list[Judged], count: int) -> Ranking:
        work = self._one_by_one if len(anchors) <= PRECISE else self._by_groups
        found, turns = await work(session, anchors, count)
        others = [j for j in session.judged if j not in anchors and j.video]
        likeness = await self.radios.likeness([video for video, _, _ in found], [j.video for j in others])
        picks = []
        for video, links, group in found:
            likes = [_weight(j) * value for j, value in zip(others, likeness[video["id"]])]
            # Le lien le plus fort d'abord : une moyenne mélangerait des goûts différents.
            good = sorted([*(value for value, _ in links), *(x for x in likes if x > 0)], reverse=True)
            bad = max((-x for x in likes if x < 0), default=0.0)
            score = good[0] + SUPPORT * sum(good[1:4]) / 3 - AGAINST * bad
            picks.append(Pick(video, score, max(links, key=lambda link: link[0])[1].title, group))
        return Ranking(picks, turns)

    async def _one_by_one(self, session: Session, anchors: list[Judged], count: int) -> tuple[list[Found], list[int]]:
        """Peu de titres de départ : chacun est étudié avec les radios de ses voisins."""
        found = await self._zones(anchors)
        if not any(found):
            raise Unknown
        kept = [(a, z) for a, z in zip(anchors, found) if z]
        zones = [z for _, z in kept]
        groups = tastes([z.listened for z in zones])
        near = await self.radios.compare(
            zones, self._accepts(session), WIDTH * len(zones), same_speed=session.slowed == "pareil"
        )
        result = []
        for video, links in near:
            # Les proximités affichées sont adoucies par une racine : le carré rend les écarts comparables.
            weighed = {n: _weight(kept[n][0]) * value**2 for n, value in links.items()}
            best = max(weighed, key=weighed.get)
            result.append((video, [(value, kept[n][0]) for n, value in weighed.items()], groups[best]))
        return result, _turns([a for a, _ in kept], groups, len(session.played), count)

    async def _by_groups(self, session: Session, anchors: list[Judged], count: int) -> tuple[list[Found], list[int]]:
        """Longue liste : on repère les goûts qu'elle réunit, puis on cherche autour de chacun."""
        located = await asyncio.gather(*(self._video(a) for a in anchors))
        vectors = await self.radios.vectors([v for v in located if v])
        kept = [(a, v) for a, v in zip(anchors, located) if v and v["id"] in vectors]
        if not kept:
            raise Unknown
        groups = tastes([vectors[v["id"]] for _, v in kept])
        turns = _turns([a for a, _ in kept], groups, len(session.played), count)
        served = sorted(set(turns))  # les autres groupes attendent leur tour
        width = min(PER_GROUP[1], max(PER_GROUP[0], BROAD // len(served)))
        accepts = self._accepts(session)
        lists = await asyncio.gather(*(
            self.radios.like_group([v for (_, v), g in zip(kept, groups) if g == group], accepts, width) for group in served
        ), return_exceptions=True)
        failures = [f for f in lists if isinstance(f, BaseException)]
        if failures and (len(failures) == len(lists) or not all(isinstance(f, SourceError) for f in failures)):
            raise failures[0]
        lists = [[] if isinstance(f, BaseException) else f for f in lists]  # un goût sans réponse attend la fois suivante
        familiar = {name for a in anchors if a.verdict == "depart" for name in text.artist_names(a.artist)[:1]}
        result: dict[str, Found] = {}
        for group, found in zip(served, lists):
            members = [a for (a, _), g in zip(kept, groups) if g == group]
            speeds = {text.speed_change(a.title) for a in members}
            for video, near in found:
                share = FAMILIAR if text.artist_names(video["artist"])[0] in familiar else 1.0
                if session.slowed == "pareil" and text.speed_change(video["title"]) not in speeds:
                    share *= OTHER_SPEED
                links = [(share * _weight(a) * value, a) for a, value in zip(members, near)]
                known = result.get(video["id"])
                if known is None or max(v for v, _ in links) > max(v for v, _ in known[1]):
                    result[video["id"]] = (video, links, group)
        return list(result.values()), turns

    async def _video(self, judged: Judged) -> Video | None:
        if judged.video:
            return {"id": judged.video, "title": judged.title, "artist": judged.artist, "duration": judged.duration}
        try:
            return await self.radios.locate(judged.artist, judged.title, judged.duration)
        except SourceError:
            return None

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

    def sequence(self, session: Session, ranking: Ranking, count: int) -> list[Pick]:
        """Une version par chanson, jamais deux fois le même artiste de près, et chaque goût à son tour."""
        chosen: list[Pick] = []
        every = FURTHER[session.discovery]
        # Le deuxième quart du classement : encore des voisins, mais pas les plus évidents.
        further = set()
        for group in {p.group for p in ranking.picks}:
            mine = [p.video["id"] for p in ranking.picks if p.group == group]
            further.update(mine[len(mine) // 4 : len(mine) // 2])
        # On vient d'écouter les artistes de départ : ils ne reviennent pas tout de suite.
        starts = [j.artist for j in session.judged if j.verdict == "depart"]
        artists = [text.artist_names(artist) for artist in (*starts, *(artist for artist, _ in session.played))]
        rest = list(ranking.picks)
        while rest and len(chosen) < count:
            recent = {name for names in artists[-APART:] for name in names}
            apart = [p for p in rest if recent.isdisjoint(text.artist_names(p.video["artist"]))] or rest[:1]
            turn = ranking.turns[min(len(chosen), len(ranking.turns) - 1)]
            apart = [p for p in apart if p.group == turn] or apart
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


def by_energy(picks: list[Pick], energies: list[float | None], intensity: str) -> list[Pick]:
    """Reclasse d'après l'intensité voulue : plus un titre en est loin, plus il recule."""
    low, high = INTENSITY[intensity]

    def fit(energy: float | None) -> float:
        if energy is None:
            return UNMEASURED
        return max(0.1, 1 - 2.5 * max(low - energy, energy - high, 0.0))

    return sorted((replace(p, score=p.score * fit(e)) for p, e in zip(picks, energies)), key=lambda p: -p.score)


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
    starts = [j for j in judged if j.verdict == "depart"][:ANCHORS]
    # Une découverte aimée ouvre sa direction.
    loved = [j for j in judged if j.verdict == "adore" or (j.discovery and j.verdict == "aime")]
    return [*starts, *loved[max(0, len(starts) + len(loved) - ANCHORS):]] or judged[-PRECISE:]


def _turns(anchors: list[Judged], groups: list[int], start: int, count: int) -> list[int]:
    """Groupe servi à chaque place à venir, à proportion de sa taille. `start` : titres déjà joués."""
    shares = [0.0] * (max(groups) + 1)
    for anchor, group in zip(anchors, groups):
        shares[group] += max(0.1, _weight(anchor))
    credit, turns = [0.0] * len(shares), []
    for _ in range(start + count):
        credit = [c + share / sum(shares) for c, share in zip(credit, shares)]
        turn = credit.index(max(credit))
        credit[turn] -= 1
        turns.append(turn)
    return turns[start:]


def _best(picks: list[Pick], width: int) -> list[Pick]:
    """Les mieux placés, autant dans chaque groupe."""
    groups = {p.group for p in picks}
    kept = {p.video["id"] for g in groups for p in [p for p in picks if p.group == g][: -(-width // len(groups))]}
    return [p for p in picks if p.video["id"] in kept]


def present(pick: Pick, track: dict[str, Any]) -> dict[str, Any]:
    """Ce qu'il faut pour afficher et jouer un titre."""
    return {
        "id": track["id"], "title": track["title"], "artist": track["artist"], "album": track["album"],
        "cover": track["cover"], "link": track["link"], "duration": track["duration"], "isrc": track["isrc"],
        "has_preview": bool(track["preview"]), "video": pick.video["id"], "near": pick.near,
        "discovery": pick.discovery,
    }
