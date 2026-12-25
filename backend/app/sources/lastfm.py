"""Last.fm (optionnel) : titres similaires et tags communautaires. Nécessite LASTFM_API_KEY."""

from __future__ import annotations

import asyncio
from typing import Any

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting
from ..text import clean_title, norm

API = "https://ws.audioscrobbler.com/2.0/"


def _as_list(value: Any) -> list[Any]:
    """Last.fm renvoie un objet seul, et non une liste, quand il n'y a qu'un élément."""
    if value is None or value == "":
        return []
    return value if isinstance(value, list) else [value]


class LastFm:
    def __init__(self, http: Http, cache: Cache, api_key: str):
        self.http, self.cache, self.api_key = http, cache, api_key

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def _get(self, method: str, **params: Any) -> dict[str, Any]:
        data = await self.http.json(
            "lastfm", API,
            params={"method": method, "api_key": self.api_key, "format": "json", "autocorrect": 1, **params},
        )
        if not isinstance(data, dict):
            raise SourceError("lastfm", "réponse inattendue")
        if data.get("error"):
            if data["error"] == 6:  # titre inconnu
                return {}
            raise SourceError("lastfm", str(data.get("message", "erreur"))[:120])
        return data

    async def similar(self, artist: str, title: str, limit: int = 100) -> list[dict[str, Any]]:
        async def produce() -> list[dict[str, Any]]:
            data = await self._get("track.getSimilar", artist=artist, track=clean_title(title), limit=limit)
            with expecting("lastfm"):
                return [
                    {"artist": t["artist"]["name"], "title": t["name"], "score": float(t.get("match") or 0)}
                    for t in _as_list((data.get("similartracks") or {}).get("track"))
                ]

        return await self.cache.remember("lf_similar", f"{norm(artist)}|{norm(title)}", 14 * DAY, produce, discovery=True)

    async def tags(self, artist: str, title: str) -> dict[str, float]:
        """Tags du titre, complétés par ceux de l'artiste. Même échelle que ListenBrainz."""

        def bag(data: dict[str, Any], weight: float) -> dict[str, float]:
            with expecting("lastfm"):
                return {
                    t["name"].lower(): round(weight * (float(t.get("count") or 0) / 5) ** 0.5, 3)
                    for t in _as_list((data.get("toptags") or {}).get("tag"))[:25]
                    if float(t.get("count") or 0) >= 3
                }

        async def for_track() -> dict[str, float]:
            return bag(await self._get("track.getTopTags", artist=artist, track=clean_title(title)), 1.0)

        async def for_artist() -> dict[str, float]:
            return bag(await self._get("artist.getTopTags", artist=artist), 0.5)

        track_tags, artist_tags = await asyncio.gather(
            self.cache.remember("lf_tags", f"{norm(artist)}|{norm(title)}", 30 * DAY, for_track),
            self.cache.remember("lf_artist_tags", norm(artist), 30 * DAY, for_artist),
        )
        return {**artist_tags, **{k: max(v, artist_tags.get(k, 0)) for k, v in track_tags.items()}}
