"""Écoute intégrale : retrouve chaque titre chez les services dont le lecteur officiel peut s'intégrer au site.

Rien n'est téléchargé ni relayé par le serveur : il ne donne que des identifiants, et chaque service joue
le titre dans son propre lecteur. Les vidéos viennent des radios de YouTube Music, sinon de Wikidata et de
MusicBrainz (données libres), puis de l'API officielle si une clé est configurée.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
import time
from collections import Counter
from collections.abc import Coroutine
from typing import Any

from .accounts import Store, StoreError
from .cache import MISSING, Cache
from .config import DAY
from .http import Http, SourceError, expecting
from .sources.deezer import ELSEWHERE, Deezer
from .sources.links import matches_video, parse_link
from .sources.listenbrainz import ListenBrainz
from .sources.musicbrainz import MusicBrainz
from .sources.radios import Radios
from .sources.reccobeats import ReccoBeats
from .sources.spotify import SpotifyCatalog
from .sources.wikidata import Wikidata
from .text import versions

log = logging.getLogger("music-finder")

MAX_VIDEOS = 3
KEEP = 29 * DAY  # YouTube permet 30 jours ; l'hébergeur peut garder nos réponses un jour de plus
RETRY = 3 * DAY  # vidéo introuvable : on la recherche de nouveau après ce délai
PATIENCE = 6.0  # secondes avant de répondre sans vidéo : quelqu'un attend devant le lecteur
SHARE = 25  # recherches YouTube par visiteur et par jour, sur les 100 du site
PAUSE = 3600  # quota de YouTube épuisé : inutile de redemander avant une heure


RESPITE = 20  # secondes sans interroger la correspondance Spotify après une panne
OUTAGE = 300  # source en panne : on redemande vite


class Postponed(SourceError):
    """Refus propre à ce visiteur ou à cet instant : il ne dit rien du titre, et ne doit pas servir aux autres."""


class FullTracks:
    def __init__(
        self, http: Http, cache: Cache, deezer: Deezer, reccobeats: ReccoBeats, musicbrainz: MusicBrainz,
        *, youtube_key: str = "", store: Store | None = None, radios: Radios | None = None,
        listenbrainz: ListenBrainz | None = None, spotify: SpotifyCatalog | None = None,
    ):
        self.http, self.cache = http, cache
        self.deezer, self.reccobeats, self.musicbrainz = deezer, reccobeats, musicbrainz
        self.wikidata = Wikidata(http, cache)
        self.youtube_key, self.store, self.radios = youtube_key, store, radios
        self.listenbrainz, self.spotify = listenbrainz, spotify
        self._paused_until = 0.0
        self._unmatched_until = 0.0
        self._warming: set[asyncio.Task] = set()
        self._searching: dict[str, asyncio.Task] = {}
        self._asking_musicbrainz = 0
        self._searches: Counter[tuple[int, str]] = Counter()  # (jour, visiteur) -> recherches YouTube

    async def find(self, track_id: int, who: str = "") -> dict[str, Any] | None:
        """Identifiants du titre chez YouTube, Spotify et Deezer. None si le titre n'existe pas.

        `who` : visiteur, pour partager équitablement les recherches YouTube. `complete` : faux si
        une source de vidéos tardait encore. `identified` : faux si l'on n'a pas pu chercher chez Spotify.
        """
        track = await self.deezer.track(track_id, direct=True)
        if track is None:
            return None
        (youtube, complete), others = await asyncio.gather(self._youtube(track, who), self._others(track))
        return {"youtube": youtube, **others, "complete": complete}

    async def known_videos(self, track_id: int) -> list[str]:
        """Vidéos trouvées sans recherche payante. Une liste vide ne veut pas dire que le titre n'en a pas."""
        try:
            track = await self.deezer.track(track_id)
            return (await self._youtube(track, None))[0] if track else []
        except SourceError:
            return []

    async def elsewhere(self, track_id: int) -> dict[str, Any]:
        """Identifiants chez Spotify et Deezer, sans chercher de vidéo. `identified` : faux si une source n'a pas répondu."""
        try:
            track = await self.deezer.track(track_id)
        except SourceError:
            return {"spotify": None, "deezer": None, "identified": False}
        return await self._others(track) if track else {"spotify": None, "deezer": None, "identified": True}

    def learn(self, videos: dict[int, str]) -> None:
        """Retient la vidéo des titres venus des radios : il n'y aura plus à la chercher."""
        self.cache.set_many("radio_video", {str(i): video for i, video in videos.items()}, KEEP)
        saved = self.cache.get_many("full_videos", [self._key(i) for i in videos])
        # Un « introuvable » noté avant de la connaître ne vaut plus.
        self.cache.set_many("full_videos", {key: None for key, old in saved.items() if not old["videos"]}, -1)

    def learned(self, track_id: int) -> str | None:
        video = self.cache.get("radio_video", str(track_id))
        return None if video is MISSING else video

    def prepare(self, artist_ids: list[int]) -> None:
        """Demande d'avance les vidéos des artistes affichés : l'écoute partira sans attendre."""

        self.spawn(self.wikidata.videos(artist_ids))

    def spawn(self, work: Coroutine[Any, Any, Any]) -> asyncio.Task:
        """Travail mené jusqu'au bout même si plus personne ne l'attend : son résultat va dans le cache."""

        def finished(task: asyncio.Task) -> None:
            self._warming.discard(task)
            if not task.cancelled() and (error := task.exception()):
                log.info("Écoute intégrale : %s", error)

        task = asyncio.create_task(work)
        self._warming.add(task)
        task.add_done_callback(finished)
        return task

    async def close(self) -> None:
        tasks = list(self._warming)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ------------------------------------------------------------------ YouTube

    def _key(self, track_id: int) -> str:
        # La clé d'API change ce que l'on peut trouver : l'activer relance les recherches sans résultat.
        return f"{int(bool(self.youtube_key))}|{track_id}"

    async def _youtube(self, track: dict[str, Any], who: str | None) -> tuple[list[str], bool]:
        """Vidéos du titre, et faux si la recherche n'est pas finie : elle continue, et servira la prochaine fois."""
        key = self._key(track["id"])
        saved = self.cache.get("full_videos", key)
        if saved is not MISSING:
            return saved["videos"], saved["complete"]
        slot = key if who is not None else f"{key}|libre"
        task = self._searching.get(slot)  # une seule recherche par titre, même demandée plusieurs fois
        if task is None:
            task = self._searching[slot] = self.spawn(self._search(track, key, who))
            task.add_done_callback(lambda _: self._searching.pop(slot, None))
        if not (await asyncio.wait({task}, timeout=PATIENCE))[0]:
            return [], False
        return task.result()

    async def _search(self, track: dict[str, Any], key: str, who: str | None) -> tuple[list[str], bool]:
        kept = await self._recall(key)
        if kept is not None and (kept[0] or not self.learned(track["id"])):
            videos, seconds = kept
            self.cache.set("full_videos", key, {"videos": videos, "complete": True}, min(seconds, DAY))
            return videos, True
        complete = True  # faux si une source n'a pas répondu : on ne conclut pas à une absence
        postponed = False
        found: list[str] = []
        for search in (
            self._from_radios, self._from_wikidata, self._from_musicbrainz, lambda t: self._from_youtube(t, who)
        ):
            try:
                found, sure = await self._checked(track, await search(track))
                complete &= sure
            except SourceError as exc:
                log.info("Vidéo de %s : %s", track["id"], exc)
                complete = False
                postponed |= isinstance(exc, Postponed)
            if found:
                break
            if postponed:
                break  # MusicBrainz n'a pas pu répondre : pas de recherche payante avant de l'avoir entendu
        if postponed and not found:
            return found, False  # rien à retenir : un autre visiteur, ou un autre moment, fera mieux
        ttl = KEEP if found else RETRY if complete else OUTAGE
        self.cache.set("full_videos", key, {"videos": found, "complete": complete or bool(found)}, ttl)
        if found or (complete and self.youtube_key):  # une absence aussi a coûté une recherche
            self.spawn(self._keep(key, found, ttl))
        return found, complete or bool(found)

    async def _from_radios(self, track: dict[str, Any]) -> list[str]:
        if video := self.learned(track["id"]):
            return [video]
        if track["id"] >= ELSEWHERE:  # absent de Deezer : sa vidéo est son adresse
            return [parse_link(track["link"])[1]]
        if not self.radios or not self.radios.enabled:
            return []
        found = await self.radios.locate(track["artist"], track["title"], track["duration"])
        return [found["id"]] if found else []

    async def _from_wikidata(self, track: dict[str, Any]) -> list[str]:
        if not track["artist_id"]:
            return []
        songs = (await self.wikidata.videos([track["artist_id"]])).get(int(track["artist_id"]), {})
        return self.wikidata.pick(songs, track["title"])

    async def _from_musicbrainz(self, track: dict[str, Any]) -> list[str]:
        if not track["isrc"]:
            return []
        # Un appel par seconde, partagé avec la recherche de titres : on ne s'y met pas en file.
        if self._asking_musicbrainz >= 2:
            raise Postponed("musicbrainz", "trop sollicité")
        self._asking_musicbrainz += 1
        try:
            links = await self.musicbrainz.links_by_isrc(track["isrc"])
        finally:
            self._asking_musicbrainz -= 1
        parsed = (parse_link(link) for link in links)
        return [p[1] for p in parsed if p and p[0] == "youtube"]

    async def _from_youtube(self, track: dict[str, Any], who: str | None) -> list[str]:
        if not self.youtube_key:
            return []
        if who is None:
            raise Postponed("youtube", "recherche payante non demandée")
        today = int(time.time() // DAY)
        if time.time() < self._paused_until:
            raise SourceError("youtube", "quota atteint")
        if self._searches[today, who] >= SHARE:
            raise Postponed("youtube", "part du visiteur atteinte")
        if any(day != today for day, _ in self._searches):
            self._searches.clear()
        self._searches[today, who] += 1
        try:
            data = await self.http.json("youtube", "https://www.googleapis.com/youtube/v3/search", params={
                "part": "snippet", "type": "video", "videoCategoryId": "10", "videoEmbeddable": "true",
                "videoSyndicated": "true", "maxResults": 10, "q": f"{track['artist']} {track['title']}",
            }, headers={"X-Goog-Api-Key": self.youtube_key})
        except SourceError as exc:
            if exc.status in (403, 429) or "quota" in exc.body.lower():
                self._paused_until = time.time() + PAUSE
                log.warning("Recherche YouTube en pause : %s %s", exc, exc.body[:200])
            raise
        with expecting("youtube"):
            return [
                item["id"]["videoId"] for item in data.get("items", [])
                if matches_video(track, html.unescape(item["snippet"]["title"]), html.unescape(item["snippet"]["channelTitle"]))
                and versions(html.unescape(item["snippet"]["title"])) == versions(track["title"])
            ][:MAX_VIDEOS]

    async def _checked(self, track: dict[str, Any], videos: list[str]) -> tuple[list[str], bool]:
        """Vidéos lisibles ici et du bon enregistrement. Faux si l'une d'elles n'a pas pu être vérifiée."""
        details = await asyncio.gather(*(self.video(v) for v in videos[:MAX_VIDEOS]), return_exceptions=True)
        for info in details:
            if isinstance(info, BaseException) and not isinstance(info, SourceError):
                raise info
        good = [
            v for v, info in zip(videos, details)
            if isinstance(info, dict) and not (versions(info["title"]) - versions(track["title"]))
        ]
        return good, not any(isinstance(info, SourceError) for info in details)

    async def video(self, video_id: str) -> dict[str, str] | None:
        """Titre et chaîne d'une vidéo, ou None si elle n'existe plus ou refuse d'être intégrée."""
        if not re.fullmatch(r"[\w-]{11}", video_id):
            return None
        try:
            data = await self.http.json("youtube", "https://www.youtube.com/oembed", params={
                "format": "json", "url": f"https://www.youtube.com/watch?v={video_id}",
            })
        except SourceError as exc:
            if exc.status in (400, 401, 403, 404):
                return None
            raise
        with expecting("youtube"):
            return {"id": video_id, "title": str(data["title"]), "channel": str(data.get("author_name") or "")}

    # Une recherche YouTube coûte cher (100 par jour) : son résultat survit à l'instance quand une base existe.

    async def _recall(self, key: str) -> tuple[list[str], float] | None:
        """Vidéos gardées par la base, et secondes qui leur restent. Une base lente ne fait pas attendre."""
        if not self.store:
            return None
        try:
            return await asyncio.wait_for(asyncio.to_thread(self.store.recall, f"youtube|{key}"), 1.5)
        except (StoreError, TimeoutError):
            return None

    async def _keep(self, key: str, videos: list[str], seconds: float) -> None:
        if self.store:
            try:
                await asyncio.to_thread(self.store.keep, f"youtube|{key}", videos, seconds)
            except StoreError:
                pass

    # -------------------------------------------------------- Spotify et Deezer

    async def _others(self, track: dict[str, Any]) -> dict[str, Any]:
        spotify, identified = None, True
        if track["isrc"]:
            known = self.cache.get("rb_spotify", track["isrc"])
            try:
                if known is MISSING and time.time() < self._unmatched_until:
                    raise SourceError("reccobeats", "en panne il y a un instant")
                spotify = await asyncio.wait_for(self.reccobeats.spotify_id(track["isrc"]), PATIENCE)
            except (SourceError, TimeoutError) as exc:
                log.info("Spotify de %s : %r", track["id"], exc)
                identified = False
                # En panne, elle ferait attendre chaque titre, même pour qui écoute avec YouTube. Un délai dépassé
                # peut venir de notre propre file d'attente : il ne dit rien d'elle.
                if isinstance(exc, SourceError) and exc.status not in (400, 404) and time.time() >= self._unmatched_until:
                    self._unmatched_until = time.time() + RESPITE
        if spotify is None and (spotify := await self._matched(track)):
            identified = True
        return {"spotify": spotify, "deezer": track["id"] if track["id"] < ELSEWHERE else None, "identified": identified}

    async def _matched(self, track: dict[str, Any]) -> str | None:
        """Le même titre cherché par son nom. ReccoBeats ignore près d'un titre sur deux dans les genres de niche."""
        if self.spotify:
            search = self.spotify.track_id(track)
        elif self.listenbrainz:
            search = self.listenbrainz.spotify_id(track["artist"], track["album"] or "", track["title"])
        else:
            return None
        try:
            return await asyncio.wait_for(search, PATIENCE)
        except (SourceError, TimeoutError) as exc:
            log.info("Spotify de %s par son nom : %r", track["id"], exc)
            return None
