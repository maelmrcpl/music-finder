"""SoundCloud : création d'une playlist sur le compte de l'utilisateur."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from ..http import Http, expecting
from ..text import versions
from .links import matches_video

API = "https://api.soundcloud.com"


class SoundCloud:
    def __init__(self, http: Http, token: str):
        self.http, self.headers = http, {"Authorization": f"OAuth {token}"}

    async def find(self, track: dict[str, Any]) -> str | None:
        """Même ISRC si possible, sinon une piste dont le nom cite l'artiste et le titre."""
        found = await self.http.json(
            "soundcloud", f"{API}/tracks", headers=self.headers,
            params={"q": f"{track['artist']} {track['title']}", "limit": 20, "access": "playable,preview"},
        )
        with expecting("soundcloud"):
            for item in found:
                if track["isrc"] and item.get("isrc") == track["isrc"]:
                    return item["urn"]
            for item in found:
                owners = (item.get("metadata_artist") or "", (item.get("user") or {}).get("username") or "")
                if versions(item["title"]) == versions(track["title"]) and any(
                    matches_video(track, item["title"], owner) for owner in owners
                ):
                    return item["urn"]
        return None

    async def publish(self, name: str, ids: list[str]) -> AsyncIterator[tuple[str, int]]:
        """Adresse de la playlist et nombre de titres ajoutés."""
        created = await self.http.json(
            "soundcloud", f"{API}/playlists", method="POST", headers=self.headers, once=True,
            json={"playlist": {"title": name, "sharing": "private", "tracks": [{"urn": urn} for urn in ids]}},
        )
        with expecting("soundcloud"):
            url = created["permalink_url"]
        yield url, len(ids)
