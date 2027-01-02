"""Spotify : playlist sur le compte de l'utilisateur, et recherche d'un titre au nom du site."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting
from ..text import clean_title, norm, same_artist, versions

API = "https://api.spotify.com/v1"
BATCH = 100  # titres acceptés par envoi


class Spotify:
    def __init__(self, http: Http, token: str):
        self.http, self.headers = http, {"Authorization": f"Bearer {token}"}

    async def find(self, track: dict[str, Any]) -> str | None:
        """Même enregistrement d'après son ISRC, sinon même artiste et même titre."""
        wanted = norm(clean_title(track["title"]))
        words = clean_title(track["title"]).replace('"', " ")
        queries = [f"isrc:{track['isrc']}"] if track["isrc"] else []
        for query in (*queries, f'track:"{words}" artist:"{track["artist"].replace(chr(34), " ")}"'):
            data = await self.http.json(
                "spotify", f"{API}/search", headers=self.headers, params={"q": query, "type": "track", "limit": 10}
            )
            with expecting("spotify"):
                for item in data["tracks"]["items"]:
                    credited = any(same_artist(track["artist"], a["name"]) for a in item["artists"])
                    titled = norm(clean_title(item["name"])) == wanted
                    # L'ISRC désigne déjà l'enregistrement : un seul des deux noms suffit à le confirmer.
                    by_isrc = query.startswith("isrc:") and (credited or titled)
                    if by_isrc or (credited and titled and versions(item["name"]) == versions(track["title"])):
                        return item["uri"]
        return None

    async def publish(self, name: str, ids: list[str]) -> AsyncIterator[tuple[str, int]]:
        """Adresse de la playlist et nombre de titres ajoutés, après chaque étape."""
        created = await self.http.json(
            "spotify", f"{API}/me/playlists", method="POST", headers=self.headers,
            json={"name": name, "public": False}, once=True,
        )
        with expecting("spotify"):
            playlist, url = created["id"], created["external_urls"]["spotify"]
        yield url, 0
        for start in range(0, len(ids), BATCH):
            batch = ids[start : start + BATCH]
            await self.http.json(
                "spotify", f"{API}/playlists/{playlist}/items", method="POST", headers=self.headers,
                json={"uris": batch}, once=True,
            )
            yield url, start + len(batch)


class SpotifyCatalog:
    """Recherche officielle, avec la clé du site : aucun compte d'utilisateur n'est en jeu."""

    def __init__(self, http: Http, cache: Cache, client_id: str, secret: str):
        self.http, self.cache, self.auth = http, cache, (client_id, secret)
        self._token, self._until = "", 0.0

    async def track_id(self, track: dict[str, Any]) -> str | None:
        async def produce() -> str | None:
            try:
                uri = await Spotify(self.http, await self._access()).find(track)
            except SourceError as exc:
                if exc.status == 401:
                    self._until = 0.0  # jeton retiré avant l'heure : le prochain essai en demandera un autre
                raise
            return uri.rsplit(":", 1)[-1] if uri else None

        return await self.cache.remember("sp_track", str(track["id"]), 7 * DAY, produce)

    async def _access(self) -> str:
        if time.time() >= self._until:
            data = await self.http.json(
                "spotify", "https://accounts.spotify.com/api/token", method="POST",
                data={"grant_type": "client_credentials"}, auth=self.auth,
            )
            with expecting("spotify"):
                self._token, self._until = str(data["access_token"]), time.time() + int(data["expires_in"]) - 60
        return self._token
