"""YouTube Music : la radio d'un titre dit avec quoi les gens l'écoutent. API non officielle, sans compte.

Deux titres dont les radios se recoupent sont écoutés par les mêmes personnes, même s'ils ne se citent pas.
"""

from __future__ import annotations

import asyncio
import locale
import math
import re
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import partial
from typing import Any

import httpx

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting
from ..text import artist_names, is_altered, is_remake, same_artist, same_song, song_name, speed_change

Video = dict[str, Any]

KEEP = 7 * DAY
TIMEOUT = 6  # secondes pour un appel
PAUSE = 60  # secondes sans rien demander après une panne : la recherche passe tout de suite aux autres sources
PATIENCE = 12  # secondes pour une série de radios : on fait avec celles qui sont arrivées
PARALLEL = 16  # appels simultanés
NEAR = 12  # premiers titres cités, dont on suit aussi la radio
WIDTH = 45  # titres dont on compare la radio à celle du départ
ALIKE = 0.07  # recoupement moyen à partir duquel des titres forment un même groupe
FULL = 0.45  # recoupement à partir duquel deux titres ont à peu près le même public

_DATE = re.compile(r"\d{1,2}(?:er)? [^\W\d]+\.? \d{4}|il y a .+|(?:diffusé|première).*|\d.*\bvues?", re.I)


def key(video: Video) -> str:
    """Une chanson chez un artiste, toutes versions confondues."""
    return f"{artist_names(video['artist'])[0]}|{song_name(video['title'])}"


@dataclass
class Zone:
    """Ce que les radios disent d'un titre de départ."""

    video: Video
    same: set[str]  # ses mises en ligne
    listened: dict[str, float]  # chansons écoutées avec lui
    cited: dict[str, float]  # vidéos citées par sa radio et par celles de ses voisins
    videos: dict[str, Video]


