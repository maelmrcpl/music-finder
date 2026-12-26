"""Wikidata (données CC0) : vidéos officielles des chansons d'un artiste, et son article Wikipédia."""

from __future__ import annotations

import json
from typing import Any

from ..cache import Cache
from ..config import DAY
from ..http import Http, expecting
from ..text import clean_title, norm, versions

API = "https://query.wikidata.org/sparql"
BATCH = 40  # artistes par requête : au-delà, les plus prolifiques la font échouer


class Wikidata:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def _ask(self, query: str) -> list[dict[str, str]]:
        data = await self.http.json(
            "wikidata", API, method="POST", data={"query": query}, headers={"Accept": "application/sparql-results+json"}
        )
        with expecting("wikidata"):
            return [{k: str(v["value"]) for k, v in row.items()} for row in data["results"]["bindings"]]

    async def videos(self, artist_ids: list[int]) -> dict[int, dict[str, list[str]]]:
        """Pour chaque artiste (identifiant Deezer) : titre normalisé -> vidéos YouTube."""
        keys = [str(int(i)) for i in dict.fromkeys(artist_ids) if i]
        known = self.cache.get_many("wd_videos", keys)
        missing = [k for k in keys if k not in known]
        for start in range(0, len(missing), BATCH):
            batch = missing[start : start + BATCH]
            rows = await self._ask(
                "SELECT ?d ?v ?l WHERE { VALUES ?d { %s } ?a wdt:P2722 ?d . ?s wdt:P175 ?a ; wdt:P1651 ?v ; "
                "rdfs:label|skos:altLabel ?l }" % " ".join(json.dumps(k) for k in batch)
            )
            found: dict[str, dict[str, list[str]]] = {k: {} for k in batch}
            with expecting("wikidata"):
                for row in rows:
                    if versions(row["l"]):
                        continue  # « … (live) » : ce n'est pas l'enregistrement cherché
                    videos = found[row["d"]].setdefault(norm(clean_title(row["l"])), [])
                    if row["v"] not in videos and len(videos) < 3:
                        videos.append(row["v"])
            self.cache.set_many("wd_videos", found, 30 * DAY)
            known |= found
        return {int(k): v for k, v in known.items() if v}

    @staticmethod
    def pick(songs: dict[str, list[str]], title: str) -> list[str]:
        """Vidéos d'un titre. Une version live ou remixée n'a pas celle de l'original."""
        return [] if versions(title) else songs.get(norm(clean_title(title)), [])

    async def article(self, artist_id: int) -> dict[str, Any] | None:
        """Article Wikipédia d'un artiste, en français si possible : langue et titre de la page."""

        async def produce() -> dict[str, Any] | None:
            rows = await self._ask(
                'SELECT ?t ?w WHERE { ?a wdt:P2722 "%d" . ?p schema:about ?a ; schema:name ?t ; schema:isPartOf ?w . '
                "VALUES ?w { <https://fr.wikipedia.org/> <https://en.wikipedia.org/> } }" % int(artist_id)
            )
            with expecting("wikidata"):
                pages = {row["w"].removeprefix("https://")[:2]: row["t"] for row in rows}
            lang = next((code for code in ("fr", "en") if code in pages), None)
            return {"lang": lang, "title": pages[lang]} if lang else None

        return await self.cache.remember("wd_article", str(int(artist_id)), 30 * DAY, produce)
