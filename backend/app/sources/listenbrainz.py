"""ListenBrainz Labs : co-écoutes réelles, tags communautaires et correspondances d'identifiants."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from ..cache import Cache
from ..config import DAY
from ..http import Http, SourceError, expecting
from ..text import clean_title, norm, same_artist, title_within, versions

API = "https://labs.api.listenbrainz.org"
ALGORITHM = "session_based_days_7500_session_300_contribution_5_threshold_15_limit_50_skip_30"
BATCH = 80


class ListenBrainz:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def _post(self, dataset: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        data = await self.http.json("listenbrainz", f"{API}/{dataset}/json", method="POST", json=rows)
        if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
            raise SourceError("listenbrainz", "réponse inattendue")
        return data

    async def recording_ids(self, artist: str, title: str) -> list[str]:
        """Enregistrements MusicBrainz correspondant au titre (hors reprises, remix et lives).

        Si une des requêtes échoue, l'erreur porte ce qui a été trouvé et rien n'est mémorisé.
        """

        async def produce() -> list[str]:
            wanted = norm(clean_title(title))
            queries = dict.fromkeys([f"{artist} {title}", f"{artist} {clean_title(title)}"])
            results = await asyncio.gather(
                self._post("acr-lookup", [{"artist_credit_name": artist, "recording_name": clean_title(title)}]),
                *(self._post("recording-search", [{"query": q}]) for q in queries),
                return_exceptions=True,
            )
            failures = [r for r in results if isinstance(r, SourceError)]
            for result in results:
                if isinstance(result, BaseException) and not isinstance(result, SourceError):
                    raise result
            ids: list[str] = []
            for rows in results:
                if isinstance(rows, SourceError):
                    continue
                for row in rows:
                    name = row.get("recording_name") or ""
                    found = norm(clean_title(name))
                    if (
                        row.get("recording_mbid")
                        and same_artist(artist, row.get("artist_credit_name") or "")
                        and (found == wanted or title_within(wanted, found) or title_within(found, wanted))
                        and not (versions(name) - versions(title))
                    ):
                        ids.append(row["recording_mbid"])
            unique = list(dict.fromkeys(ids))[:8]
            if failures:
                raise SourceError("listenbrainz", failures[0].message, failures[0].status, partial=unique)
            return unique

        return await self.cache.remember(
            "lb_ids2", f"{norm(artist)}|{norm(title)}", 30 * DAY, produce, discovery=True
        )

    async def spotify_id(self, artist: str, album: str, title: str) -> str | None:
        """Identifiant Spotify d'après les noms, pour un titre dont le code ISRC est inconnu ailleurs."""

        async def produce() -> str | None:
            rows = await self._post(
                "spotify-id-from-metadata", [{"artist_name": artist, "release_name": album, "track_name": title}]
            )
            with expecting("listenbrainz"):
                found = (rows[0].get("spotify_track_ids") or [None])[0] if rows else None
            return found if found and re.fullmatch(r"[A-Za-z0-9]{22}", str(found)) else None

        return await self.cache.remember("lb_spotify", f"{norm(artist)}|{norm(album)}|{norm(title)}", 7 * DAY, produce)

    async def similar(self, recording_ids: list[str]) -> list[dict[str, Any]]:
        """Titres écoutés dans les mêmes sessions, avec un score de co-écoute."""
        if not recording_ids:
            return []

        async def produce() -> list[dict[str, Any]]:
            rows = await self._post(
                "similar-recordings", [{"recording_mbids": recording_ids, "algorithm": ALGORITHM}]
            )
            best: dict[str, dict[str, Any]] = {}
            with expecting("listenbrainz"):
                for row in rows:
                    mbid = row.get("recording_mbid")
                    if not mbid or not row.get("recording_name"):
                        continue
                    item = {
                        "mbid": mbid,
                        "title": row["recording_name"],
                        "artist": row.get("artist_credit_name") or "",
                        "score": float(row.get("score") or 0),
                    }
                    if mbid not in best or best[mbid]["score"] < item["score"]:
                        best[mbid] = item
            return sorted(best.values(), key=lambda r: -r["score"])

        return await self.cache.remember("lb_similar", ",".join(sorted(recording_ids)), 14 * DAY, produce, discovery=True)

    async def _bulk(self, ns: str, keys: list[str], ttl: float, fetch: Any) -> dict[str, Any]:
        """Lit le cache clé par clé, puis complète par lots."""
        keys = list(dict.fromkeys(k for k in keys if k))
        known = self.cache.get_many(ns, keys)
        missing = [k for k in keys if k not in known]
        failures: list[SourceError] = []

        async def one(batch: list[str]) -> None:
            try:
                with expecting("listenbrainz"):
                    found = await fetch(batch)
            except SourceError as exc:
                failures.append(exc)
                return
            values = {k: found.get(k) for k in batch}
            self.cache.set_many(ns, values, ttl)
            known.update(values)

        await asyncio.gather(*(one(missing[i : i + BATCH]) for i in range(0, len(missing), BATCH)))
        result = {k: v for k, v in known.items() if v}
        if failures:
            raise SourceError("listenbrainz", failures[0].message, failures[0].status, partial=result)
        return result

    async def lookup_ids(self, songs: dict[str, tuple[str, str]]) -> dict[str, str]:
        """Associe des couples (artiste, titre) à un identifiant MusicBrainz, par lots."""

        async def fetch(batch: list[str]) -> dict[str, str]:
            rows = await self._post(
                "acr-lookup",
                [{"artist_credit_name": songs[k][0], "recording_name": clean_title(songs[k][1])} for k in batch],
            )
            return {
                batch[r["index"]]: r["recording_mbid"]
                for r in rows
                if r.get("recording_mbid") and 0 <= r.get("index", -1) < len(batch)
            }

        return await self._bulk("lb_lookup2", list(songs), 30 * DAY, fetch)

    async def spotify_ids(self, mbids: list[str]) -> dict[str, list[str]]:
        async def fetch(batch: list[str]) -> dict[str, list[str]]:
            rows = await self._post("spotify-id-from-mbid", [{"recording_mbid": m} for m in batch])
            return {r["recording_mbid"]: r.get("spotify_track_ids") or [] for r in rows}

        return await self._bulk("lb_spotify", mbids, 30 * DAY, fetch)

    async def tags(self, mbids: list[str]) -> dict[str, dict[str, float]]:
        """Tags pondérés : un tag posé sur le titre compte plus que sur l'album ou l'artiste."""
        weight = {"recording": 1.0, "release-group": 0.7, "artist": 0.5}

        async def fetch(batch: list[str]) -> dict[str, dict[str, float]]:
            rows = await self._post("bulk-tag-lookup", [{"recording_mbid": m} for m in batch])
            result: dict[str, dict[str, float]] = {}
            for row in rows:
                tag, count = row.get("tag"), row.get("tag_count") or 0
                if not tag or count <= 0:
                    continue
                bag = result.setdefault(row["recording_mbid"], {})
                value = weight.get(row.get("source"), 0.5) * min(count, 20) ** 0.5
                bag[tag] = max(bag.get(tag, 0.0), round(value, 3))
            return result

        return await self._bulk("lb_tags", mbids, 30 * DAY, fetch)
