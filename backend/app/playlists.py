"""Titres d'une playlist YouTube, Deezer ou Spotify, ou d'une liste collée. Sans compte : playlists publiques seulement."""

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlparse

from .http import SourceError, expecting
from .sources.links import looks_like_url, parse_link
from .text import is_imitation, norm, same_artist, same_song, song_name

if TYPE_CHECKING:
    from .pipeline import Finder

MOST = 50  # titres de départ gardés : au-delà, les groupes ne changent plus guère
_NUMBER = re.compile(r"^\s*(?:\d{1,3}[.)\]:-]|[-•*–])\s+")
_LENGTH = re.compile(r"\s+[\(\[]?\d{1,2}:\d{2}[\)\]]?\s*$")
_EMBED = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


class Unreadable(Exception):
    """Le texte collé ne donne aucun titre. Le message s'affiche tel quel."""


def parse_playlist(text: str) -> tuple[str, str] | None:
    """(service, identifiant) d'un lien de playlist, ou None."""
    text = text.strip()
    if match := re.fullmatch(r"spotify:playlist:([A-Za-z0-9]{22})", text):
        return "spotify", match[1]
    try:
        url = urlparse(text if "://" in text else f"https://{text}")
        host = (url.hostname or "").lower().removeprefix("www.")
    except ValueError:
        return None
    if host == "deezer.com" and (match := re.search(r"/playlist/(\d{1,15})\b", url.path)):
        return "deezer", match[1]
    if host in {"link.deezer.com", "deezer.page.link"} and len(url.path) > 1:
        return "deezer_short", f"https://{host}{url.path}"
    if host == "open.spotify.com" and (match := re.search(r"/playlist/([A-Za-z0-9]{22})", url.path)):
        return "spotify", match[1]
    if host in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}:
        found = parse_qs(url.query).get("list", [""])[0]
        # « RD » : un mix fait pour une seule personne, que YouTube ne montre pas aux autres.
        return ("youtube", found) if re.fullmatch(r"(?!RD)[\w-]{10,60}", found) else None
    return None


def parse_lines(text: str) -> list[str]:
    """Une ligne par titre, sans numéro ni durée."""
    lines = (_LENGTH.sub("", _NUMBER.sub("", line)).strip()[:300] for line in text.splitlines())
    return list(dict.fromkeys(line for line in lines if any(c.isalnum() for c in line)))


async def read_playlist(finder: Finder, text: str) -> dict[str, Any]:
    """Titres reconnus, lignes non reconnues, et nombre de titres laissés de côté."""
    lines = parse_lines(text)
    name = ""
    if len(lines) == 1 and looks_like_url(lines[0]) and (link := parse_playlist(text)):
        name, rows = await _from_link(finder, *link)
        found = await asyncio.gather(*(_known(finder, row) for row in rows[:MOST]))
        asked = [f"{r['artist']} - {r['title']}" if r["artist"] else r["title"] for r in rows]
    else:
        if len(lines) == 1 and looks_like_url(lines[0]) and parse_link(lines[0]) is None:
            raise Unreadable("Lien non reconnu. Colle le lien d’une playlist publique YouTube, Deezer ou Spotify.")
        found = await asyncio.gather(*(_line(finder, line) for line in lines[:MOST]))
        asked = lines
    finder.full.spawn(finder.deezer.save_adopted())
    tracks: dict[int, dict[str, Any]] = {}
    for line, track in zip(asked, found):
        if track:
            tracks.setdefault(track["id"], track | {"asked": line})
    if not tracks:
        raise Unreadable("Aucun titre reconnu. La playlist est peut-être vide, ou les titres mal écrits.")
    return {
        "name": name, "tracks": list(tracks.values()),
        "missing": [line for line, track in zip(asked, found) if not track], "left": max(0, len(asked) - MOST),
    }


async def _from_link(finder: Finder, service: str, value: str) -> tuple[str, list[dict[str, Any]]]:
    private = Unreadable("Playlist introuvable. Vérifie qu’elle est publique, puis recolle son lien.")
    if service == "deezer_short":
        for _ in range(4):
            response = await finder.http.request("deezer", "GET", value)
            link = parse_playlist(response.headers.get("location", ""))
            if link is None:
                raise private
            service, value = link
            if service != "deezer_short":
                break
        if service != "deezer":
            raise private
    try:
        if service == "deezer":
            return "", await finder.deezer.playlist_tracks(int(value))
        if service == "spotify":
            return await _spotify(finder, value)
        if not finder.radios.enabled:
            raise Unreadable("YouTube Music est coupé sur ce serveur : colle plutôt la liste des titres.")
        return await finder.radios.playlist(value, MOST)
    except SourceError as exc:
        if exc.status in (400, 401, 403, 404):
            raise private from None
        raise


