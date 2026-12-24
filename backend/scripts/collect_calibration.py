"""Étape 1 de la calibration : analyse un échantillon varié de titres.

Usage : .venv/bin/python -m backend.scripts.collect_calibration
Écrit data/calibration_raw.json, utilisé ensuite par fit_calibration.
"""

from __future__ import annotations

import asyncio
import json
import random
import time

from ..app.audio.pool import AudioPool
from ..app.cache import Cache
from ..app.config import DATA_DIR
from ..app.http import Http, SourceError
from ..app.sources.deezer import Deezer
from ..app.sources.reccobeats import ReccoBeats

GENRES = [
    "rap français", "hip hop us", "trap", "boom bap", "drill", "rnb soul", "neo soul", "funk", "disco",
    "house", "deep house", "techno", "trance", "drum and bass", "dubstep", "french touch", "synthwave",
    "ambient", "lofi", "downtempo trip hop", "pop hits", "kpop", "variété française", "chanson française",
    "indie rock", "indie folk", "classic rock", "hard rock", "metal", "punk rock", "grunge", "shoegaze",
    "post rock", "blues", "jazz", "bossa nova", "classique piano", "orchestral film", "reggae", "dub",
    "afrobeat", "amapiano", "reggaeton", "salsa", "country", "gospel", "raï", "flamenco",
]
PER_GENRE = 12


async def main() -> None:
    started = time.time()
    rng = random.Random(7)
    http, cache, pool = Http(), Cache(DATA_DIR / "cache.sqlite"), AudioPool()
    pool.start()
    deezer, recco = Deezer(http, cache), ReccoBeats(http, cache)

    async def sample(genre: str) -> list[dict]:
        playlists = [p for p in await deezer.search_playlists(genre) if 30 <= p["size"] <= 400][:2]
        picked: dict[int, dict] = {}
        for playlist in playlists:
            tracks = [t for t in await deezer.playlist_tracks(playlist["id"]) if t["preview"] and t["isrc"]]
            rng.shuffle(tracks)
            for t in tracks[: PER_GENRE // 2]:
                picked[t["id"]] = t | {"genre": genre, "playlist": playlist["id"]}
        return list(picked.values())

    groups = await asyncio.gather(*(sample(g) for g in GENRES), return_exceptions=True)
    tracks = {t["id"]: t for g in groups if not isinstance(g, BaseException) for t in g}
    features = await recco.features([t["isrc"] for t in tracks.values()])
    print(f"{len(tracks)} titres, {len(features)} avec ReccoBeats, {time.time() - started:.0f}s", flush=True)

    async def study(track: dict) -> dict | None:
        try:
            audio = await pool.analyze((await http.request("audio", "GET", track["preview"])).content)
        except SourceError:
            return None
        if "error" in audio:
            print("ignoré", track["title"], audio["error"], flush=True)
            return None
        keep = ("id", "artist", "title", "isrc", "genre", "playlist")
        return {k: track[k] for k in keep} | {"audio": audio, "recco": features.get(track["isrc"])}

    rows = [r for r in await asyncio.gather(*(study(t) for t in tracks.values())) if r]
    (DATA_DIR / "calibration_raw.json").write_text(json.dumps(rows))
    print(f"{len(rows)} titres analysés en {time.time() - started:.0f}s", flush=True)
    pool.close()
    await http.close()


if __name__ == "__main__":
    asyncio.run(main())
