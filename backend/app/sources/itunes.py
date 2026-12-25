"""iTunes : extrait de secours quand Deezer n'en fournit pas."""

from __future__ import annotations

from ..cache import Cache
from ..config import DAY
from ..http import Http, expecting
from ..text import clean_title, norm, same_artist


class ITunes:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def preview(self, artist: str, title: str) -> str:
        async def produce() -> str:
            data = await self.http.json(
                "itunes", "https://itunes.apple.com/search",
                params={"term": f"{artist} {clean_title(title)}", "entity": "song", "limit": 5},
            )
            wanted = norm(clean_title(title))
            with expecting("itunes"):
                for row in data.get("results", []):
                    url = row.get("previewUrl") or ""
                    if (
                        url.startswith("https://audio-ssl.itunes.apple.com/")
                        and same_artist(artist, row.get("artistName") or "")
                        and norm(clean_title(row.get("trackName") or "")) == wanted
                    ):
                        return url
            return ""

        return await self.cache.remember("it_preview", f"{norm(artist)}|{norm(title)}", 7 * DAY, produce)