async def _spotify(finder: Finder, playlist_id: str) -> tuple[str, list[dict[str, Any]]]:
    """Le lecteur à intégrer de Spotify liste les titres. L'API officielle, elle, demande un compte."""
    page = await finder.http.request("spotify", "GET", f"https://open.spotify.com/embed/playlist/{playlist_id}")
    with expecting("spotify"):
        data = json.loads(_EMBED.search(page.text)[1])["props"]["pageProps"]
        if "state" not in data:  # page d'erreur : playlist privée ou supprimée
            raise SourceError("spotify", "playlist introuvable", 404)
        playlist = data["state"]["data"]["entity"]
        rows = [
            {"title": t["title"], "artist": t["subtitle"].replace("\xa0", " "), "duration": round(t["duration"] / 1000)}
            for t in playlist["trackList"] if t.get("title") and t.get("subtitle")
        ]
        return str(playlist["name"]), rows


async def _known(finder: Finder, row: dict[str, Any]) -> dict[str, Any] | None:
    """Un titre de playlist, tel que l'application les montre."""
    if "cover" in row:  # playlist Deezer : la fiche est complète
        return _shown(row)
    video = row if row.get("video") is None and len(str(row.get("id", ""))) == 11 else None
    try:
        if not row["artist"]:
            row = video = await _credited(finder, row)
        track = await finder.deezer.match(row["artist"], row["title"], row["duration"], insist=True)
        if track is None and video is None and finder.radios.enabled:
            video = await finder.radios.locate(row["artist"], row["title"], row["duration"])
    except SourceError:
        track = None
    if video:
        track = track or finder.deezer.adopt(video)
        finder.full.learn({track["id"]: video["id"]})
    return _shown(track, video) if track else None


async def _credited(finder: Finder, video: dict[str, Any]) -> dict[str, Any]:
    """Une vidéo dont on n'a que le titre, souvent « Artiste - Titre » ou l'inverse. Deezer tranche."""
    parts = [p.strip() for p in video["title"].split(" - ", 1)]
    for track in await finder.deezer.search(video["title"].replace(" - ", " "), 10):
        for name, artist in ((parts[-1], parts[0]), (parts[0], parts[-1])):
            if len(parts) == 2 and same_artist(track["artist"], artist) and same_song(song_name(track["title"]), song_name(name)):
                return video | {"artist": track["artist"], "title": name}
        if len(parts) == 1 and song_name(track["title"]) == song_name(video["title"]):
            return video | {"artist": track["artist"]}
    return video | {"artist": parts[0], "title": parts[-1]} if len(parts) == 2 else video | {"artist": "YouTube"}


async def _line(finder: Finder, line: str) -> dict[str, Any] | None:
    """Une ligne « Artiste - Titre », dans n'importe quel ordre, ou un lien de titre."""
    try:
        if looks_like_url(line):
            found = await finder.links.resolve(line)
        else:
            found = await finder.deezer.search(line.replace(" - ", " "), 12)
            found = sorted(found, key=lambda t: is_imitation(t["artist"], t["title"], speed_allowed=True))
        if found:
            return _shown(found[0])
        if finder.radios.enabled and not looks_like_url(line):
            # YouTube répond toujours quelque chose : au moins la moitié des mots doivent s'y retrouver.
            words = set(norm(line).split())
            for video in (await finder.radios.search(line))[:3]:
                if len(words & set(norm(f"{video['artist']} {video['title']}").split())) * 2 >= len(words):
                    track = finder.deezer.adopt(video)
                    finder.full.learn({track["id"]: video["id"]})
                    return _shown(track, video)
    except SourceError:
        pass
    return None


def _shown(track: dict[str, Any], video: dict[str, Any] | None = None) -> dict[str, Any]:
    fields = {f: track[f] for f in ("id", "title", "artist", "cover", "duration")}
    return fields | {"has_preview": bool(track["preview"]), "video": video["id"] if video else None}
