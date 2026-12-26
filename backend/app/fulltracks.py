"""Écoute intégrale : retrouve chaque titre chez les services dont le lecteur officiel peut s'intégrer au site.

Rien n'est téléchargé ni relayé par le serveur : il ne donne que des identifiants, et chaque service joue
le titre dans son propre lecteur. Aucune page de YouTube n'est aspirée : les vidéos viennent de Wikidata et de
MusicBrainz (données libres), puis de l'API officielle si une clé est configurée.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
import time
from collections.abc import Coroutine
from typing import Any

from .accounts import Store, StoreError
from .cache import MISSING, Cache
from .config import DAY
from .http import Http, SourceError, expecting
from .sources.deezer import Deezer
from .sources.links import matches_video, parse_link
from .sources.musicbrainz import MusicBrainz
from .sources.reccobeats import ReccoBeats
from .sources.wikidata import Wikidata
from .text import versions

log = logging.getLogger("music-finder")

MAX_VIDEOS = 3
KEEP = 30 * DAY  # durée maximale permise par YouTube pour des données de son API
RETRY = 3 * DAY  # vidéo introuvable : on la recherche de nouveau après ce délai
PATIENCE = 5.0  # secondes laissées à chaque source : quelqu'un attend devant le lecteur
PAUSE = 3600  # quota de YouTube épuisé : inutile de redemander avant une heure


class FullTracks:
    def __init__(
        self, http: Http, cache: Cache, deezer: Deezer, reccobeats: ReccoBeats, musicbrainz: MusicBrainz,
        *, youtube_key: str = "", store: Store | None = None,
    ):
        self.http, self.cache = http, cache
        self.deezer, self.reccobeats, self.musicbrainz = deezer, reccobeats, musicbrainz
        self.wikidata = Wikidata(http, cache)
        self.youtube_key, self.store = youtube_key, store
        self._paused_until = 0.0
        self._warming: set[asyncio.Task] = set()

    async def find(self, track_id: int) -> dict[str, Any] | None:
        """Identifiants du titre chez YouTube, Spotify et Deezer. None si le titre n'existe pas."""
        track = await self.deezer.track(track_id, direct=True)
        if track is None:
            return None
        youtube, spotify = await asyncio.gather(self._youtube(track), self._spotify(track))
        return {"youtube": youtube, "spotify": spotify, "deezer": track_id}

    def prepare(self, artist_ids: list[int]) -> None:
        """Demande d'avance les vidéos des artistes affichés : l'écoute partira sans attendre."""

        self._spawn(self.wikidata.videos(artist_ids))

    def _spawn(self, work: Coroutine[Any, Any, Any]) -> asyncio.Task:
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
        for task in self._warming:
            task.cancel()
        await asyncio.gather(*self._warming, return_exceptions=True)

    # ------------------------------------------------------------------ YouTube

    async def _youtube(self, track: dict[str, Any]) -> list[str]:
        # La clé change ce que l'on peut trouver : l'activer relance les recherches sans résultat.
        key = f"{int(bool(self.youtube_key))}|{track['id']}"
        saved = self.cache.get("full_youtube", key)
        if saved is not MISSING:
            return saved
        kept = await self._recall(key)
        if kept is not None:
            self.cache.set("full_youtube", key, kept, DAY)
            return kept
        complete = True  # faux si une source n'a pas répondu : on ne conclut pas à une absence
        found: list[str] = []
        for search in (self._from_wikidata, self._from_musicbrainz, self._from_youtube):
            try:
                task = self._spawn(search(track))
                if not (await asyncio.wait({task}, timeout=PATIENCE))[0]:
                    raise SourceError(search.__name__, "trop lent")
                found = await self._checked(track, task.result())
            except SourceError:
                complete = False
            if found:
                break
        ttl = KEEP if found else RETRY if complete else 3600
        self.cache.set("full_youtube", key, found, ttl)
        if found:
            await self._keep(key, found)
        return found

    async def _from_wikidata(self, track: dict[str, Any]) -> list[str]:
        if not track["artist_id"]:
            return []
        songs = (await self.wikidata.videos([track["artist_id"]])).get(int(track["artist_id"]), {})
        return self.wikidata.pick(songs, track["title"])

    async def _from_musicbrainz(self, track: dict[str, Any]) -> list[str]:
        links = await self.musicbrainz.links_by_isrc(track["isrc"]) if track["isrc"] else []
        parsed = (parse_link(link) for link in links)
        return [p[1] for p in parsed if p and p[0] == "youtube"]

    async def _from_youtube(self, track: dict[str, Any]) -> list[str]:
        if not self.youtube_key or time.time() < self._paused_until:
            if self.youtube_key:
                raise SourceError("youtube", "quota atteint")
            return []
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

    async def _checked(self, track: dict[str, Any], videos: list[str]) -> list[str]:
        """Ne garde que les vidéos lisibles ici, et du bon enregistrement."""
        details = await asyncio.gather(*(self.video(v) for v in videos[:MAX_VIDEOS]))
        return [
            v for v, info in zip(videos, details)
            if info and not (versions(info["title"]) - versions(track["title"]))
        ]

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

    async def _recall(self, key: str) -> list[str] | None:
        if not self.store:
            return None
        try:
            return await asyncio.to_thread(self.store.recall, f"youtube|{key}")
        except StoreError:
            return None

    async def _keep(self, key: str, videos: list[str]) -> None:
        if self.store:
            try:
                await asyncio.to_thread(self.store.keep, f"youtube|{key}", videos, KEEP)
            except StoreError:
                pass

    # ------------------------------------------------------------------ Spotify

    async def _spotify(self, track: dict[str, Any]) -> str | None:
        if not track["isrc"]:
            return None
        try:
            return await self.reccobeats.spotify_id(track["isrc"])
        except SourceError as exc:
            log.info("Spotify de %s : %s", track["id"], exc)
            return None
