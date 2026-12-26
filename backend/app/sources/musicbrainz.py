"""MusicBrainz : secours quand ListenBrainz ne reconnaît pas le titre (via l'ISRC)."""

from __future__ import annotations

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting

API = "https://musicbrainz.org/ws/2"


class MusicBrainz:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def recordings_by_isrc(self, isrc: str) -> list[dict[str, str]]:
        async def produce() -> list[dict[str, str]]:
            try:
                data = await self.http.json("musicbrainz", f"{API}/isrc/{isrc}", params={"fmt": "json"})
            except SourceError as exc:
                if exc.status == 404:  # ISRC inconnu : une réponse valable, pas une panne
                    return []
                raise
            with expecting("musicbrainz"):
                return [{"mbid": r["id"], "title": r.get("title") or ""} for r in data.get("recordings", [])]

        return await self.cache.remember("mb_isrc", isrc, 30 * DAY, produce)

    async def links_by_isrc(self, isrc: str) -> list[str]:
        """Adresses d'écoute rattachées à un enregistrement par les contributeurs."""

        async def produce() -> list[str]:
            try:
                # Quelqu'un attend devant le lecteur : une seule tentative.
                data = await self.http.json(
                    "musicbrainz", f"{API}/isrc/{isrc}", params={"fmt": "json", "inc": "url-rels"}, once=True
                )
            except SourceError as exc:
                if exc.status == 404:
                    return []
                raise
            with expecting("musicbrainz"):
                return [
                    relation["url"]["resource"] for r in data.get("recordings", []) for relation in r.get("relations", [])
                    if not relation.get("ended")
                ]

        return await self.cache.remember("mb_links", isrc, 30 * DAY, produce)
