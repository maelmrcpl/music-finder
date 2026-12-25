"""Recherche de titres similaires, de la source aux résultats, avec envoi progressif."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import Counter
from collections.abc import AsyncIterator, Awaitable
from dataclasses import dataclass, field
from typing import Any

from . import text
from .audio import analysis, calibration
from .audio.calibration import MOOD_FIELDS
from .audio.pool import AudioPool
from .broadcast import Broadcast
from .cache import MISSING, Cache, refreshing
from .config import CACHE_MAX_MB, DAY, LASTFM_API_KEY, SHORTLIST_SIZE
from .http import Http, SourceError
from .scoring import camelot
from .scoring.engine import CRITERIA, DEFAULT_WEIGHTS, Profile, build_profile, compare, total
from .scoring.tags import TagSpace, clean
from .sources.deezer import Deezer, preview_is_allowed, preview_is_fresh
from .sources.itunes import ITunes
from .sources.lastfm import LastFm
from .sources.links import LinkResolver
from .sources.listenbrainz import ListenBrainz
from .sources.musicbrainz import MusicBrainz
from .sources.reccobeats import ReccoBeats

log = logging.getLogger("music-finder")

RESULTS_VERSION = 9
# La collecte tient en 35 appels Deezer (3 recherches, 19 playlists, 13 listes d'artistes), sous la
# fenêtre de 38 appels par 5 s : un de plus et tout attend 5 secondes.
PLAYLISTS = 19
RELATED_ARTISTS = 10
NICHE_RANK = 400_000  # sur 1 000 000 : environ un candidat sur cinq est en dessous
MAX_PREVIEW_BYTES = 5_000_000  # un extrait de 30 s pèse environ 0,5 Mo
MAX_SEARCHES = 6  # recherches menées en même temps
SOURCE_NAMES = {
    "deezer": "Deezer", "reccobeats": "ReccoBeats", "listenbrainz": "ListenBrainz",
    "musicbrainz": "MusicBrainz", "lastfm": "Last.fm", "itunes": "iTunes", "youtube": "YouTube", "spotify": "Spotify",
    "audio": "Le serveur d’extraits",
}

Event = dict[str, Any]


@dataclass
class Candidate:
    artist: str
    title: str
    isrc: str | None = None
    mbid: str | None = None
    deezer: dict[str, Any] | None = None
    listening: float = 0.0
    playlists: float = 0.0
    recco: dict[str, Any] | None = None
    audio: dict[str, Any] | None = None
    unheard: bool = False  # extrait existant, mais injoignable cette fois
    tags: dict[str, float] = field(default_factory=dict)
    profile: Profile = field(default_factory=Profile)
    criteria: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return text.song_key(self.artist, self.title)

    def refresh(self) -> None:
        self.profile = build_profile(self.recco, self.audio)
        self.profile.tags = self.tags
        # Un titre omniprésent est coécouté avec tout : sa proximité dit moins de choses.
        fame = min(1.0, (self.deezer or {}).get("rank", 0) / 1_000_000)
        damping = 1 - 0.3 * fame**2
        self.profile.listening = self.listening * damping
        self.profile.playlists = self.playlists * damping


class TrackNotFound(Exception):
    pass


class TooBusy(Exception):
    pass


class Finder:
    def __init__(self, http: Http, cache: Cache, pool: AudioPool):
        self.http, self.cache, self.pool = http, cache, pool
        self.deezer = Deezer(http, cache)
        self.recco = ReccoBeats(http, cache)
        self.listenbrainz = ListenBrainz(http, cache)
        self.musicbrainz = MusicBrainz(http, cache)
        self.lastfm = LastFm(http, cache, LASTFM_API_KEY)
        self.itunes = ITunes(http, cache)
        self.links = LinkResolver(http, self.deezer, self.recco)
        self._running: dict[tuple[int, bool], Broadcast] = {}

    # ---------------------------------------------------------------- recherche

    async def similar(self, track_id: int, *, refresh: bool = False) -> AsyncIterator[Event]:
        """Événements successifs : progress, source, results, update, done.

        Deux demandes simultanées pour le même titre partagent une seule recherche.
        """
        key = (track_id, refresh)
        shared = self._running.get(key)
        if shared is None:
            if len(self._running) >= MAX_SEARCHES:
                raise TooBusy("Trop de recherches en même temps. Réessaie dans un instant.")

            def forget() -> None:
                if self._running.get(key) is shared:
                    del self._running[key]

            shared = self._running[key] = Broadcast(lambda: self._search(track_id, refresh), forget)
        async for event in shared.listen():
            yield event

    def stop_searches(self) -> list[asyncio.Task]:
        return [broadcast.stop() for broadcast in list(self._running.values())]

    async def close(self) -> None:
        """Arrête les recherches en cours, puis les calculs qu'elles partageaient."""
        await asyncio.gather(*self.stop_searches(), return_exceptions=True)
        await self.cache.cancel_pending()

    async def _search(self, track_id: int, refresh: bool) -> AsyncIterator[Event]:
        started = time.monotonic()
        refreshing.set(refresh)
        # La clé Last.fm change les résultats : elle fait partie de l'identité du cache.
        cache_key = f"{RESULTS_VERSION}|{analysis.VERSION}|{SHORTLIST_SIZE}|{int(self.lastfm.enabled)}|{track_id}"
        if not refresh and (saved := self.cache.get("results", cache_key)) is not MISSING:
            yield {"type": "source", "track": saved["source"]}
            yield {"type": "results", "tracks": saved["tracks"]}
            yield {"type": "done", "cached": True, "stats": saved["stats"], "warnings": saved["warnings"]}
            return

        self.pool.start()
        warnings: list[str] = []
        yield _progress("source", "Analyse du titre de départ")
        track = await self.deezer.track(track_id, fresh_preview=True, direct=True)
        if track is None:
            raise TrackNotFound("Ce titre n’existe pas sur Deezer.")
        source = Candidate(track["artist"], track["title"], isrc=track["isrc"], deezer=track)

        recco, audio, mbids = await asyncio.gather(
            self._soft(self.recco.features([track["isrc"]] if track["isrc"] else []), {}, warnings),
            self._audio(source),
            self._soft(self._recording_ids(source), [], warnings),
        )
        source.recco = recco.get(track["isrc"])
        source.audio = audio
        if audio is None:
            warnings.append("L’extrait du titre de départ n’a pas pu être écouté\u00a0: la texture n’est pas comparée.")
        source.mbid = mbids[0] if mbids else None
        source.refresh()
        yield {"type": "source", "track": self._present(source)}

        yield _progress("candidates", "Recherche de titres candidats")
        candidates = await self._gather_candidates(source, mbids, warnings)
        if not candidates:
            yield {"type": "results", "tracks": []}
            yield {"type": "done", "cached": False, "stats": {"candidates": 0}, "warnings": _unique(warnings)}
            return

        yield _progress("features", f"Comparaison de {len(candidates)} candidats")
        space = await self._enrich(source, mbids, candidates, warnings)
        for c in candidates:
            c.refresh()
            c.criteria = compare(source.profile, c.profile, space)

        selected = self._shortlist(source, [c for c in candidates if not _is_cover(source, c)])
        yield {"type": "source", "track": self._present(source)}
        # Les titres déjà connus de Deezer s'affichent sans attendre les autres.
        ready = [c for c in selected if c.deezer and c.deezer["preview"]]
        yield {"type": "results", "tracks": [self._present(c) for c in ready]}

        shortlist = await self._resolve(source, selected, warnings)
        await self._complete_features(shortlist, warnings)
        shortlist = _without_versions(source, shortlist)[:SHORTLIST_SIZE]
        self.deezer.keep([c.deezer for c in shortlist])
        if self.lastfm.enabled:
            await self._lastfm_tags(source, shortlist, warnings)
            space = TagSpace([source.tags, *(c.tags for c in candidates)])
        for c in shortlist:
            c.refresh()
            c.criteria = compare(source.profile, c.profile, space)
        yield {"type": "results", "tracks": [self._present(c) for c in shortlist]}

        done, analysed, batch = 0, 0, []
        yield _progress("audio", "Écoute des extraits", 0, len(shortlist))
        tasks = [asyncio.create_task(self._listen(c)) for c in shortlist]
        try:
            for task in asyncio.as_completed(tasks):
                candidate = await task
                done += 1
                if candidate.audio:
                    analysed += 1
                    candidate.refresh()
                    candidate.criteria = compare(source.profile, candidate.profile, space)
                    batch.append(self._present(candidate))
                if len(batch) >= 6 or (done == len(tasks) and batch):
                    yield {"type": "update", "tracks": batch}
                    yield _progress("audio", "Écoute des extraits", done, len(tasks))
                    batch = []
        finally:
            for task in tasks:
                task.cancel()

        listened = shortlist
        # La texture révèle des versions que les titres ne montraient pas.
        shortlist = _without_versions(source, sorted(shortlist, key=lambda c: -total(c.criteria)))
        yield {"type": "results", "tracks": [self._present(c) for c in shortlist]}
        if analysed < len(shortlist) / 2:
            warnings.append("Peu d’extraits audio disponibles : la texture sonore est moins fiable.")
        stats = {
            "candidates": len(candidates), "compared": len(shortlist),
            "analysed": sum(c.audio is not None for c in shortlist),
            "seconds": round(time.monotonic() - started, 1),
        }
        payload = {
            "source": self._present(source),
            "tracks": [self._present(c) for c in shortlist],
            "stats": stats,
            "warnings": _unique(warnings),
        }
        # Un résultat dégradé par une panne n'est gardé qu'une heure.
        degraded = warnings or any(c.unheard for c in listened)
        self.cache.set("results", cache_key, payload, 3600 if degraded else 7 * DAY)
        yield {"type": "done", "cached": False, "stats": stats, "warnings": _unique(warnings)}
        if self.cache.size() > CACHE_MAX_MB * 1_000_000:
            await asyncio.to_thread(self.cache.trim, CACHE_MAX_MB * 1_000_000)

    # --------------------------------------------------------------- candidats

    async def _recording_ids(self, source: Candidate) -> list[str]:
        ids = await self.listenbrainz.recording_ids(source.artist, source.title)
        if not ids and source.isrc:
            wanted = text.norm(text.clean_title(source.title))
            rows = await self.musicbrainz.recordings_by_isrc(source.isrc)
            ids = [r["mbid"] for r in rows if text.norm(text.clean_title(r["title"])) == wanted]
        return ids

    async def _gather_candidates(
        self, source: Candidate, mbids: list[str], warnings: list[str]
    ) -> list[Candidate]:
        groups = await asyncio.gather(
            self._soft(self._from_listening(mbids), [], warnings),
            self._soft(self._from_playlists(source, warnings), [], warnings),
            self._soft(self._from_artists(source, warnings), [], warnings),
            self._soft(self._from_lastfm(source), [], warnings),
        )
        merged: dict[str, Candidate] = {}
        for candidate in (c for group in groups for c in group):
            if (
                not candidate.title
                or text.is_imitation(candidate.artist, candidate.title)
                or text.is_duplicate_of(source.artist, source.title, candidate.artist, candidate.title)
            ):
                continue
            known = merged.get(candidate.key)
            if known is None:
                merged[candidate.key] = candidate
                continue
            known.listening = max(known.listening, candidate.listening)
            known.playlists = max(known.playlists, candidate.playlists)
            known.mbid = known.mbid or candidate.mbid
            known.deezer = known.deezer or candidate.deezer
            known.isrc = known.isrc or candidate.isrc
        # Une playlist nommée « Dreams » réunit des homonymes : on ne garde que ceux que des
        # auditeurs écoutent vraiment avec le titre source.
        return [
            c for c in merged.values()
            if c.listening > 0 or not text.is_homonym(source.artist, source.title, c.artist, c.title)
        ]

    async def _from_listening(self, mbids: list[str]) -> list[Candidate]:
        rows = await self.listenbrainz.similar(mbids)
        return _scaled(rows, lambda r: Candidate(r["artist"], r["title"], mbid=r["mbid"]))

    async def _from_lastfm(self, source: Candidate) -> list[Candidate]:
        if not self.lastfm.enabled:
            return []
        rows = await self.lastfm.similar(source.artist, source.title)
        return _scaled(rows, lambda r: Candidate(r["artist"], r["title"]))

    async def _from_playlists(self, source: Candidate, warnings: list[str]) -> list[Candidate]:
        """Titres présents dans les playlists publiques qui contiennent le titre source."""
        title = text.clean_title(source.title)
        found: dict[int, dict[str, Any]] = {}
        searches = await self._each(
            [self.deezer.search_playlists(q) for q in (f"{source.artist} {title}", title, source.artist)], warnings
        )
        for rows in searches:
            for p in rows:
                if 12 <= p["size"] <= 400:
                    found.setdefault(p["id"], p)
        playlists = await self._each([self.deezer.playlist_tracks(p) for p in list(found)[:PLAYLISTS]], warnings)
        songs = [{text.song_key(t["artist"], t["title"]): t for t in tracks} for tracks in playlists if tracks]
        with_source = [s for s in songs if source.key in s]
        chosen, trust = (with_source, 1.0) if len(with_source) >= 2 else (songs, 0.4)

        counts: Counter[str] = Counter()
        tracks: dict[str, dict[str, Any]] = {}
        for playlist in chosen:
            # Une playlist consacrée à un seul artiste ne renseigne pas sur les proximités.
            variety = len({t["artist_id"] for t in playlist.values()}) / len(playlist)
            weight = min(1.0, 2 * variety) / math.log2(8 + len(playlist))
            for key, track in playlist.items():
                counts[key] += weight
                tracks.setdefault(key, track)
        counts.pop(source.key, None)
        if not counts:
            return []
        top = max(counts.values())
        return [
            Candidate(
                tracks[key]["artist"], tracks[key]["title"], isrc=tracks[key]["isrc"], deezer=tracks[key],
                playlists=round(trust * (value / top) ** 0.8, 3),
            )
            for key, value in counts.most_common(220)
        ]

    async def _from_artists(self, source: Candidate, warnings: list[str]) -> list[Candidate]:
        """Titres phares des artistes proches, et radio de l'artiste."""
        artist_id = (source.deezer or {}).get("artist_id")
        if not artist_id:
            return []
        related = await self._soft(self.deezer.related_artists(artist_id, RELATED_ARTISTS), [], warnings)
        groups = await self._each(
            [
                self.deezer.artist_radio(artist_id),
                self.deezer.artist_top(artist_id, 10),
                *(self.deezer.artist_top(a["id"], 6) for a in related),
            ],
            warnings,
        )
        return [
            Candidate(t["artist"], t["title"], isrc=t["isrc"], deezer=t) for group in groups for t in group
        ]

    # ----------------------------------------------------------- enrichissement

    async def _enrich(
        self, source: Candidate, mbids: list[str], candidates: list[Candidate], warnings: list[str]
    ) -> TagSpace:
        """Identifiants, tags et features de tous les candidats, par lots."""
        unknown = {c.key: (c.artist, c.title) for c in candidates if not c.mbid}
        found = await self._soft(self.listenbrainz.lookup_ids(unknown), {}, warnings)
        for c in candidates:
            c.mbid = c.mbid or found.get(c.key)

        no_isrc = [c for c in candidates if not c.isrc and c.mbid]
        tags, spotify, by_isrc = await asyncio.gather(
            self._soft(self.listenbrainz.tags([*mbids, *(c.mbid for c in candidates if c.mbid)]), {}, warnings),
            self._soft(self.listenbrainz.spotify_ids([c.mbid for c in no_isrc if c.mbid]), {}, warnings),
            self._soft(self.recco.features([c.isrc for c in candidates if c.isrc]), {}, warnings),
        )
        artists = {text.norm(c.artist) for c in (source, *candidates)}
        # Plusieurs éditions par titre : on n'essaie les suivantes que si la première est inconnue.
        by_spotify: dict[str, dict[str, Any]] = {}
        for rank in range(3):
            ids = [
                spotify[c.mbid][rank] for c in no_isrc
                if len(spotify.get(c.mbid, [])) > rank and not any(i in by_spotify for i in spotify[c.mbid])
            ]
            if ids:
                by_spotify |= await self._soft(self.recco.features(ids), {}, warnings)
        for c in candidates:
            if c.isrc:
                c.recco = by_isrc.get(c.isrc)
            else:
                c.recco = next((by_spotify[i] for i in spotify.get(c.mbid, []) if i in by_spotify), None)
                c.isrc = (c.recco or {}).get("isrc")
            c.tags = clean(tags.get(c.mbid, {}), artists)
        merged: dict[str, float] = {}
        for mbid in mbids:
            for tag, weight in tags.get(mbid, {}).items():
                merged[tag] = max(merged.get(tag, 0.0), weight)
        source.tags = clean(merged, artists)
        source.refresh()
        return TagSpace([source.tags, *(c.tags for c in candidates)])

    async def _complete_features(self, shortlist: list[Candidate], warnings: list[str]) -> None:
        """Les listes Deezer omettent souvent l'ISRC : on le retrouve pour mesurer plutôt qu'estimer."""

        async def identify(c: Candidate) -> None:
            c.isrc = (c.deezer or {}).get("isrc") or c.isrc
            if not c.isrc and (track := await self._soft(self.deezer.track(c.deezer["id"]), None, warnings)):
                c.deezer = c.deezer | {"preview": track["preview"] or c.deezer["preview"]}
                c.isrc = track["isrc"]
            c.deezer = c.deezer | {"isrc": c.isrc}  # la fiche gardée en cache doit rester complète

        await asyncio.gather(*(identify(c) for c in shortlist))
        unknown = [c for c in shortlist if not c.recco and c.isrc]
        found = await self._soft(self.recco.features([c.isrc for c in unknown]), {}, warnings)
        for c in unknown:
            c.recco = found.get(c.isrc)

    async def _lastfm_tags(self, source: Candidate, shortlist: list[Candidate], warnings: list[str]) -> None:
        async def add(candidate: Candidate) -> None:
            extra = clean(await self._soft(self.lastfm.tags(candidate.artist, candidate.title), {}, warnings))
            candidate.tags = {t: max(candidate.tags.get(t, 0), extra.get(t, 0)) for t in candidate.tags | extra}

        await asyncio.gather(add(source), *(add(c) for c in shortlist))
        source.refresh()

    def _shortlist(self, source: Candidate, candidates: list[Candidate]) -> list[Candidate]:
        """Les meilleurs au global, puis les meilleurs de chaque critère.

        Ainsi, un slider poussé à fond trouve encore de vrais bons résultats.
        """
        target = round(SHORTLIST_SIZE * 1.25)  # marge pour les titres absents de Deezer
        usable = [c for c in candidates if c.recco or c.deezer or c.listening > 0]
        ranking = sorted(usable, key=lambda c: -total(c.criteria))
        per_artist: Counter[str] = Counter()
        chosen: dict[str, Candidate] = {}

        def take(candidate: Candidate) -> bool:
            artist = text.artist_names(candidate.artist)[0]
            if candidate.key in chosen or per_artist[artist] >= 4:
                return False
            per_artist[artist] += 1
            chosen[candidate.key] = candidate
            return True

        for candidate in ranking:
            if len(chosen) >= target * 0.55:
                break
            take(candidate)
        measured = [c for c in CRITERIA if c != "texture"]
        queues = {
            name: iter(sorted(
                usable,
                key=lambda c, n=name: -(0.75 * c.criteria[n]["score"] * c.criteria[n]["confidence"] + 0.25 * total(c.criteria)),
            ))
            for name in measured
        }
        # Une place réservée aux titres peu connus, pour qui veut sortir des tubes.
        queues["niche"] = iter([c for c in ranking if c.deezer and c.deezer["rank"] < NICHE_RANK])
        while len(chosen) < target and queues:
            for name in list(queues):
                for candidate in queues[name]:
                    if take(candidate):
                        break
                else:
                    del queues[name]
                if len(chosen) >= target:
                    break
        return sorted(chosen.values(), key=lambda c: -total(c.criteria))

    async def _resolve(
        self, source: Candidate, shortlist: list[Candidate], warnings: list[str]
    ) -> list[Candidate]:
        """Associe chaque titre retenu à sa fiche Deezer (pochette, lien, extrait)."""

        async def attach(c: Candidate) -> Candidate | None:
            track = c.deezer
            if track is None and c.isrc:
                track = await self._soft(self.deezer.by_isrc(c.isrc), None, warnings)
                if track and not text.same_artist(track["artist"], c.artist):
                    track = None
            if track is None or not track["preview"]:
                track = await self._soft(self.deezer.find(c.artist, c.title), None, warnings) or track
            if track is None:
                return None
            c.deezer = track
            return c

        resolved: dict[int, Candidate] = {}
        for c in await asyncio.gather(*(attach(c) for c in shortlist)):
            if c is None or c.deezer["id"] == source.deezer["id"]:
                continue
            if text.is_duplicate_of(source.artist, source.title, c.deezer["artist"], c.deezer["title"]):
                continue
            resolved.setdefault(c.deezer["id"], c)
        return list(resolved.values())

    # -------------------------------------------------------------------- audio

    async def preview_url(self, track_id: int, *, direct: bool = False) -> str:
        """Lien d'extrait valide maintenant : ceux de Deezer expirent vite."""
        track = await self.deezer.track(track_id, fresh_preview=True, direct=direct)
        if track is None:
            raise TrackNotFound("Titre introuvable.")
        if preview_is_fresh(track["preview"]):
            return track["preview"]
        try:
            return await self.itunes.preview(track["artist"], track["title"])
        except SourceError:
            return ""

    async def _audio(self, candidate: Candidate) -> dict[str, Any] | None:
        track = candidate.deezer
        if not track:
            return None
        key = f"{analysis.VERSION}|{track['id']}"
        saved = self.cache.get("audio", key)
        if saved is not MISSING:
            return saved
        try:
            url = track["preview"] if preview_is_fresh(track["preview"]) else await self.preview_url(track["id"])
            if not url:
                return None
            if not preview_is_allowed(url):
                return None
            data = await self.http.download("audio", url, MAX_PREVIEW_BYTES)
        except SourceError:
            candidate.unheard = True
            return None
        except TrackNotFound:
            return None
        result = await self.pool.analyze(data)
        if "error" in result:
            log.info("Extrait ignoré (%s) : %s", track["title"], result["error"])
            return None
        self.cache.set("audio", key, result, 3650 * DAY)
        return result

    async def _listen(self, candidate: Candidate) -> Candidate:
        candidate.audio = await self._audio(candidate)
        return candidate

    # ------------------------------------------------------------------- divers

    async def _soft(self, work: Awaitable[Any], default: Any, warnings: list[str]) -> Any:
        """Une source en panne réduit la précision, elle n'interrompt pas la recherche."""
        try:
            return await work
        except SourceError as exc:
            log.warning("%s", exc)
            name = SOURCE_NAMES.get(exc.source, exc.source)
            warnings.append(f"{name} n’a pas répondu ({exc.message}).")
            return default if exc.partial is None else exc.partial

    async def _each(self, works: list[Awaitable[list[Any]]], warnings: list[str]) -> list[list[Any]]:
        """Mène plusieurs appels de front. Ceux qui échouent sont signalés et comptent pour vides."""
        return await asyncio.gather(*(self._soft(work, [], warnings) for work in works))

    def _present(self, c: Candidate) -> dict[str, Any]:
        track, profile = c.deezer or {}, c.profile
        result = {
            "id": track.get("id"),
            "title": text.display_title(track.get("title_short", ""), track.get("title", "")) or c.title,
            "artist": track.get("artist") or c.artist,
            "album": track.get("album", ""),
            "cover": track.get("cover", ""),
            "link": track.get("link", ""),
            "duration": track.get("duration", 0),
            "has_preview": bool(track.get("preview")) or c.audio is not None,
            "bpm": round(profile.tempo, 3) if profile.tempo else None,
            "key": camelot.name(*profile.key) if profile.key else None,
            "camelot": camelot.code(*profile.key) if profile.key else None,
            "mood": {f: round(profile.mood[f], 3) for f in MOOD_FIELDS} if profile.mood else None,
            "mood_estimated": bool(profile.mood) and profile.mood_confidence < 1,
            "tags": sorted(c.tags, key=lambda t: -c.tags[t])[:6],
            "analysed": c.audio is not None,
            "isrc": track.get("isrc") or c.isrc,
            "popularity": round(min(1.0, track.get("rank", 0) / 1_000_000), 3),
            "waveform": (c.audio or {}).get("waveform"),
            "loudness": (c.audio or {}).get("loudness"),
        }
        if c.criteria:
            result["criteria"] = c.criteria
            result["score"] = round(total(c.criteria, DEFAULT_WEIGHTS), 4)
        return result