class Radios:
    def __init__(self, http: Http, cache: Cache, enabled: bool = True):
        self.http, self.cache, self.enabled = http, cache, enabled
        self._slots = asyncio.Semaphore(PARALLEL)
        self._opening = threading.Lock()
        self._client: Any = None
        self._paused_until = 0.0

    # ------------------------------------------------------------------- appels

    def _open(self) -> Any:
        with self._opening:
            if self._client is None:
                import requests
                from ytmusicapi import YTMusic

                class Adapter(requests.adapters.HTTPAdapter):
                    """Un seul contexte TLS : requests relit sinon tous les certificats à chaque connexion (0,2 s de calcul)."""

                    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
                        super().init_poolmanager(*args, ssl_context=httpx.create_ssl_context(), **kwargs)

                    def cert_verify(self, conn: Any, *_: Any) -> None:
                        conn.cert_reqs = "CERT_REQUIRED"

                session = requests.Session()
                session.mount("https://", Adapter(pool_maxsize=PARALLEL))
                session.request = partial(session.request, timeout=TIMEOUT)  # type: ignore[method-assign]
                before = locale.setlocale(locale.LC_ALL)
                try:
                    self._client = YTMusic(language="fr", location="FR", requests_session=session)
                finally:
                    locale.setlocale(locale.LC_ALL, before)  # la librairie change celle de tout le programme
            return self._client

    def _search(self, query: str) -> list[dict[str, Any]]:
        return self._open().search(query, filter="songs", limit=20)

    def _radio(self, video_id: str) -> list[dict[str, Any]]:
        return self._open().get_watch_playlist(videoId=video_id, radio=True, limit=50)["tracks"]

    async def _call(self, work: Callable[[str], list[dict[str, Any]]], value: str) -> list[Video]:
        """La librairie est synchrone : chaque appel part dans un fil à part."""
        if time.monotonic() < self._paused_until:
            raise SourceError("radios", "en panne il y a un instant")
        error = "erreur inconnue"
        for attempt in range(2):
            if attempt:
                await asyncio.sleep(0.5)
            async with self._slots:
                try:
                    rows = await asyncio.to_thread(work, value)
                except Exception as exc:  # YouTube a changé quelque chose, ou ne répond pas : même conséquence ici
                    if "No content" in str(exc):
                        return []  # vidéo sans radio
                    error = f"injoignable ({type(exc).__name__})"
                    continue
            with expecting("radios"):
                videos = [v for row in rows if (v := _slim(row))]
            self.http.mark("radios", None)
            return videos
        self.http.mark("radios", error)
        if work == self._search:  # une radio peut manquer à une vidéo, pas la recherche
            self._paused_until = time.monotonic() + PAUSE
        raise SourceError("radios", error)

    async def search(self, query: str) -> list[Video]:
        return await self.cache.remember(
            "yt_search", " ".join(query.lower().split()), KEEP, lambda: self._call(self._search, query)
        )

    async def radio(self, video_id: str) -> list[Video]:
        """Les 50 titres que YouTube Music enchaîne après celui-ci."""

        async def produce() -> list[Video]:
            return [v for v in await self._call(self._radio, video_id) if v["id"] != video_id]

        return await self.cache.remember("yt_radio", video_id, KEEP, produce, discovery=True)

    def _playlist(self, playlist_id: str) -> list[dict[str, Any]]:
        found = self._open().get_playlist(playlist_id, limit=100)
        return [{"playlist": found.get("title") or ""}, *found["tracks"]]

    async def playlist(self, playlist_id: str, most: int) -> tuple[str, list[Video]]:
        """Nom et titres d'une playlist publique, sans la garder : elle peut changer."""
        async with self._slots:
            try:
                head, *rows = await asyncio.to_thread(self._playlist, playlist_id)
            except Exception as exc:  # la librairie lève des erreurs variées quand la playlist est privée ou absente
                raise SourceError("youtube", f"playlist illisible ({type(exc).__name__})", 404) from None
        videos = [v for row in rows if (v := _slim(row))]
        for video in videos:
            if _DATE.fullmatch(video["artist"]):
                video["artist"] = ""  # vidéo ordinaire : la librairie prend sa date de mise en ligne pour un artiste
        return head["playlist"], videos

    async def _several(self, ids: list[str]) -> dict[str, list[Video]]:
        """Quelques radios absentes ne gênent pas. Si plus de la moitié échouent, la source est en panne.

        Une radio en retard n'est pas un échec : sur un serveur qui démarre, des dizaines sont demandées à la fois.
        """
        tasks = {i: asyncio.create_task(self.radio(i)) for i in dict.fromkeys(ids)}
        if not tasks:
            return {}
        try:
            await asyncio.wait(tasks.values(), timeout=PATIENCE)
            done = {i: t for i, t in tasks.items() if t.done()}
            found = {i: t.result() for i, t in done.items() if not t.exception()}
        finally:
            for task in tasks.values():
                task.cancel()
        if not found or len(found) * 2 < len(done):
            raise SourceError("radios", "trop peu de réponses")
        return found

    # ---------------------------------------------------------------- proximité

    async def locate(self, artist: str, title: str, duration: int = 0) -> Video | None:
        """La vidéo d'un titre connu d'ailleurs."""
        wanted, speed = set(song_name(title).split()), speed_change(title)
        found: list[tuple[float, Video]] = []
        for place, video in enumerate(await self.search(f"{artist} {title}")):
            words = set(song_name(video["title"]).split())
            common = len(wanted & words) / max(1, len(wanted | words))
            gap = abs(video["duration"] - duration) if duration and video["duration"] else 99
            by_artist = same_artist(video["artist"], artist)
            # Artiste écrit autrement (« KoЯn », « 大貫妙子 ») : la durée doit alors tomber juste.
            if common >= 0.6 and (by_artist or gap <= 3) or by_artist and gap <= 2:
                same_speed = speed_change(video["title"]) == speed
                found.append((common + 0.5 * by_artist + 0.5 * same_speed + 0.3 * (gap <= 3) - 0.01 * place, video))
        return max(found, key=lambda f: f[0])[1] if found else None

    async def around(self, artist: str, title: str, duration: int = 0, video_id: str | None = None) -> Zone | None:
        """Ce qu'on écoute avec un titre, ou None si YouTube Music ne le connaît pas. `video_id` : sa vidéo, si on l'a."""
        if video_id:
            start: Video | None = {"id": video_id, "title": title, "artist": artist, "duration": duration}
        else:
            start = await self.locate(artist, title, duration)
        if start is None:
            return None
        name, speed = song_name(start["title"]), speed_change(start["title"])
        own, *found = await asyncio.gather(
            self.radio(start["id"]), self.search(f"{artist} {title}"), self.search(f"{name} {speed}".strip())
        )
        others = list({
            v["id"]: v for v in (*found[0], *found[1])
            if v["id"] != start["id"] and song_name(v["title"]) == name and speed_change(v["title"]) == speed
        }.values())[:4]
        # Un titre ralenti au nom assez long n'a pas d'homonyme : ses mises en ligne se valent. Ailleurs, on ne
        # garde que celles dont la radio ressemble à la sienne.
        certain = speed == "slowed" and len(name.split()) >= 3
        known = {key(v) for v in own}
        # Les voisins probables sont demandés en même temps, pour ne pas les attendre ensuite.
        radios, _ = await asyncio.gather(self._several([v["id"] for v in others]), self._several([v["id"] for v in own[:NEAR]]))
        others = [v for v in others if v["id"] in radios and (certain or len(known & {key(r) for r in radios[v["id"]]}) >= 5)]

        videos: dict[str, Video] = {}
        cited: defaultdict[str, float] = defaultdict(float)
        listened: defaultdict[str, float] = defaultdict(float)

        def cite(radio: list[Video], weight: float) -> None:
            for place, video in enumerate(radio):
                videos.setdefault(video["id"], video)
                cited[video["id"]] += weight / math.log2(place + 3)

        for share, radio in ((1.0, own), *((0.5, radios[v["id"]]) for v in others)):
            cite(radio, 2 * share)
            # YouTube complète les radios peu écoutées avec des tubes du pays : seule la radio du titre exact fait foi.
            if share == 1 or certain:
                for song, value in _vector(radio).items():
                    listened[song] += share * value
        if not listened:
            return None
        first = sorted(cited, key=lambda i: -cited[i])[:NEAR]
        weights = {i: cited[i] for i in first}
        for i, radio in (await self._several(first)).items():
            cite(radio, 0.175 * weights[i])
        listened[key(start)] = 1.0
        return Zone(start, {key(start), *(key(v) for v in others)}, dict(listened), dict(cited), videos)

    async def compare(
        self, zones: list[Zone | None], accepts: Callable[[Video], bool], width: int = WIDTH, *, same_speed: bool = True
    ) -> list[tuple[Video, dict[int, float]]]:
        """Vidéos proches des titres de départ, avec leur proximité (0 à 1) à chacun.

        `same_speed` : faire reculer les titres ralentis quand le départ ne l'est pas, et l'inverse.
        """
        known = {n: zone for n, zone in enumerate(zones) if zone}
        starts = [song_name(zone.video["title"]) for zone in known.values()]
        videos: dict[str, Video] = {}
        for zone in known.values():
            ranked = sorted(zone.cited, key=lambda i: -zone.cited[i])
            usable = (
                zone.videos[i] for i in ranked
                if accepts(zone.videos[i]) and not any(same_song(song_name(zone.videos[i]["title"]), s) for s in starts)
            )
            for _, video in zip(range(math.ceil(width / len(known))), usable):
                videos.setdefault(video["id"], video)
        vectors = await self.vectors(list(videos.values()))
        counts, rarity = _rarity(vectors.values())
        kept = [i for i in vectors if not _is_filler(videos[i], counts)]

        near: dict[str, dict[int, float]] = {i: {} for i in kept}
        for n, zone in known.items():
            shared = {i: _cosine(zone.listened, vectors[i], rarity) for i in kept}
            top, most = max(shared.values(), default=0), max(zone.cited.values())
            speed, artist = speed_change(zone.video["title"]), artist_names(zone.video["artist"])[0]
            for i in kept:
                if not shared[i]:
                    continue
                back = max(vectors[i].get(song, 0.0) for song in zone.same)
                # Parts réglées sur 948 titres notés un par un, pour 45 titres de départ.
                value = 0.66 * shared[i] + top * (0.13 * zone.cited.get(i, 0.0) / most + 0.21 * min(1.0, 2 * back))
                if same_speed and speed_change(videos[i]["title"]) != speed:
                    value *= 0.6
                if artist_names(videos[i]["artist"])[0] == artist:
                    value *= 0.75  # on connaît déjà l'artiste de départ : ses autres titres passent après les découvertes
                near[i][n] = round(math.sqrt(math.tanh(value / FULL)), 4)
        found = [(videos[i], links) for i, links in near.items() if links]
        return sorted(found, key=lambda f: -sum(f[1].values()))

    async def unaltered(self, videos: list[Video]) -> list[Video | None]:
        """Chaque titre à sa vitesse normale, chez le même artiste. None s'il n'existe que ralenti ou accéléré."""

        async def one(video: Video) -> Video | None:
            if not is_altered(video["title"]):
                return video
            artist, name = artist_names(video["artist"])[0], song_name(video["title"])
            try:
                found = await self.search(f"{artist} {name}")
            except SourceError:
                return None
            return next((
                v for v in found
                if not is_altered(v["title"]) and song_name(v["title"]) == name and same_artist(v["artist"], video["artist"])
            ), None)

        return await asyncio.gather(*(one(v) for v in videos))

    async def likeness(self, videos: list[Video], others: list[str]) -> dict[str, list[float]]:
        """À quel point chaque vidéo partage son public (0 à 1) avec chacune des `others`. Sans radio, 0."""
        if not videos or not others:
            return {v["id"]: [] for v in videos}
        try:
            theirs = await self._several(others)
        except SourceError:
            theirs = {}
        vectors = await self.vectors(videos)
        compared = {i: _vector(radio) for i, radio in theirs.items()}
        _, rarity = _rarity(vectors.values())
        return {
            v["id"]: [
                math.tanh(_cosine(compared[o], vectors[v["id"]], rarity) / FULL) if o in compared and v["id"] in vectors else 0.0
                for o in others
            ]
            for v in videos
        }

    # ------------------------------------------------------------ longues listes

    async def vectors(self, videos: list[Video]) -> dict[str, dict[str, float]]:
        """Ce qu'on écoute avec chacun. Un titre fait partie de ce qu'on écoute avec lui."""
        radios = await self._several([v["id"] for v in videos])
        return {v["id"]: _vector(radios[v["id"]]) | {key(v): 1.0} for v in videos if radios.get(v["id"])}

    async def like_group(
        self, group: list[Video], accepts: Callable[[Video], bool], width: int
    ) -> list[tuple[Video, list[float]]]:
        """Titres que citent les radios d'un groupe, avec leur proximité (0 à 1) à chacun de ses titres."""
        radios = await self._several([v["id"] for v in group])
        starts = [song_name(v["title"]) for v in group]
        cited: Counter[str] = Counter()
        videos: dict[str, Video] = {}
        for radio in radios.values():
            for place, video in enumerate(radio):
                videos.setdefault(video["id"], video)
                cited[video["id"]] += 1 / math.log2(place + 3)
        chosen: list[Video] = []
        for i, _ in cited.most_common():
            if accepts(videos[i]) and not any(same_song(song_name(videos[i]["title"]), s) for s in starts):
                chosen.append(videos[i])
                if len(chosen) == width:
                    break
        vectors = await self.vectors(chosen)
        own = {i: _vector(radio) | {key(v): 1.0} for v in group if (radio := radios.get(i := v["id"]))}
        counts, rarity = _rarity([*vectors.values(), *own.values()])
        return [
            (v, [math.tanh(_cosine(own[g["id"]], vectors[v["id"]], rarity) / FULL) if g["id"] in own else 0.0 for g in group])
            for v in chosen if v["id"] in vectors and not _is_filler(v, counts)
        ]


