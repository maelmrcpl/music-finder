"""Export d'une sélection en playlist : retrouve chaque titre chez le service, puis crée la playlist."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from .cache import MISSING, Cache
from .config import DAY
from .http import Http, SourceError
from .sources.soundcloud import SoundCloud
from .sources.spotify import Spotify
from .sources.youtube import YouTube
from .text import norm

log = logging.getLogger("music-finder")

EXPORTERS = {"youtube": YouTube, "spotify": Spotify, "soundcloud": SoundCloud}
NAMES = {"youtube": "YouTube", "spotify": "Spotify", "soundcloud": "SoundCloud"}
MAX_TRACKS = 200
Event = dict[str, Any]


def _explain(service: str, exc: SourceError) -> tuple[str, str]:
    """(type, message) : « quota », « reconnect » si l'autorisation a expiré, « refused » ou « down »."""
    name = NAMES[service]
    if "youtubeSignupRequired" in exc.body:
        return "refused", "Ce compte Google n’a pas encore de chaîne YouTube. Crée-la sur youtube.com, puis réessaie."
    if any(reason in exc.body for reason in ("quotaExceeded", "dailyLimitExceeded", "QUOTA_EXCEEDED")):
        return "quota", f"{name} limite le nombre de titres par jour, et cette limite est atteinte. Réessaie demain."
    if exc.status == 401:
        return "reconnect", f"L’autorisation donnée par {name} a expiré. Reconnecte-toi pour continuer."
    if exc.status == 403 and service == "spotify":
        return "refused", "Spotify refuse ce compte : la personne qui gère Music Finder doit d’abord l’autoriser."
    if exc.status:
        return "refused", f"{name} a refusé la demande."
    return "down", f"{name} ne répond pas pour le moment. Réessaie dans un instant."


async def export(
    http: Http, cache: Cache, service: str, token: str, name: str, tracks: list[dict[str, Any]]
) -> AsyncIterator[Event]:
    """Événements : progress, puis done ou failure. Rien n'est créé avant que tous les titres soient cherchés."""
    exporter = EXPORTERS[service](http, token)
    found: dict[str, int] = {}  # identifiant chez le service -> notre titre, sans doublon
    missing: list[int] = []
    note = ""
    for index, track in enumerate(tracks):
        yield {"type": "progress", "stage": "match", "done": index, "total": len(tracks)}
        # La clé reprend tout ce qui sert à chercher : un nom faux n'influence que sa propre recherche.
        key = "|".join((service, track["isrc"] or "", norm(track["artist"]), norm(track["title"])))
        match = cache.get("match", key)
        if match is MISSING:
            try:
                match = await exporter.find(track)
            except SourceError as exc:
                kind, message = _explain(service, exc)
                log.warning("Export %s, recherche : %s %s", service, exc, exc.body[:300])
                if kind == "quota" and found:  # on garde ce qui est déjà trouvé
                    note = message
                    missing += [t["id"] for t in tracks[index:]]
                    break
                yield {"type": "failure", "message": message, "reconnect": kind == "reconnect"}
                return
            cache.set("match", key, match, 30 * DAY if match else DAY)
        if match is None:
            missing.append(track["id"])
        else:
            found.setdefault(match, track["id"])
    if not found:
        yield {"type": "failure", "message": f"Aucun de ces titres n’a été trouvé sur {NAMES[service]}.", "reconnect": False}
        return

    ids, url, added = list(found), "", 0
    yield {"type": "progress", "stage": "add", "done": 0, "total": len(ids)}
    try:
        async for url, added in exporter.publish(name, ids):
            yield {"type": "progress", "stage": "add", "done": added, "total": len(ids)}
    except SourceError as exc:
        kind, message = _explain(service, exc)
        log.warning("Export %s, création : %s %s", service, exc, exc.body[:300])
        if not url:
            yield {"type": "failure", "message": message, "reconnect": kind == "reconnect"}
            return
        # La playlist existe déjà : on la montre, avec ce qui n'a pas pu y entrer.
        note = message
        missing += [found[i] for i in ids[added:]]
    yield {"type": "done", "url": url, "added": added, "missing": missing, "note": note}
