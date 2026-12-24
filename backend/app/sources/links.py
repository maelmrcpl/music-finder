"""Transforme un lien Deezer, Spotify ou YouTube en titre Deezer, sans clé d'API."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..http import Http, SourceError
from ..text import same_artist
from .deezer import Deezer
from .reccobeats import ReccoBeats

_YOUTUBE_NOISE = re.compile(
    r"\s*[\(\[][^\)\]]*\b(?:official|officiel|video|vid[eé]o|clip|audio|lyrics?|paroles|visuali[sz]er|hd|hq|4k|mv|m/v)\b[^\)\]]*[\)\]]",
    re.I,
)


def looks_like_url(text: str) -> bool:
    return bool(re.match(r"^\s*(?:https?://|(?:www\.|open\.|link\.|m\.|music\.)?(?:deezer|spotify|youtube|youtu)\.)", text, re.I))


def parse_link(text: str) -> tuple[str, str] | None:
    """Renvoie (service, identifiant), ou None si le lien n'est pas reconnu."""
    text = text.strip()
    url = urlparse(text if "://" in text else f"https://{text}")
    host = (url.hostname or "").lower().removeprefix("www.")
    path = url.path
    if host == "deezer.com":
        match = re.search(r"/track/(\d+)", path)
        return ("deezer", match.group(1)) if match else None
    if host in {"link.deezer.com", "deezer.page.link"}:
        return ("deezer_short", f"https://{host}{path}") if len(path) > 1 else None
    if host == "open.spotify.com":
        match = re.search(r"/track/([A-Za-z0-9]{22})", path)
        return ("spotify", match.group(1)) if match else None
    if host in {"youtube.com", "m.youtube.com", "music.youtube.com"}:
        video = parse_qs(url.query).get("v", [""])[0] or (re.search(r"/(?:shorts|embed)/([\w-]{11})", path) or [None, ""])[1]
        return ("youtube", video) if re.fullmatch(r"[\w-]{11}", video) else None
    if host == "youtu.be":
        video = path.strip("/")
        return ("youtube", video) if re.fullmatch(r"[\w-]{11}", video) else None
    return None


def clean_video_title(title: str, channel: str) -> str:
    title = _YOUTUBE_NOISE.sub("", title)
    title = re.sub(r"\s+\b(?:ft|feat)\b\.?.*$", "", title, flags=re.I)
    title = re.sub(r"\s*\|.*$", "", title).strip()
    if " - " not in title:
        artist = re.sub(r"(?:\s+-\s+Topic|VEVO|\s+Official)$", "", channel, flags=re.I)
        artist = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", artist) if " " not in artist else artist
        title = f"{artist} {title}"
    return re.sub(r"\s+-\s+", " ", title).strip()


class LinkResolver:
    def __init__(self, http: Http, deezer: Deezer, reccobeats: ReccoBeats):
        self.http, self.deezer, self.reccobeats = http, deezer, reccobeats

    async def resolve(self, text: str) -> dict[str, Any] | None:
        parsed = parse_link(text)
        if parsed is None:
            return None
        service, value = parsed
        if service == "deezer_short":
            parsed = await self._follow(value)
            if parsed is None or parsed[0] != "deezer":
                return None
            service, value = parsed
        if service == "deezer":
            return await self.deezer.track(int(value))
        if service == "spotify":
            info = await self.reccobeats.track_by_spotify_id(value)
            if not info:
                return None
            if info["isrc"]:
                track = await self.deezer.by_isrc(info["isrc"])
                if track and same_artist(track["artist"], info["artist"]):
                    return track
            return await self.deezer.find(info["artist"], info["title"])
        data = await self.http.json(
            "youtube", "https://www.youtube.com/oembed",
            params={"format": "json", "url": f"https://www.youtube.com/watch?v={value}"},
        )
        results = await self.deezer.search(clean_video_title(data.get("title", ""), data.get("author_name", "")), 5)
        return results[0] if results else None

    async def _follow(self, url: str) -> tuple[str, str] | None:
        """Suit un lien court en restant sur les domaines de Deezer."""
        for _ in range(4):
            try:
                response = await self.http.request("deezer", "GET", url)
            except SourceError:
                return None
            target = response.headers.get("location", "")
            parsed = parse_link(target) if target else None
            if parsed is None:
                return None
            if parsed[0] != "deezer_short":
                return parsed
            url = parsed[1]
        return None
