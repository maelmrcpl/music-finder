"""API du mode infini : le navigateur envoie ses avis, le serveur répond par la suite. Rien n'est gardé ici."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

from .endless import Judged, Session, Unknown
from .playlists import Unreadable, read_playlist
from .security import Throttle, visitor

router = APIRouter(prefix="/api")
PASTED = Throttle(8)  # jusqu'à cinquante titres à reconnaître par demande
ASKED = Throttle(40)  # un avis, une demande : on peut en donner plusieurs à la suite

# Titres ralentis ou accélérés : comme les titres de départ, permis, ou remplacés par la version normale.
Slowed = Literal["pareil", "oui", "non"]
Discovery = Literal["proche", "equilibre", "decouverte"]
Intensity = Literal["libre", "tranquille", "pose", "energique", "fond"]
Video = Annotated[str, StringConstraints(pattern=r"^[\w-]{11}$")]
Text = Annotated[str, StringConstraints(max_length=300)]


class Heard(BaseModel):
    title: Text
    artist: Text


class Opinion(Heard):
    verdict: Literal["depart", "adore", "aime", "fini", "passe", "pas"]
    duration: int = Field(0, ge=0, le=100_000)
    video: Video | None = None
    discovery: bool = False


class RadioRequest(BaseModel):
    judged: list[Opinion] = Field(min_length=1, max_length=120)
    played: list[Heard] = Field([], max_length=300)
    avoid: list[Heard] = Field([], max_length=300)
    known: list[Heard] = Field([], max_length=600)
    discovery: Discovery = "equilibre"
    slowed: Slowed = "pareil"
    intensity: Intensity = "libre"
    fresh: bool = False
    count: int = Field(6, ge=1, le=12)


class Pasted(BaseModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=20_000)]


@router.post("/playlist")
async def playlist(request: Request, sent: Pasted) -> dict[str, Any]:
    """Titres d'une playlist, d'après son lien ou une liste collée."""
    if not PASTED.allows(visitor(request)):
        raise HTTPException(429, "Trop de playlists à la suite. Réessaie dans une minute.", {"Retry-After": "60"})
    try:
        return await read_playlist(request.app.state.finder, sent.text)
    except Unreadable as exc:
        raise HTTPException(404, str(exc)) from None


@router.post("/radio")
async def radio(request: Request, sent: RadioRequest) -> dict[str, Any]:
    """Prochains titres, d'après les titres de départ et les avis."""
    if not ASKED.allows(visitor(request)):
        raise HTTPException(429, "Trop de demandes à la suite. Réessaie dans une minute.", {"Retry-After": "60"})
    finder = request.app.state.finder
    if not finder.radios.enabled:
        raise HTTPException(503, "Le mode infini a besoin de YouTube Music, coupé sur ce serveur.")
    session = Session(
        [Judged(**o.model_dump()) for o in sent.judged],
        [(t.artist, t.title) for t in sent.played],
        [(t.artist, t.title) for t in sent.avoid],
        [(t.artist, t.title) for t in sent.known],
        sent.discovery,
        sent.slowed,
        sent.intensity,
        sent.fresh,
    )
    try:
        tracks = await finder.upcoming(session, sent.count)
    except Unknown:
        raise HTTPException(404, "YouTube Music ne connaît pas ces titres de départ. Essaie avec un autre.") from None
    return {"tracks": tracks}
