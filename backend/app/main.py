"""API HTTP : autocomplétion, recherche progressive, extraits audio et état des sources."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .accounts import Store, StoreError
from .audio.pool import AudioPool
from .broadcast import Interrupted
from .cache import Cache
from .config import ALLOWED_HOSTS, AUDIO_ANALYSIS, CACHE_MAX_MB, DATA_DIR, DATABASE_URL, FRONTEND_DIST, MODEL_PATH
from .http import Http, SourceError
from .pipeline import MAX_DEPTH, MAX_SOURCES, SOURCE_NAMES, Finder, TooBusy, TrackNotFound
from .security import HEADERS, SecurityHeaders, Throttle, visitor
from .sources.links import looks_like_url, parse_link
from .text import clean_title, is_imitation, original_artist, same_artist
from .radio_api import Slowed
from .radio_api import router as radio_router
from .share_api import router as share_router
from .user_api import router as user_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("music-finder")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    http, cache, pool = Http(), Cache(DATA_DIR / "cache.sqlite"), AudioPool()
    if removed := cache.trim(CACHE_MAX_MB * 1_000_000, compact=True):
        log.info("Cache allégé de %d entrées", removed)
    if AUDIO_ANALYSIS and not pool.threaded:  # dans le serveur même, la préparation ralentirait la première réponse
        pool.start()
    app.state.store = Store(DATABASE_URL) if DATABASE_URL else None
    app.state.finder = Finder(http, cache, pool, app.state.store)
    app.state.loop = asyncio.get_running_loop()
    yield
    await app.state.finder.close()
    pool.close(force=True)
    await http.close()
    cache.close()
    if app.state.store:
        app.state.store.close()


app = FastAPI(title="Music Finder", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.add_middleware(SecurityHeaders)
app.include_router(user_router)
app.include_router(radio_router)
app.include_router(share_router)


MAX_ID = 10**15
TrackIds = Annotated[list[Annotated[int, Field(gt=0, lt=MAX_ID)]], Query(alias="track_id", min_length=1, max_length=MAX_SOURCES)]
LookAhead = Annotated[list[Annotated[int, Field(gt=0, lt=MAX_ID)]], Query(alias="track_id", min_length=1, max_length=12)]
Depth = Annotated[int, Query(ge=1, le=MAX_DEPTH)]


# Large pour une personne, court pour un robot. Les recherches coûtent le plus.
SEARCHES, LOOKUPS = Throttle(20), Throttle(150)


def _limit(throttle: Throttle, request: Request, cost: int = 1) -> None:
    if not throttle.allows(visitor(request), cost):
        raise HTTPException(429, "Trop de demandes à la suite. Réessaie dans une minute.", {"Retry-After": "60"})


def _finder(request: Request) -> Finder:
    return request.app.state.finder


@app.exception_handler(SourceError)
async def source_error(_: Request, exc: SourceError) -> JSONResponse:
    return JSONResponse({"detail": _unavailable(exc)}, status_code=422 if (exc.status or 500) < 500 else 502)


@app.exception_handler(StoreError)
async def store_error(_: Request, __: StoreError) -> JSONResponse:
    return JSONResponse({"detail": "Les comptes sont indisponibles pour le moment. Réessaie dans un instant."}, 503)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Demande invalide."}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    known = {404: "Adresse inconnue.", 405: "Méthode non autorisée."}
    generic = exc.detail in ("Not Found", "Method Not Allowed")
    detail = known.get(exc.status_code, exc.detail) if generic else exc.detail
    return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    log.error("Erreur inattendue", exc_info=exc)
    return JSONResponse({"detail": "Une erreur est survenue. Réessaie dans un instant."}, 500, HEADERS)


def _unavailable(exc: SourceError) -> str:
    name = SOURCE_NAMES.get(exc.source, exc.source)
    if exc.status and exc.status < 500:
        return f"{name} n’accepte pas cette recherche. Essaie avec d’autres mots."
    return f"{name} ne répond pas pour le moment. Réessaie dans un instant."


@app.get("/api/search")
async def search(request: Request, q: str = Query(min_length=1, max_length=300)) -> dict[str, Any]:
    """Suggestions pour un texte libre, ou le titre visé par une URL."""
    finder, query = _finder(request), q.strip()
    if looks_like_url(query):
        if parse_link(query) is None:
            raise HTTPException(422, "Lien non reconnu. Colle un lien de titre Deezer, Spotify ou YouTube.")
        try:
            tracks = await finder.links.resolve(query)
        except SourceError as exc:
            if exc.status not in (400, 401, 403, 404):
                raise
            tracks = []  # vidéo privée, supprimée ou identifiant faux
        if not tracks:
            raise HTTPException(404, "Aucun titre trouvé pour ce lien. Essaie avec l’artiste et le titre.")
    else:
        found = await finder.deezer.search(query, 12, direct=True) if query else []
        # Beaucoup de karaokés et pas l'original : ils le nomment souvent, en lettres latines que Deezer reconnaît mieux.
        names = [(original_artist(t["title"]), t["title"]) for t in found]
        names = sorted((n for n in names if n[0]), key=lambda n: not n[0].isascii())
        copies = sum(is_imitation(t["artist"], t["title"]) for t in found)
        if names and copies * 2 >= len(found) and not any(same_artist(n, t["artist"]) for n, _ in names for t in found):
            title = clean_title(names[0][1]).split(" -")[0].split(" Key")[0]
            try:
                found = await finder.deezer.search(f"{names[0][0]} {title}", 12, direct=True) + found
                found = list({t["id"]: t for t in found}.values())
            except SourceError:
                pass  # les premiers résultats valent mieux qu'une erreur
        # Karaokés et reprises passent après les titres originaux.
        tracks = sorted(found, key=lambda t: is_imitation(t["artist"], t["title"]))[:8]
    fields = ("id", "title", "artist", "album", "cover", "duration")
    return {"tracks": [{f: t[f] for f in fields} for t in tracks]}


@app.get("/api/similar/stream")
async def similar_stream(
    request: Request, track_ids: TrackIds, refresh: bool = False, depth: Depth = 1, slowed: Slowed = "pareil"
) -> StreamingResponse:
    """Résultats progressifs au format Server-Sent Events, pour un à trois titres de départ."""
    allowed = SEARCHES.allows(visitor(request))

    async def events() -> AsyncIterator[str]:
        if not allowed:  # EventSource ne lit pas les réponses en erreur : le refus passe par le flux
            yield _failure("Trop de recherches à la suite. Réessaie dans une minute.")
            return
        try:
            async for event in _finder(request).similar(*track_ids, refresh=refresh, depth=depth, slowed=slowed):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except TrackNotFound as exc:
            yield _failure(str(exc), retry=False)
        except SourceError as exc:
            yield _failure(_unavailable(exc))
        except (TooBusy, Interrupted) as exc:
            yield _failure(str(exc))
        except Exception:
            log.exception("Recherche interrompue pour %s", track_ids)
            yield _failure("La recherche a échoué. Réessaie dans un instant.")

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _failure(message: str, *, retry: bool = True) -> str:
    event = {"type": "failure", "message": message, "retry": retry}
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/api/similar")
async def similar(
    request: Request, track_ids: TrackIds, refresh: bool = False, depth: Depth = 1, slowed: Slowed = "pareil"
) -> dict[str, Any]:
    """Même recherche en une seule réponse, pour un usage en script."""
    _limit(SEARCHES, request)
    sources, tracks, last = [], {}, {}
    try:
        async for event in _finder(request).similar(*track_ids, refresh=refresh, depth=depth, slowed=slowed):
            if event["type"] == "source":
                sources = event["tracks"]
            elif event["type"] == "results":  # liste complète, qui remplace la précédente
                tracks = {t["id"]: t for t in event["tracks"]}
            elif event["type"] == "update":
                tracks |= {t["id"]: t for t in event["tracks"]}
            elif event["type"] == "done":
                last = event
    except TrackNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except (TooBusy, Interrupted) as exc:
        raise HTTPException(503, str(exc)) from None
    return {"source": sources[0], "sources": sources, "tracks": list(tracks.values()), "stats": last.get("stats"), "warnings": last.get("warnings", [])}


@app.get("/api/preview/{track_id}")
async def preview(request: Request, track_id: Annotated[int, Path(gt=0, lt=MAX_ID)]) -> RedirectResponse:
    """Redirige vers l'extrait de 30 s, avec un lien toujours valide."""
    try:
        url = await _finder(request).preview_url(track_id, direct=True)
    except TrackNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    if not url:
        raise HTTPException(404, "Pas d’extrait disponible pour ce titre.")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@app.get("/api/full/{track_id}")
