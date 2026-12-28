"""Deezer : recherche, métadonnées, previews 30 s, playlists et artistes proches."""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from typing import Any
from urllib.parse import urlparse

from ..accounts import Store, StoreError
from ..cache import MISSING, Cache
from ..config import DAY
from ..http import Http, SourceError, expecting
from ..text import clean_title, norm, same_artist, same_song, song_name, speed_change, title_within, versions

API = "https://api.deezer.com"
TRACKS = "dz_track2"
YEAR = 365 * DAY
ELSEWHERE = 5 * 10**14  # à partir d'ici, nos propres identifiants : des titres absents de Deezer


def _slim(track: dict[str, Any]) -> dict[str, Any]:
    album = track.get("album") or {}
    artist = track.get("artist") or {}
    return {
        "id": track["id"],
        "title": track.get("title") or track.get("title_short") or "",
        "title_short": track.get("title_short") or track.get("title") or "",
        "artist": artist.get("name", ""),
        "artist_id": artist.get("id"),
        "album": album.get("title", ""),
        "cover": album.get("cover_medium") or "",
        "isrc": track.get("isrc") or None,
        "duration": track.get("duration") or 0,
        "rank": track.get("rank") or 0,
        "preview": (track.get("preview") or "") if preview_is_allowed(track.get("preview") or "") else "",
        "link": track.get("link") or f"https://www.deezer.com/track/{track['id']}",
    }


def _query_key(query: str) -> str:
    """Clé de cache fidèle à la saisie : « !!! » et « ★ » sont deux recherches différentes."""
    return " ".join(query.lower().split())