def _slim(row: dict[str, Any]) -> Video | None:
    artists = ", ".join(a["name"].strip() for a in row.get("artists") or [] if (a.get("name") or "").strip())
    if not (row.get("videoId") and row.get("title") and artists):
        return None
    # « Kørix - Noctis Dominus » mis en ligne par Kørix : l'artiste est déjà connu.
    owner = re.escape(artists.split(", ")[0])
    title = re.sub(rf"^{owner}\s+-\s+|\s+-\s+{owner}$", "", row["title"], flags=re.I) or row["title"]
    clock = [int(part) for part in str(row.get("length") or row.get("duration") or "").split(":") if part.isdigit()]
    return {
        "id": row["videoId"], "title": title, "artist": artists,
        "duration": sum(value * 60**rank for rank, value in enumerate(reversed(clock))),
    }


def _vector(radio: list[Video]) -> dict[str, float]:
    """Une radio vue comme un vecteur de chansons : les premières comptent plus."""
    vector: dict[str, float] = {}
    for place, video in enumerate(radio):
        vector.setdefault(key(video), 1 / math.log2(place + 3))
    return vector


def _rarity(vectors: Iterable[dict[str, float]]) -> tuple[Counter[str], dict[str, float]]:
    """Dans combien de radios passe chaque chanson, et ce qu'elle pèse : un tube présent partout ne dit rien."""
    vectors = list(vectors)
    counts = Counter(song for vector in vectors for song in vector)
    size = len(vectors) + 1
    return counts, defaultdict(lambda: math.log(1 + size), {s: math.log(1 + size / (1 + n)) for s, n in counts.items()})