async def full_track(
    request: Request, response: Response, track_id: Annotated[int, Path(gt=0, lt=MAX_ID)]
) -> dict[str, Any]:
    """Où écouter ce titre en entier : identifiants pour les lecteurs officiels de YouTube, Spotify et Deezer."""
    _limit(LOOKUPS, request)
    found = await _finder(request).full.find(track_id, visitor(request))
    if found is None:
        raise HTTPException(404, "Titre introuvable.")
    # Les mêmes titres reviennent souvent : l'hébergeur peut répondre à notre place.
    shared = 86_400 if found["youtube"] and found["identified"] else 3600
    response.headers["Cache-Control"] = f"public, max-age=300, s-maxage={shared}" if found["complete"] else "no-store"
    return found


@app.get("/api/videos")
async def videos(request: Request, track_ids: LookAhead) -> dict[str, list[str]]:
    """Vidéos déjà connues de plusieurs titres d'un coup, pour l'écoute continue. Ne consomme pas le quota de YouTube."""
    _limit(LOOKUPS, request, len(track_ids))
    found = await asyncio.gather(*(_finder(request).full.known_videos(i) for i in dict.fromkeys(track_ids)))
    return {str(i): v for i, v in zip(dict.fromkeys(track_ids), found)}


@app.get("/api/services")
async def services(request: Request, track_ids: LookAhead) -> dict[str, dict[str, Any]]:
    """Identifiants Spotify et Deezer de plusieurs titres d'un coup, pour qui n'écoute pas avec YouTube."""
    _limit(LOOKUPS, request, len(track_ids))
    found = await asyncio.gather(*(_finder(request).full.elsewhere(i) for i in dict.fromkeys(track_ids)))
    return {str(i): v for i, v in zip(dict.fromkeys(track_ids), found)}


