"""API liée à une personne : connexion Google, sélection synchronisée et export en playlist."""

from __future__ import annotations

import json
import logging
import re
import secrets
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from .accounts import SESSION_SECONDS, Store, StoreError
from .exports import EXPORTERS, MAX_TRACKS, NAMES, export
from .http import SourceError
from .oauth import SERVICES, YOUTUBE_SCOPE, Flow, Service, authorization_url, exchange, identity
from .radio_api import Discovery, Intensity, Slowed, Video
from .radio_api import Text as Title

log = logging.getLogger("music-finder")
router = APIRouter(prefix="/api")

SESSION_COOKIE = "mf_session"
FLOW_COOKIE = "mf_flow"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


# ------------------------------------------------------------------- connexion


def _is_local(request: Request) -> bool:
    return request.url.hostname in LOCAL_HOSTS


def _redirect_uri(request: Request, service: str) -> str:
    """Adresse de retour, à déclarer telle quelle chez le service."""
    host = request.url.netloc
    if service == "spotify" and request.url.hostname == "localhost":
        host = host.replace("localhost", "127.0.0.1")  # Spotify refuse « localhost »
    return f"{'http' if _is_local(request) else 'https'}://{host}/api/connect/{service}/callback"


def _set_cookie(request: Request, response: Response, name: str, value: str, seconds: int, path: str = "/") -> None:
    response.set_cookie(
        name, value, max_age=seconds, path=path, httponly=True, samesite="lax", secure=not _is_local(request)
    )


def _service(request: Request, name: str) -> Service:
    service = SERVICES.get(name)
    if service is None or not service.ready or (name == "google" and _store(request) is None):
        raise HTTPException(404, "Cette connexion n’est pas disponible.")
    return service


@router.get("/connect/{name}")
async def connect(request: Request, name: str, then: str = "/", parrain: str = "") -> RedirectResponse:
    """Envoie vers la page d'autorisation du service. `then` : page de l'application où revenir."""
    service = _service(request, name)
    if not re.fullmatch(r"/(?:\?[\w=&%.-]*)?", then):
        raise HTTPException(422, "Demande invalide.")
    flow = Flow(name, then, parrain if re.fullmatch(r"[\w-]{8}", parrain) else "")
    response = RedirectResponse(authorization_url(service, flow, _redirect_uri(request, name)), 302)
    _set_cookie(request, response, FLOW_COOKIE, flow.pack(), 600, "/api/connect")
    return response


@router.get("/connect/{name}/callback")
async def connected(request: Request, name: str, code: str = "", state: str = "") -> RedirectResponse:
    service = _service(request, name)
    flow = Flow.unpack(request.cookies.get(FLOW_COOKIE, ""))
    if flow is None and request.url.hostname == "127.0.0.1":
        # Parti de « localhost », revenu sur 127.0.0.1 à la demande de Spotify : le cookie est resté là-bas.
        return RedirectResponse(str(request.url.replace(netloc=request.url.netloc.replace("127.0.0.1", "localhost"))), 302)
    if flow is None or flow.service != name or not secrets.compare_digest(flow.state.encode(), state.encode()):
        return _back("/", probleme="expire")
    if not code:
        return _back(flow.then, probleme="refus")
    try:
        tokens = await exchange(request.app.state.finder.http, service, flow, code, _redirect_uri(request, name))
        if name == "google":
            person = identity(tokens, service.client_id, flow.nonce)
            token = await run_in_threadpool(_store(request).sign_in, person["sub"], person["email"], person["name"], flow.invitation)
    except (SourceError, StoreError) as exc:
        log.warning("Connexion %s refusée : %s %s", name, exc, getattr(exc, "body", "")[:300])
        return _back(flow.then, probleme="echec")
    if name == "google":
        response = _back(flow.then, connexion=name)
        _set_cookie(request, response, SESSION_COOKIE, token, SESSION_SECONDS)
        return response
    if name == "youtube" and YOUTUBE_SCOPE not in str(tokens.get("scope", "")).split():
        return _back(flow.then, probleme="refus")  # case décochée sur la page de Google
    # Le jeton ne quitte pas ce navigateur et disparaît avec sa validité : le serveur ne le garde pas.
    seconds = tokens.get("expires_in")
    seconds = min(int(seconds), 3600) if isinstance(seconds, (int, float)) else 3600
    response = _back(flow.then, connexion=name)
    _set_cookie(request, response, f"mf_{name}", tokens["access_token"], max(60, seconds - 60), "/api/export")
    return response


def _back(then: str, **news: str) -> RedirectResponse:
    response = RedirectResponse(f"{then}{'&' if '?' in then else '?'}{urlencode(news)}", 302)
    response.delete_cookie(FLOW_COOKIE, path="/api/connect")
    return response


# ---------------------------------------------------------------------- compte


def _store(request: Request) -> Store | None:
    return getattr(request.app.state, "store", None)


def _person(request: Request) -> dict[str, str] | None:
    store, token = _store(request), request.cookies.get(SESSION_COOKIE)
    return store.user(token) if store and token else None


def _signed_in(request: Request) -> dict[str, str]:
    person = _person(request)
    if person is None:
        raise HTTPException(401, "Connecte-toi pour continuer.")
    return person


Person = Annotated[dict[str, str], Depends(_signed_in)]


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    available = _store(request) is not None and SERVICES["google"].ready
    return {"available": available, "user": _person(request) if available else None}