def tastes(vectors: list[dict[str, float]]) -> list[int]:
    """Numéro du groupe de chaque titre : deux titres vont ensemble quand leurs radios se recoupent.

    On réunit les deux groupes les plus proches en moyenne, tant qu'ils ont assez en commun. Moins de trois titres : un groupe.
    """
    if len(vectors) < 3:
        return [0] * len(vectors)
    _, rarity = _rarity(vectors)
    near = [[_cosine(a, b, rarity) for b in vectors] for a in vectors]
    groups = [[n] for n in range(len(vectors))]
    while len(groups) > 1:
        shared, a, b = max(
            (sum(near[i][j] for i in p for j in q) / (len(p) * len(q)), a, b)
            for a, p in enumerate(groups) for b, q in enumerate(groups) if a < b
        )
        if shared < ALIKE:
            break
        groups[a] += groups.pop(b)
    groups.sort(key=lambda g: (-len(g), min(g)))
    return [next(n for n, group in enumerate(groups) if i in group) for i in range(len(vectors))]


def _cosine(a: dict[str, float], b: dict[str, float], rarity: dict[str, float]) -> float:
    """Cosinus où une chanson rare compte plus qu'un tube présent dans toutes les radios."""
    common = sum(value * b[song] * rarity[song] ** 2 for song, value in a.items() if song in b)
    if not common:
        return 0.0
    size = lambda v: math.sqrt(sum((value * rarity[song]) ** 2 for song, value in v.items()))  # noqa: E731
    return common / (size(a) * size(b))


def _is_filler(video: Video, counts: Counter[str]) -> bool:
    """Reprise sans intérêt : la même chanson, chez un autre, est au moins trois fois plus citée."""
    artist, name = key(video).split("|", 1)
    if len(name) <= 4 or is_remake(video["title"]):
        return False
    others = [n for song, n in counts.items() if song.endswith(f"|{name}") and not song.startswith(f"{artist}|")]
    return max(others, default=0) >= 3 * counts[f"{artist}|{name}"]
