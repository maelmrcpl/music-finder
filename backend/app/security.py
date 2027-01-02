"""En-têtes de sécurité ajoutés à toutes les réponses, sans gêner le flux d'événements."""

from __future__ import annotations

import ipaddress
import os
import re
import time
from collections import deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

POLICY = "; ".join([
    "default-src 'self'",
    # Lecteurs officiels, chargés seulement après l'accord de l'utilisateur. YouTube : deux chemins précis.
    "script-src 'self' https://www.youtube.com/iframe_api https://www.youtube.com/s/player/",
    "frame-src 'self' https://www.youtube-nocookie.com https://www.youtube.com https://widget.deezer.com",
    "img-src 'self' data: https://*.dzcdn.net https://api.deezer.com",
    "media-src 'self' https://*.dzcdn.net https://audio-ssl.itunes.apple.com",
    "style-src 'self'",
    "style-src-attr 'unsafe-inline'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
])
HEADERS = {
    "Content-Security-Policy": POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # YouTube refuse de jouer sans savoir quel site l'intègre : le référent se limite au nom du site.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # « allow-popups » : la fenêtre Spotify doit garder un lien avec le site, sans quoi Firefox ne laisse jamais son
    # lecteur voir que l'on est connecté (voir openSpotify dans useFull.ts). Les autres liens sont en noopener.
    "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
}

# Le script de Spotify a besoin d'« eval » : il vit dans une page à part, seule à l'autoriser.
# De même origine que le site : ce script reçoit donc la même confiance que celui de YouTube.
SPOTIFY_PAGE = "/lecteur-spotify.html"
SPOTIFY_HEADERS = HEADERS | {
    "Content-Security-Policy": "; ".join([
        "default-src 'none'",
        "script-src 'self' 'unsafe-eval' https://open.spotify.com/embed/iframe-api/ https://embed-cdn.spotifycdn.com/_next/static/",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        "frame-src https://open.spotify.com",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'self'",
    ]),
    "X-Frame-Options": "SAMEORIGIN",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# Dans la petite fenêtre, le lecteur YouTube vit aussi dans une page à part : la fenêtre seule n'a pas d'adresse, et
# YouTube refuse alors de jouer.
YOUTUBE_PAGE = "/lecteur-youtube.html"
YOUTUBE_HEADERS = HEADERS | {
    "Content-Security-Policy": "; ".join([
        "default-src 'none'",
        "script-src 'self' https://www.youtube.com/iframe_api https://www.youtube.com/s/player/",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        "frame-src https://www.youtube-nocookie.com https://www.youtube.com",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'self'",
    ]),
    "X-Frame-Options": "SAMEORIGIN",
    "Cross-Origin-Opener-Policy": "same-origin",
}
PAGES = {SPOTIFY_PAGE: SPOTIFY_HEADERS, YOUTUBE_PAGE: YOUTUBE_HEADERS}

CALLBACK = re.compile(r"/api/connect/\w+/callback")


class Throttle:
    """Nombre de demandes par visiteur sur une minute. Propre à chaque instance : un garde-fou, pas un mur."""

    def __init__(self, calls: int, period: float = 60.0):
        self.calls, self.period = calls, period
        self._seen: dict[str, deque[float]] = {}

    def allows(self, who: str, cost: int = 1) -> bool:
        now = time.monotonic()
        if len(self._seen) > 5000:
            self._seen = {k: v for k, v in self._seen.items() if now - v[-1] < self.period}
        stamps = self._seen.setdefault(who, deque(maxlen=self.calls))
        recent = sum(now - stamp < self.period for stamp in stamps)
        if recent + min(cost, self.calls) > self.calls:
            return False
        stamps.extend([now] * cost)
        return True


def visitor(request: Request) -> str:
    """Adresse du visiteur. Sur Vercel, celle que l'hébergeur a vue : l'en-tête n'y est pas falsifiable."""
    seen = request.headers.get("x-real-ip") if os.environ.get("VERCEL") else None
    seen = seen or (request.client.host if request.client else "")
    try:
        address = ipaddress.ip_address(seen)
    except ValueError:
        return seen
    if address.version == 6 and address.ipv4_mapped:
        return str(address.ipv4_mapped)
    # En IPv6, un même abonné dispose de tout un bloc /64.
    return str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else seen


class SecurityHeaders:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                chosen = PAGES.get(scope["path"], HEADERS)
                for name, value in chosen.items():
                    headers.setdefault(name, value)
                if scope["path"].startswith("/assets/"):
                    # Noms de fichiers signés par leur contenu : gardables indéfiniment.
                    headers["Cache-Control"] = "public, max-age=31536000, immutable"
                elif scope["path"] in ("/", "/index.html", YOUTUBE_PAGE):
                    headers["Cache-Control"] = "no-cache"
            await send(message)

        # Une page d'un autre site ne doit pas pouvoir lancer des recherches et vider les quotas, ni
        # agir au nom de la personne connectée. Seul le retour d'une autorisation vient d'ailleurs.
        origin = Headers(scope=scope).get("sec-fetch-site")
        foreign = origin == "cross-site" or (origin == "same-site" and scope["method"] not in ("GET", "HEAD"))
        if scope["path"].startswith("/api/") and foreign and not CALLBACK.fullmatch(scope["path"]):
            await JSONResponse({"detail": "Demande refusée."}, 403)(scope, receive, send_with_headers)
            return
        await self.app(scope, receive, send_with_headers)
