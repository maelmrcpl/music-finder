"""Connexion à un service par autorisation OAuth 2 (code avec PKCE), sans librairie dédiée."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

from . import config
from .http import Http, SourceError, expecting


@dataclass(frozen=True)
class Service:
    name: str
    source: str  # nom de la source dans http.LIMITS
    authorize_url: str
    token_url: str
    scope: str
    client_id: str
    client_secret: str = ""
    needs_secret: bool = True
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return bool(self.client_id and (self.client_secret or not self.needs_secret))


def _google(name: str, source: str, scope: str, **extra: str) -> Service:
    return Service(
        name, source, "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
        scope, config.GOOGLE_CLIENT_ID, config.GOOGLE_CLIENT_SECRET, extra=extra,
    )


YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube"
SERVICES = {
    "google": _google("Google", "google", "openid email profile", prompt="select_account"),
    "youtube": _google("YouTube", "google", YOUTUBE_SCOPE),
    "spotify": Service(
        "Spotify", "spotify", "https://accounts.spotify.com/authorize", "https://accounts.spotify.com/api/token",
        "playlist-modify-private", config.SPOTIFY_CLIENT_ID, needs_secret=False,
    ),
    "soundcloud": Service(
        "SoundCloud", "soundcloud", "https://secure.soundcloud.com/authorize",
        "https://secure.soundcloud.com/oauth/token", "", config.SOUNDCLOUD_CLIENT_ID, config.SOUNDCLOUD_CLIENT_SECRET,
    ),
}


@dataclass(frozen=True)
class Flow:
    """Une autorisation en cours. Gardée dans un cookie, elle prouve que le retour vient du même navigateur."""

    service: str
    then: str
    invitation: str = ""  # code de parrainage reçu avant de créer un compte
    state: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(48))
    nonce: str = field(default_factory=lambda: secrets.token_urlsafe(24))

    def pack(self) -> str:
        return base64.urlsafe_b64encode(json.dumps(self.__dict__).encode()).decode()

    @staticmethod
    def unpack(value: str) -> Flow | None:
        try:
            return Flow(**json.loads(base64.urlsafe_b64decode(value)))
        except (ValueError, TypeError):
            return None


def authorization_url(service: Service, flow: Flow, redirect_uri: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(flow.verifier.encode()).digest()).decode().rstrip("=")
    params = {
        "client_id": service.client_id, "redirect_uri": redirect_uri, "response_type": "code",
        "state": flow.state, "code_challenge": challenge, "code_challenge_method": "S256", **service.extra,
    }
    if service.scope:
        params["scope"] = service.scope
    if "openid" in service.scope:
        params["nonce"] = flow.nonce
    return f"{service.authorize_url}?{urlencode(params)}"


async def exchange(http: Http, service: Service, flow: Flow, code: str, redirect_uri: str) -> dict[str, Any]:
    """Échange le code reçu contre un jeton d'accès."""
    form = {
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        "client_id": service.client_id, "code_verifier": flow.verifier,
    }
    if service.client_secret:
        form["client_secret"] = service.client_secret
    # Un code ne sert qu'une fois : inutile de le présenter à nouveau.
    tokens = await http.json(service.source, service.token_url, method="POST", data=form, once=True)
    with expecting(service.source):
        if not isinstance(tokens["access_token"], str):
            raise TypeError("jeton illisible")
        return tokens


def identity(tokens: dict[str, Any], client_id: str, nonce: str) -> dict[str, str]:
    """Identité contenue dans l'« ID token » de Google.

    Il arrive directement de Google par une connexion chiffrée : sa signature n'a pas à être
    revérifiée (OpenID Connect Core, 3.1.3.7), contrairement à ses champs.
    """
    with expecting("google"):
        body = tokens["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        valid = (
            claims["iss"] in ("https://accounts.google.com", "accounts.google.com")
            and claims["aud"] == client_id
            and claims["exp"] > time.time()
            and secrets.compare_digest(str(claims.get("nonce", "")), nonce)
        )
        if not valid:
            raise SourceError("google", "identité refusée")
        email = str(claims.get("email") or "")
        return {"sub": str(claims["sub"]), "email": email, "name": str(claims.get("name") or email or "Mon compte")}