@router.get("/invitation")
def invitation(request: Request, person: Person) -> dict[str, Any]:
    """Code de parrainage de la personne, et combien de comptes il a amenés. Rien n'est donné en échange."""
    return _store(request).invitation(person["id"])


@router.post("/logout")
def logout(request: Request) -> Response:
    if (store := _store(request)) and (token := request.cookies.get(SESSION_COOKIE)):
        store.sign_out(token)
    return _signed_out()


@router.delete("/me")
def delete_account(request: Request, person: Person) -> Response:
    _store(request).delete_user(person["id"])
    return _signed_out()


def _signed_out() -> Response:
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE)
    for name in EXPORTERS:  # ordinateur partagé : les autorisations d'export partent aussi
        response.delete_cookie(f"mf_{name}", path="/api/export")
    return response


Text = Annotated[str, StringConstraints(max_length=500)]
Link = Annotated[str, StringConstraints(max_length=1000, pattern=r"^(?:https://.*)?$")]


class Recent(BaseModel):
    id: int = Field(gt=0, lt=10**15)
    title: Text
    artist: Text
    cover: Link = ""


class Saved(Recent):
    album: Text = ""
    link: Link = ""
    isrc: Text | None = None
    bpm: float | None = None
    key: Text | None = None
    camelot: Text | None = None
    has_preview: bool = False
    waveform: list[int] | None = Field(None, max_length=200)
    loudness: float | None = None


class Library(BaseModel):
    version: int = Field(ge=0)
    selection: list[Saved] = Field(max_length=1000)
    recents: list[Recent] = Field(max_length=20)


@router.get("/library")
def library(request: Request, person: Person) -> dict[str, Any]:
    return _store(request).library(person["id"])


@router.put("/library")
def save_library(request: Request, person: Person, sent: Library) -> Response:
    """Enregistre la sélection. 409, avec la version en place, si un autre appareil l'a changée entre-temps."""
    store = _store(request)
    if store.save_library(person["id"], sent.version, sent.model_dump(exclude={"version"})):
        return JSONResponse({"version": sent.version + 1})
    return JSONResponse(store.library(person["id"]), 409)


class Heard(BaseModel):
    title: Title
    artist: Title


class Song(Recent):
    title: Title
    artist: Title
    duration: float = Field(0, ge=0, le=100_000)
    has_preview: bool = False
    video: Video | None = None
    near: Title = ""
    discovery: bool = False


class SongOpinion(BaseModel):
    track: Song
    verdict: Literal["adore", "aime", "pas", "fini", "passe"]


class Settings(BaseModel):
    discovery: Discovery = "equilibre"
    fresh: bool = False
    slowed: Slowed = "pareil"
    intensity: Intensity = "libre"
    straight: bool = False  # sans jouer les titres de départ


class Station(BaseModel):
    seeds: list[Song] = Field(max_length=50)
    opinions: list[SongOpinion] = Field(max_length=200)
    played: list[Heard] = Field(max_length=300)
    settings: Settings


class ListeningProfile(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[\w-]{1,40}$")]
    name: Annotated[str, StringConstraints(max_length=40)]
    changed: int = Field(ge=0)  # date de la dernière modification : entre deux appareils, la plus récente gagne
    deleted: bool = False
    station: Station


class Tired(BaseModel):
    track: Song
    until: int = Field(ge=0)
    changed: int = Field(ge=0)


class Profiles(BaseModel):
    version: int = Field(ge=0)
    profiles: list[ListeningProfile] = Field(max_length=40)  # ceux supprimés compris, pour l'apprendre aux autres appareils
    tired: list[Tired] = Field(max_length=300)


@router.get("/profiles")
def profiles(request: Request, person: Person) -> dict[str, Any]:
    return _store(request).profiles(person["id"])


@router.put("/profiles")
def save_profiles(request: Request, person: Person, sent: Profiles) -> Response:
    """Enregistre les profils du mode infini. 409, avec la version en place, si un autre appareil les a changés."""
    store = _store(request)
    if store.save_profiles(person["id"], sent.version, sent.model_dump(exclude={"version"})):
        return JSONResponse({"version": sent.version + 1})
    return JSONResponse(store.profiles(person["id"]), 409)


# ---------------------------------------------------------------------- export


class ExportTrack(BaseModel):
    id: int
    title: Text
    artist: Text
    isrc: Text | None = None


class ExportRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    tracks: list[ExportTrack] = Field(min_length=1, max_length=MAX_TRACKS)


@router.get("/export")
def export_services(request: Request) -> dict[str, Any]:
    """Services où la playlist peut être créée directement, et ceux déjà autorisés."""
    return {
        name: {"connected": f"mf_{name}" in request.cookies} for name in EXPORTERS if SERVICES[name].ready
    }


@router.post("/export/{name}")
async def export_playlist(request: Request, name: str, sent: ExportRequest) -> StreamingResponse:
    """Crée la playlist. Une ligne JSON par étape."""
    if name not in EXPORTERS:
        raise HTTPException(404, "Service inconnu.")
    token = request.cookies.get(f"mf_{name}")
    if not token:
        raise HTTPException(401, f"Autorise d’abord Music Finder sur {NAMES[name]}.")
    finder = request.app.state.finder

    async def lines() -> AsyncIterator[str]:
        tracks = [t.model_dump() for t in sent.tracks]
        async for event in export(finder.http, finder.cache, name, token, sent.name, tracks):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(
        lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
