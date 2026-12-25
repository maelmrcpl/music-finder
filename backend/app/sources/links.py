"""Transforme un lien Deezer, Spotify ou YouTube en titre Deezer, sans clé d'API."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..http import Http, SourceError, expecting
from ..text import MAX_LENGTH, clean_title, norm, same_artist, title_within
from .deezer import Deezer
from .reccobeats import ReccoBeats

_BRACKETED = re.compile(r"[\(\[【][^\)\]】]*[\)\]】]")
_NOISE = re.compile(
    r"\b(?:official|officiel(?:le)?|music|lyrics?|paroles|video|vid[eé]o|clip|audio|visuali[sz]er|mv|m/v|hd|hq|4k)\b", re.I
)


def looks_like_url(text: str) -> bool:
    return bool(re.match(r"^\s*(?:https?://|spotify:|(?:www\.|open\.|link\.|m\.|music\.)?(?:deezer|spotify|youtube|youtu)\.)", text, re.I))


def parse_link(text: str) -> tuple[str, str] | None:
    """Renvoie (service, identifiant), ou None si le lien n'est pas reconnu."""
    text = text.strip()
    if match := re.fullmatch(r"spotify:track:([A-Za-z0-9]{22})", text):
        return "spotify", match.group(1)
    try:
        url = urlparse(text if "://" in text else f"https://{text}")
        host = (url.hostname or "").lower().removeprefix("www.")
    except ValueError:  # adresse mal formée
        return None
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
        video = parse_qs(url.query).get("v", [""])[0] or (re.search(r"/(?:shorts|embed|live)/([\w-]{11})", path) or [None, ""])[1]
        return ("youtube", video) if re.fullmatch(r"[\w-]{11}", video) else None
    if host == "youtu.be":
        video = path.strip("/")
        return ("youtube", video) if re.fullmatch(r"[\w-]{11}", video) else None
    return None


def video_queries(title: str, channel: str) -> list[str]:
    """Recherches possibles pour une vidéo, de la plus précise à la plus large."""
    title = " ".join(title[:MAX_LENGTH].split())
    title = re.sub(r"[「」『』“”\"]|(?<!\w)'|'(?!\w)", " ", title)
    title = re.sub(r"\s+[–—|｜]\s+", " - ", title)
    title = _BRACKETED.sub(lambda m: " " if _NOISE.search(m.group()) else m.group(), title)
    title = re.sub(r"\s(?:ft|feat)\b\.? .*$", "", title, flags=re.I)
    # Mentions finales hors parenthèses : « Official MV », « Clip officiel »...
    words = title.split()
    while words and (_NOISE.fullmatch(words[-1]) or words[-1] == "-"):
        words.pop()
    title = " ".join(words)

    artist = re.sub(r"(?:\s+-\s+Topic|VEVO|\s+Official.*|\s+Officiel.*)$", "", channel, flags=re.I)
    artist = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", artist) if " " not in artist else artist
    parts = [p for p in title.split(" - ") if p]
    main = " ".join(parts[:2])
    bare = " ".join(_BRACKETED.sub(" ", main).split())
    queries = [main, bare] if len(parts) > 1 else [f"{artist} {main}", f"{artist} {bare}", bare]
    return list(dict.fromkeys(q for q in queries if q.strip()))


def matches_video(track: dict[str, Any], title: str, channel: str) -> bool:
    """Le titre et l'artiste trouvés figurent bien dans la vidéo : sinon, c'est un hasard de recherche."""
    seen = f"{norm(title)} {norm(channel)}"
    # Les chaînes s'écrivent souvent en un mot : « DaftPunkVEVO », « Drake - Topic ».
    owner = re.sub(r"(?:vevo|topic|official|officiel|music|channel|tv)+$", "", norm(channel).replace(" ", ""))
    artist = norm(track["artist"])
    return title_within(norm(clean_title(track["title"])), seen) and (
        title_within(artist, seen) or artist.replace(" ", "") == owner
    )


class LinkResolver:
    def __init__(self, http: Http, deezer: Deezer, reccobeats: ReccoBeats):
        self.http, self.deezer, self.reccobeats = http, deezer, reccobeats

    async def resolve(self, text: str) -> list[dict[str, Any]]:
        """Titre visé par le lien, ou plusieurs propositions quand il reste un doute."""
        parsed = parse_link(text)
        if parsed and parsed[0] == "deezer_short":
            parsed = await self._follow(parsed[1])
        if parsed is None:
            return []
        service, value = parsed
        if service == "deezer":
            track = await self.deezer.track(int(value), direct=True) if len(value) < 16 else None
            return [track] if track else []
        return await (self._spotify(value) if service == "spotify" else self._youtube(value))

    async def _spotify(self, track_id: str) -> list[dict[str, Any]]:
        info = await self.reccobeats.track_by_spotify_id(track_id)
        if info:
            track = await self.deezer.by_isrc(info["isrc"]) if info["isrc"] else None
            if not track or not same_artist(track["artist"], info["artist"]):
                track = await self.deezer.find(info["artist"], info["title"])
            return [track] if track else []
        # Titre absent de ReccoBeats : Spotify donne son nom, sans l'artiste. On laisse choisir.
        data = await self.http.json(
            "spotify", "https://open.spotify.com/oembed", params={"url": f"https://open.spotify.com/track/{track_id}"}
        )
        with expecting("spotify"):
            title = clean_title(str(data["title"]))  # « - Remastered 2011 » ferait échouer la recherche
        found = await self.deezer.search(title, 12, direct=True)
        return [t for t in found if norm(clean_title(t["title"])) == norm(title)][:8]

    async def _youtube(self, video_id: str) -> list[dict[str, Any]]:
        data = await self.http.json(
            "youtube", "https://www.youtube.com/oembed",
            params={"format": "json", "url": f"https://www.youtube.com/watch?v={video_id}"},
        )
        with expecting("youtube"):
            title, channel = str(data["title"]), str(data.get("author_name") or "")
        for query in video_queries(title, channel):
            found = [
                t for t in await self.deezer.search(query, 12, direct=True) if matches_video(t, title, channel)
            ]
            if found:
                return found[:8]
        return []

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