@app.get("/api/video")
async def video(request: Request, url: str = Query(min_length=1, max_length=300)) -> dict[str, str]:
    """Vérifie une vidéo YouTube proposée par l'utilisateur."""
    _limit(LOOKUPS, request)
    parsed = parse_link(url)
    if parsed is None or parsed[0] != "youtube":
        raise HTTPException(422, "Colle le lien d’une vidéo YouTube.")
    found = await _finder(request).full.video(parsed[1])
    if found is None:
        raise HTTPException(404, "Cette vidéo n’existe plus, ou son auteur interdit de la lire ailleurs que sur YouTube.")
    return found


@app.get("/api/artist/{track_id}")
async def artist(
    request: Request, response: Response, track_id: Annotated[int, Path(gt=0, lt=MAX_ID)]
) -> dict[str, Any]:
    """Article complet sur l'artiste d'un titre."""
    _limit(LOOKUPS, request)
    try:
        article = await _finder(request).artist_article(track_id)
    except TrackNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    if article is None:
        raise HTTPException(404, "Wikipédia n’a pas encore d’article sur cet artiste.")
    response.headers["Cache-Control"] = "public, max-age=3600, s-maxage=86400"
    return article


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    finder = _finder(request)
    return {
        "ok": True, "model": MODEL_PATH.exists(), "lastfm": finder.lastfm.enabled,
        "sources": finder.http.health, "cache": finder.cache.stats(),
    }


@app.get("/api/{path:path}")
async def unknown(path: str) -> None:
    raise HTTPException(404, "Adresse inconnue.")


class Frontend(StaticFiles):
    """Fichiers de l'interface. Une adresse inconnue affiche la page « introuvable » de l'application."""

    async def get_response(self, path: str, scope: Any) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path.replace("\\", "/").startswith("assets/"):  # Windows sépare par « \\ »
                raise
            return FileResponse(FRONTEND_DIST / "index.html", status_code=404)


if FRONTEND_DIST.exists():
    app.mount("/", Frontend(directory=FRONTEND_DIST, html=True), name="frontend")
