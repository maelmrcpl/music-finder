"""ReccoBeats : tempo, tonalité et caractéristiques acoustiques (0 à 1)."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting

API = "https://api.reccobeats.com/v1"
BATCH = 40  # maximum accepté par l'API
FIELDS = (
    "acousticness", "danceability", "energy", "instrumentalness", "speechiness",
    "valence", "tempo", "key", "mode",
)


class ReccoBeats:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def features(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        """Features indexées par l'identifiant demandé (ISRC ou identifiant Spotify)."""
        ids = [i for i in dict.fromkeys(ids) if i]
        known = self.cache.get_many("rb_features", ids)
        missing = [i for i in ids if i not in known]
        failures: list[SourceError] = []

        async def fetch(batch: list[str]) -> None:
            try:
                data = await self.http.json(
                    "reccobeats", f"{API}/audio-features", params={"ids": ",".join(batch)}
                )
            except SourceError as exc:
                failures.append(exc)
                return
            found: dict[str, Any] = {}
            try:
                with expecting("reccobeats"):
                    for row in data["content"]:
                        if row.get("tempo") is None or row.get("energy") is None:
                            continue
                        features = {f: row.get(f) for f in FIELDS} | {"isrc": row.get("isrc")}
                        spotify_id = (row.get("href") or "").rsplit("/", 1)[-1]
                        for key in (row.get("isrc"), spotify_id):
                            if key:
                                found.setdefault(key, features)
            except SourceError as exc:
                failures.append(exc)
                return
            wanted = {i: found[i] for i in batch if i in found}
            self.cache.set_many("rb_features", wanted, 180 * DAY)
            self.cache.set_many("rb_features", {i: None for i in batch if i not in found}, 7 * DAY)
            known.update(wanted)

        await asyncio.gather(*(fetch(missing[i : i + BATCH]) for i in range(0, len(missing), BATCH)))
        result = {k: v for k, v in known.items() if v}
        if failures:
            raise SourceError("reccobeats", failures[0].message, failures[0].status, partial=result)
        return result

    async def spotify_id(self, isrc: str) -> str | None:
        """Identifiant Spotify d'un enregistrement."""

        async def produce() -> str | None:
            data = await self.http.json("reccobeats", f"{API}/track", params={"ids": isrc})
            with expecting("reccobeats"):
                for row in data["content"]:
                    found = (row.get("href") or "").rsplit("/", 1)[-1]
                    if re.fullmatch(r"[A-Za-z0-9]{22}", found):
                        return found
            return None

        return await self.cache.remember("rb_spotify", isrc, 30 * DAY, produce)

    async def track_by_spotify_id(self, spotify_id: str) -> dict[str, Any] | None:
        async def produce() -> dict[str, Any] | None:
            data = await self.http.json("reccobeats", f"{API}/track", params={"ids": spotify_id})
            with expecting("reccobeats"):
                rows = data["content"]
                if not rows:
                    return None
                return {
                    "title": rows[0].get("trackTitle") or "",
                    "artist": (rows[0].get("artists") or [{}])[0].get("name") or "",
                    "isrc": rows[0].get("isrc"),
                }

        return await self.cache.remember("rb_track", spotify_id, 30 * DAY, produce)
