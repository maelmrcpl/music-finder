"""API HTTP : autocomplétion, recherche progressive, extraits audio et état des sources."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .audio.pool import AudioPool
from .cache import Cache
from .config import DATA_DIR, FRONTEND_DIST, MODEL_PATH
from .http import Http, SourceError
from .pipeline import Finder, TrackNotFound
from .scoring.engine import DEFAULT_WEIGHTS
from .sources.links import looks_like_url, parse_link
from .text import is_imitation

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("music-finder")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    http, cache, pool = Http(), Cache(DATA_DIR / "cache.sqlite"), AudioPool()
    pool.start()
    app.state.finder = Finder(http, cache, pool)
    yield
    pool.close()
    await http.close()
    cache.close()


app = FastAPI(title="Music Similarity Finder", lifespan=lifespan)


def _finder(request: Request) -> Finder:
    return request.app.state.finder


@app.exception_handler(SourceError)
async def source_error(_: Request, exc: SourceError) -> JSONResponse:
    return JSONResponse({"detail": f"{exc.source} n'a pas répondu : {exc.message}"}, status_code=502)


@app.get("/api/search")
async def search(request: Request, q: str = Query(min_length=1, max_length=300)) -> dict[str, Any]:
    """Suggestions pour un texte libre, ou le titre visé par une URL."""
    finder, query = _finder(request), q.strip()
    if looks_like_url(query):
        if parse_link(query) is None:
            raise HTTPException(422, "Lien non reconnu. Colle un lien de titre Deezer, Spotify ou YouTube.")
        try:
            track = await finder.links.resolve(query)
        except SourceError as exc:
            if exc.status not in (400, 401, 403, 404):
                raise
            track = None  # vidéo privée, supprimée ou identifiant faux
        if track is None:
            raise HTTPException(404, "Aucun titre trouvé pour ce lien.")
        tracks = [track]
    else:
        found = await finder.deezer.search(query, 12) if query else []
        # Karaokés et reprises passent après les titres originaux.
        tracks = sorted(found, key=lambda t: is_imitation(t["artist"], t["title"]))[:8]
    fields = ("id", "title", "artist", "album", "cover", "duration")
    return {"tracks": [{f: t[f] for f in fields} for t in tracks]}


@app.get("/api/similar/stream")
async def similar_stream(
    request: Request, track_id: int = Query(gt=0), refresh: bool = False
) -> StreamingResponse:
    """Résultats progressifs au format Server-Sent Events."""

    async def events() -> AsyncIterator[str]:
        try:
            async for event in _finder(request).similar(track_id, refresh=refresh):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except TrackNotFound as exc:
            yield _failure(str(exc))
        except SourceError as exc:
            yield _failure(f"{exc.source} n'a pas répondu : {exc.message}")
        except Exception:
            log.exception("Recherche interrompue pour %s", track_id)
            yield _failure("La recherche a échoué. Réessaie dans un instant.")

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _failure(message: str) -> str:
    return f"data: {json.dumps({'type': 'failure', 'message': message}, ensure_ascii=False)}\n\n"


@app.get("/api/similar")
async def similar(request: Request, track_id: int = Query(gt=0), refresh: bool = False) -> dict[str, Any]:
    """Même recherche en une seule réponse, pour un usage en script."""
    source, tracks, last = None, {}, {}
    try:
        async for event in _finder(request).similar(track_id, refresh=refresh):
            if event["type"] == "source":
                source = event["track"]
            elif event["type"] in ("results", "update"):
                tracks |= {t["id"]: t for t in event["tracks"]}
            elif event["type"] == "done":
                last = event
    except TrackNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    ranked = sorted(tracks.values(), key=lambda t: -t["score"])
    return {"source": source, "tracks": ranked, "stats": last.get("stats"), "warnings": last.get("warnings", [])}


@app.get("/api/preview/{track_id}")
async def preview(request: Request, track_id: int) -> RedirectResponse:
    """Redirige vers l'extrait de 30 s, avec un lien toujours valide."""
    try:
        url = await _finder(request).preview_url(track_id)
    except TrackNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    if not url:
        raise HTTPException(404, "Pas d'extrait disponible pour ce titre.")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@app.get("/api/config")
async def config(request: Request) -> dict[str, Any]:
    return {"weights": DEFAULT_WEIGHTS, "lastfm": _finder(request).lastfm.enabled}


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    finder = _finder(request)
    return {
        "ok": True, "model": MODEL_PATH.exists(), "lastfm": finder.lastfm.enabled,
        "sources": finder.http.health, "cache": finder.cache.stats(),
    }


if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