def preview_is_allowed(url: str) -> bool:
    """Un extrait ne se télécharge que depuis les serveurs audio de Deezer ou d'Apple."""
    parts = urlparse(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (host.endswith(".dzcdn.net") or host == "audio-ssl.itunes.apple.com")


def preview_is_fresh(url: str) -> bool:
    """Les liens de preview sont signés et expirent au bout de quelques minutes."""
    if not url:
        return False
    match = re.search(r"exp=(\d+)", url)
    return match is None or int(match.group(1)) > time.time() + 90


class Deezer:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache
        self.store: Store | None = None
        self._adopted: list[dict[str, Any]] = []  # titres absents de Deezer, pas encore gardés en base

    async def _get(self, path: str, *, direct: bool = False, **params: Any) -> dict[str, Any]:
        # Deezer signale ses erreurs dans le corps, avec un statut HTTP 200.
        for attempt in range(4):
            data = await self.http.json("deezer_direct" if direct else "deezer", f"{API}{path}", params=params)
            error = data.get("error") if isinstance(data, dict) else None
            if not error:
                return data
            if error.get("code") == 4:  # quota atteint
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            if error.get("code") == 800:  # aucune donnée
                return {}
            raise SourceError("deezer", str(error.get("message", "erreur"))[:120])
        raise SourceError("deezer", "quota atteint")

    async def search(self, query: str, limit: int = 8, *, direct: bool = False) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get("/search", direct=direct, q=query, limit=limit)
            with expecting("deezer"):
                return [_slim(t) for t in data.get("data", [])]

        return await self.cache.remember("dz_search", f"{limit}|{_query_key(query)}", DAY, produce)

    def keep(self, tracks: list[dict[str, Any]]) -> None:
        """Mémorise des fiches déjà reçues : leur extrait se lancera sans nouvel appel."""
        complete = {str(t["id"]): t for t in tracks if t["preview"] and t["isrc"]}
        self.cache.set_many(TRACKS, complete, 30 * DAY)

    def adopt(self, video: dict[str, Any]) -> dict[str, Any]:
        """Fiche d'un titre absent de Deezer, connu par sa seule vidéo. Elle s'utilise comme les autres, sans extrait."""
        number = int.from_bytes(hashlib.blake2b(video["id"].encode(), digest_size=6).digest())
        track = _slim({
            "id": ELSEWHERE + number, "title": video["title"], "artist": {"name": video["artist"]},
            "duration": video["duration"], "link": f"https://www.youtube.com/watch?v={video['id']}",
        })
        if self.store and self.cache.get(TRACKS, str(track["id"])) is MISSING:
            self._adopted.append(track)
        self.cache.set(TRACKS, str(track["id"]), track, 30 * DAY)
        return track

    async def save_adopted(self) -> None:
        """Garde en base les titres que Deezer n'a pas : le cache d'un hébergeur disparaît avec l'instance."""
        tracks, self._adopted = self._adopted, []
        if self.store and tracks:
            try:
                await asyncio.to_thread(self.store.keep_many, {f"titre|{t['id']}": t for t in tracks}, YEAR)
            except StoreError:
                pass

    async def _recall(self, track_id: int) -> dict[str, Any] | None:
        if not self.store:
            return None
        try:
            kept = await asyncio.to_thread(self.store.recall, f"titre|{track_id}")
        except StoreError:
            return None
        if kept is None:
            return None
        self.cache.set(TRACKS, str(track_id), kept[0], 30 * DAY)
        return kept[0]

    async def track(
        self, track_id: int, *, fresh_preview: bool = False, direct: bool = False
    ) -> dict[str, Any] | None:
        key = str(track_id)
        cached = self.cache.get(TRACKS, key)
        if track_id >= ELSEWHERE:
            return await self._recall(track_id) if cached is MISSING else cached
        if cached is not MISSING and (not fresh_preview or preview_is_fresh(cached["preview"])):
            return cached
        data = await self._get(f"/track/{track_id}", direct=direct)
        if not data.get("id"):
            return None
        with expecting("deezer"):
            track = _slim(data)
        self.cache.set(TRACKS, key, track, 30 * DAY)
        return track

    async def by_isrc(self, isrc: str) -> dict[str, Any] | None:
        async def produce() -> dict[str, Any] | None:
            data = await self._get(f"/track/isrc:{isrc}")
            with expecting("deezer"):
                return _slim(data) if data.get("id") else None

        return await self.cache.remember("dz_isrc", isrc, 30 * DAY, produce)

    async def find(self, artist: str, title: str) -> dict[str, Any] | None:
        """Retrouve un titre par son nom, en vérifiant que l'artiste et le titre correspondent."""
        wanted = norm(clean_title(title))
        near = None
        for query in (f"{artist} {clean_title(title)}", f'artist:"{artist}" track:"{clean_title(title)}"'):
            for track in await self.search(query, limit=8):
                if not same_artist(artist, track["artist"]):
                    continue
                found = norm(clean_title(track["title"]))
                if found == wanted:
                    return track
                if title_within(wanted, found) or title_within(found, wanted):
                    near = near or track
        return near

    async def match(
        self, artist: str, title: str, duration: int = 0, *, insist: bool = False
    ) -> dict[str, Any] | None:
        """Fiche d'un titre vu ailleurs : le même enregistrement. `insist` : au besoin, celui d'un autre compte."""
        name, speed, first = song_name(title), speed_change(title), artist.split(", ")[0]

        def gap(track: dict[str, Any]) -> int:
            return abs(track["duration"] - duration) if duration and track["duration"] else 99

        queries = [f"{first} {clean_title(title)} {speed}".strip()]
        if speed and insist:  # souvent republié : la durée dit alors si la vitesse est la même
            queries.append(f"{name} {speed}")
        for query in queries:
            found = [
                t for t in await self.search(query, limit=25 if speed else 10)
                if same_song(song_name(t["title"]), name) and versions(t["title"]) == versions(title)
                and speed_change(t["title"]) == speed and (gap(t) <= 3 or same_artist(t["artist"], artist))
            ]
            if found:
                return min(found, key=lambda t: (not t["preview"], gap(t) > 3, not same_artist(t["artist"], artist)))
        return None

    async def related_artists(self, artist_id: int, limit: int = 12) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get(f"/artist/{artist_id}/related", limit=limit)
            with expecting("deezer"):
                return [{"id": a["id"], "name": a["name"]} for a in data.get("data", [])]

        return await self.cache.remember("dz_related", f"{artist_id}|{limit}", 14 * DAY, produce, discovery=True)

    async def _artist_tracks(self, artist_id: int, kind: str, limit: int) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get(f"/artist/{artist_id}/{kind}", limit=limit)
            with expecting("deezer"):
                return [_slim(t) for t in data.get("data", [])]

        return await self.cache.remember(
            f"dz_{kind}", f"{artist_id}|{limit}", 7 * DAY, produce, discovery=True
        )

    async def artist_top(self, artist_id: int, limit: int = 5) -> list[dict[str, Any]]:
        return await self._artist_tracks(artist_id, "top", limit)

    async def artist_radio(self, artist_id: int, limit: int = 40) -> list[dict[str, Any]]:
        return await self._artist_tracks(artist_id, "radio", limit)

    async def search_playlists(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get("/search/playlist", q=query, limit=limit)
            with expecting("deezer"):
                return [{"id": p["id"], "size": p.get("nb_tracks") or 0} for p in data.get("data", [])]

        return await self.cache.remember(
            "dz_plsearch", f"{limit}|{_query_key(query)}", 7 * DAY, produce, discovery=True
        )

    async def playlist_tracks(self, playlist_id: int, limit: int = 200) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get(f"/playlist/{playlist_id}/tracks", limit=limit)
            with expecting("deezer"):
                return [_slim(t) for t in data.get("data", []) if t.get("id")]

        return await self.cache.remember(
            "dz_playlist", f"{playlist_id}|{limit}", 7 * DAY, produce, discovery=True
        )
