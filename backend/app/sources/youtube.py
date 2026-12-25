"""YouTube : création d'une playlist sur le compte de l'utilisateur."""

from __future__ import annotations

import html
from collections.abc import AsyncIterator
from typing import Any

from ..http import Http, expecting
from ..text import versions
from .links import matches_video

API = "https://www.googleapis.com/youtube/v3"


class YouTube:
    def __init__(self, http: Http, token: str):
        self.http, self.headers = http, {"Authorization": f"Bearer {token}"}

    async def find(self, track: dict[str, Any]) -> str | None:
        """Vidéo d'un titre. Chaque recherche compte dans un quota de 100 par jour pour toute l'application."""
        data = await self.http.json("youtube", f"{API}/search", headers=self.headers, params={
            "part": "snippet", "type": "video", "videoCategoryId": "10", "maxResults": 10,
            "q": f"{track['artist']} {track['title']}",
        })
        with expecting("youtube"):
            for item in data.get("items", []):
                title, channel = html.unescape(item["snippet"]["title"]), html.unescape(item["snippet"]["channelTitle"])
                if matches_video(track, title, channel) and versions(title) == versions(track["title"]):
                    return item["id"]["videoId"]
        return None

    async def publish(self, name: str, ids: list[str]) -> AsyncIterator[tuple[str, int]]:
        """Adresse de la playlist et nombre de titres ajoutés, après chaque étape."""
        created = await self.http.json(
            "youtube", f"{API}/playlists", method="POST", headers=self.headers, params={"part": "snippet,status"},
            json={"snippet": {"title": name}, "status": {"privacyStatus": "private"}}, once=True,
        )
        with expecting("youtube"):
            playlist = created["id"]
        url = f"https://www.youtube.com/playlist?list={playlist}"
        yield url, 0
        for count, video in enumerate(ids, 1):  # un par un : YouTube n'accepte pas d'envoi groupé
            await self.http.json(
                "youtube", f"{API}/playlistItems", method="POST", headers=self.headers, params={"part": "snippet"},
                json={"snippet": {"playlistId": playlist, "resourceId": {"kind": "youtube#video", "videoId": video}}},
            )
            yield url, count