def _same_song(a: Candidate, b: Candidate) -> bool:
    """Même chanson sous un autre titre : version traduite, reprise sur la même bande.

    Durée et tempo identiques ne suffisent pas : il faut aussi la même tonalité chez le même artiste,
    ou une texture sonore très proche.
    """
    duration_a, duration_b = (a.deezer or {}).get("duration", 0), (b.deezer or {}).get("duration", 0)
    if not (duration_a and duration_b) or abs(duration_a - duration_b) > 3 or not _same_tempo(a, b):
        return False
    same_key = (a.recco["key"], a.recco["mode"]) == (b.recco["key"], b.recco["mode"])
    if same_key and text.same_artist(a.artist, b.artist):
        return True
    one, two = a.profile.texture, b.profile.texture
    return bool(one and two) and calibration.load().texture(one, two) >= 0.78


def _same_tempo(a: Candidate, b: Candidate) -> bool:
    if not (a.recco and b.recco and a.recco["tempo"] > 30):
        return False
    return abs(a.recco["tempo"] - b.recco["tempo"]) / a.recco["tempo"] < 0.007


def _without_versions(source: Candidate, ranked: list[Candidate]) -> list[Candidate]:
    """Retire les versions du titre de départ, et les doublons d'une même chanson chez un artiste."""
    versions = [c for c in ranked if _same_song(source, c)]
    # L'artiste a sorti sa chanson sous un second titre (« アイドル » et « Idol ») : les reprises
    # portent souvent celui-là.
    aliases = [v.title for v in versions if text.same_artist(source.artist, v.artist)]
    kept: list[Candidate] = []
    for c in ranked:
        if c in versions:
            continue
        if _same_tempo(source, c) and any(text.is_homonym(source.artist, a, c.artist, c.title) for a in aliases):
            continue
        if any(_same_song(k, c) and text.same_artist(k.artist, c.artist) for k in kept):
            continue
        kept.append(c)
    return kept


def _is_cover(source: Candidate, c: Candidate) -> bool:
    """Même titre, même tempo et tonalité compatible chez un autre artiste : une reprise."""
    return (
        text.is_homonym(source.artist, source.title, c.artist, c.title)
        and c.criteria["tempo"]["score"] > 0.8
        and c.criteria["harmony"]["score"] >= 0.85
    )


def _scaled(rows: list[dict[str, Any]], build: Any) -> list[Candidate]:
    """Ramène des scores de co-écoute sur 0-1, en échelle logarithmique."""
    if not rows:
        return []
    top = max(r["score"] for r in rows) or 1
    candidates = []
    for row in rows:
        candidate = build(row)
        ratio = row["score"] / top
        candidate.listening = round(max(0.15, 1 + math.log10(max(ratio, 1e-3)) / 1.6), 3)
        candidates.append(candidate)
    return candidates


def _progress(stage: str, message: str, done: int = 0, count: int = 0) -> Event:
    return {"type": "progress", "stage": stage, "message": message, "done": done, "total": count}


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
