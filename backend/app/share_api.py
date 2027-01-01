"""Liens de partage d'une sélection ou d'un mode infini. Qui a le lien peut l'ouvrir, sans compte."""

from __future__ import annotations

import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field, StringConstraints

from .accounts import Store
from .config import DAY
from .radio_api import Discovery, Intensity, Slowed, Text, Video
from .security import Throttle, visitor

router = APIRouter(prefix="/api")
KEPT = 365 * DAY
SHARED = Throttle(6)
OPENED = Throttle(60)

# Pochettes de Deezer seulement : une adresse quelconque ferait connaître la visite à un autre site.
Cover = Annotated[str, StringConstraints(max_length=300, pattern=r"^(?:https://(?:[\w-]+\.)*(?:dzcdn\.net|deezer\.com)/.*)?$")]


class SharedTrack(BaseModel):
    id: int = Field(gt=0, lt=10**15)
    title: Text
    artist: Text
    cover: Cover = ""
    duration: float = Field(0, ge=0, le=100_000)
    has_preview: bool = False
    video: Video | None = None


class SharedSettings(BaseModel):
    discovery: Discovery = "equilibre"
    fresh: bool = False
    slowed: Slowed = "pareil"
    intensity: Intensity = "libre"
    straight: bool = False


class Share(BaseModel):
    """Ce que contient un lien : rien sur la personne qui partage, ni ses avis."""

    kind: Literal["selection", "radio"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    tracks: list[SharedTrack] = Field(min_length=1, max_length=200)
    settings: SharedSettings | None = None


def _store(request: Request) -> Store:
    store = getattr(request.app.state, "store", None)
    if store is None:
        raise HTTPException(503, "Le partage n’est pas activé sur ce serveur.")
    return store


@router.post("/share")
def share(request: Request, sent: Share) -> dict[str, str]:
    store = _store(request)
    if not SHARED.allows(visitor(request)):
        raise HTTPException(429, "Trop de partages à la suite. Réessaie dans une minute.", {"Retry-After": "60"})
    code = secrets.token_urlsafe(9)
    store.keep(f"partage|{code}", sent.model_dump(), KEPT)
    return {"id": code}


@router.get("/share/{code}")
def shared(request: Request, code: Annotated[str, Path(pattern=r"^[\w-]{12}$")]) -> dict[str, Any]:
    if not OPENED.allows(visitor(request)):
        raise HTTPException(429, "Trop de demandes à la suite. Réessaie dans une minute.", {"Retry-After": "60"})
    found = _store(request).recall(f"partage|{code}")
    if found is None:
        raise HTTPException(404, "Ce lien n’existe pas, ou plus : un partage dure un an.")
    return found[0]
