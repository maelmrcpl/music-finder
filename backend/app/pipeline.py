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
from .accounts import Store
from .config import (
    AUDIO_ANALYSIS, CACHE_MAX_MB, DAY, LASTFM_API_KEY, SHORTLIST_SIZE, SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET,
    YOUTUBE_API_KEY, YOUTUBE_RADIOS,
)
from .endless import Endless, Session, by_energy, present
from .fulltracks import FullTracks
from .http import Http, SourceError
from .scoring import camelot
from .scoring.engine import CLASSIC_WEIGHTS, CRITERIA, DEFAULT_WEIGHTS, Profile, blend, build_profile, compare, total
from .scoring.tags import TagSpace, clean
from .sources.deezer import Deezer, preview_is_allowed, preview_is_fresh
from .sources.itunes import ITunes
from .sources.lastfm import LastFm
from .sources.links import LinkResolver
from .sources.listenbrainz import ListenBrainz
from .sources.musicbrainz import MusicBrainz
from .sources.radios import WIDTH, Radios
from .sources.reccobeats import ReccoBeats
from .sources.spotify import SpotifyCatalog
from .sources.wikipedia import Wikipedia

log = logging.getLogger("music-finder")

RESULTS_VERSION = 12
ENOUGH = 30  # titres venus des radios à partir desquels les autres sources n'apportent plus rien
# Titres des radios gardés par recherche. Chacun coûte un appel à Deezer ; s'il est ralenti et introuvable, les premiers
# ont droit à un second. Le tout tient dans la même fenêtre que ci-dessous.
SONGS, SECOND_TRY = 30, 7
# La collecte tient en 35 appels Deezer (3 recherches, 19 playlists, 13 listes d'artistes), sous la
# fenêtre de 38 appels par 5 s : un de plus et tout attend 5 secondes.
# Playlists et artistes proches par titre de départ, selon le nombre de titres : le total tient dans la fenêtre.
REACH = {1: (19, 10), 2: (9, 4), 3: (5, 1)}
MAX_SOURCES = 3  # titres de départ d'une même recherche
MAX_DEPTH = 3  # une recherche approfondie écoute deux ou trois fois plus de titres
FIRST = 15  # titres montrés avant toute mesure
TOP, PER_ARTIST = 20, 2  # deux titres d'un même artiste au plus dans les vingt premiers
EARLY = 36  # extraits écoutés d'avance, pendant que les mesures arrivent
NICHE_RANK = 400_000  # sur 1 000 000 : environ un candidat sur cinq est en dessous
MEASURED = 40  # titres dont on regarde l'énergie, quand le mode infini vise une intensité
SPARE = 2  # titres demandés en plus : une vidéo peut refuser d'être lue ici
MAX_PREVIEW_BYTES = 5_000_000  # un extrait de 30 s pèse environ 0,5 Mo
MAX_SEARCHES = 6  # recherches menées en même temps
SOURCE_NAMES = {
    "deezer": "Deezer", "reccobeats": "ReccoBeats", "listenbrainz": "ListenBrainz",
    "musicbrainz": "MusicBrainz", "lastfm": "Last.fm", "itunes": "iTunes", "youtube": "YouTube", "spotify": "Spotify",
    "wikidata": "Wikidata", "wikipedia": "Wikipédia", "radios": "YouTube Music",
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
    near: dict[int, float] = field(default_factory=dict)  # proximité à chaque titre de départ, d'après les radios
    charted: bool = False  # titre de départ dont on connaît la radio
    video: dict[str, Any] | None = None
    recco: dict[str, Any] | None = None
    audio: dict[str, Any] | None = None
    unheard: bool = False  # extrait existant, mais injoignable cette fois
    tags: dict[str, float] = field(default_factory=dict)
    profile: Profile = field(default_factory=Profile)
    criteria: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Avec plusieurs titres de départ : liens avec chacun (co-écoute, playlists) et comparaisons une à une.
    links: dict[int, tuple[float, float]] = field(default_factory=dict)
    pairs: list[dict[str, dict[str, Any]]] = field(default_factory=list)

    @property
    def key(self) -> str:
        return text.song_key(self.artist, self.title)

    @property
    def bond(self) -> float:
        """Force du meilleur lien connu avant toute mesure. Les radios passent devant."""
        return 1 + max(self.near.values()) if self.near else max(self.listening, self.playlists)

    def refresh(self) -> None:
        self.profile = build_profile(self.recco, self.audio)
        self.profile.tags = self.tags

    def compare(self, sources: list[Candidate], space: TagSpace) -> None:
        """Met à jour les critères face à chaque titre de départ."""
        self.refresh()
        # Un titre omniprésent est coécouté avec tout : sa proximité dit moins de choses.
        fame = min(1.0, (self.deezer or {}).get("rank", 0) / 1_000_000)
        damping = 1 - 0.3 * fame**2
        self.pairs = []
        for index, source in enumerate(sources):
            listening, playlists = self.links.get(index, (0.0, 0.0)) if len(sources) > 1 else (self.listening, self.playlists)
            self.profile.listening, self.profile.playlists = listening * damping, playlists * damping
            self.profile.proximity = self.near.get(index, 0.0) if source.charted else None
            self.pairs.append(compare(source.profile, self.profile, space))
        self.criteria = blend(self.pairs, [s.title for s in sources])


class TrackNotFound(Exception):
    pass


class TooBusy(Exception):
    pass


class Finder:
    def __init__(self, http: Http, cache: Cache, pool: AudioPool, store: Store | None = None):
        self.http, self.cache, self.pool = http, cache, pool
        self.deezer = Deezer(http, cache)
        self.recco = ReccoBeats(http, cache)
        self.listenbrainz = ListenBrainz(http, cache)
        self.musicbrainz = MusicBrainz(http, cache)
        self.lastfm = LastFm(http, cache, LASTFM_API_KEY)
        self.itunes = ITunes(http, cache)
        self.links = LinkResolver(http, self.deezer, self.recco)
        self.radios = Radios(http, cache, YOUTUBE_RADIOS)
        self.deezer.store = store
        self.full = FullTracks(
            http, cache, self.deezer, self.recco, self.musicbrainz,
            youtube_key=YOUTUBE_API_KEY, store=store, radios=self.radios, listenbrainz=self.listenbrainz,
            spotify=SpotifyCatalog(http, cache, SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET)
            if SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET else None,
        )
        self.wikipedia = Wikipedia(http, cache)
        self.endless = Endless(self.radios)
        self._running: dict[tuple[tuple[int, ...], bool, int, str], Broadcast] = {}

    # ---------------------------------------------------------------- recherche

    async def similar(
        self, *track_ids: int, refresh: bool = False, depth: int = 1, slowed: str = "pareil"
    ) -> AsyncIterator[Event]:
        """Événements successifs : progress, source, results, update, done.

        Avec plusieurs titres de départ, cherche ce qui est proche de tous. `depth` : 2 ou 3 pour
        écouter deux ou trois fois plus de titres. Deux demandes simultanées partagent une recherche.
        `slowed` : titres ralentis ou accélérés, « pareil » que le départ, « oui » ou « non » (version normale à la place).
        """
        ids = tuple(dict.fromkeys(track_ids))[:MAX_SOURCES]
        key = (ids, refresh, depth, slowed)
        shared = self._running.get(key)
        if shared is None:
            if len(self._running) >= MAX_SEARCHES:
                raise TooBusy("Trop de recherches en même temps. Réessaie dans un instant.")

            def forget() -> None:
                if self._running.get(key) is shared:
                    del self._running[key]

            shared = self._running[key] = Broadcast(lambda: self._search(ids, refresh, depth, slowed), forget)
        async for event in shared.listen():
            yield event

    @property
    def weights(self) -> dict[str, float]:
        """Importance de chaque critère tant que l'utilisateur n'y touche pas."""
        return DEFAULT_WEIGHTS if self.radios.enabled else CLASSIC_WEIGHTS

    def _origin(self, tracks: list[dict[str, Any]]) -> Event:
        """Titres de départ. `track` : le premier, pour qui n'en attend qu'un. `listening` : les extraits seront écoutés."""
        return {"type": "source", "track": tracks[0], "tracks": tracks, "listening": AUDIO_ANALYSIS, "weights": self.weights}

    def stop_searches(self) -> list[asyncio.Task]:
        return [broadcast.stop() for broadcast in list(self._running.values())]

    async def close(self) -> None:
        """Arrête les recherches en cours, puis les calculs qu'elles partageaient."""
        await asyncio.gather(*self.stop_searches(), return_exceptions=True)
        await self.full.close()
        await self.cache.cancel_pending()

    async def _search(self, ids: tuple[int, ...], refresh: bool, depth: int, slowed: str) -> AsyncIterator[Event]:
        started = time.monotonic()
        refreshing.set(refresh)
        size = SHORTLIST_SIZE * depth
        # Ces réglages changent les résultats : ils font partie de l'identité du cache.
        options = "".join(str(int(on)) for on in (self.lastfm.enabled, self.radios.enabled, AUDIO_ANALYSIS))
        options += "" if slowed == "pareil" else slowed
        cache_key = f"{RESULTS_VERSION}|{analysis.VERSION}|{size}|{options}|{'+'.join(map(str, ids))}"
        if not refresh and (saved := self.cache.get("results", cache_key)) is not MISSING:
            yield self._origin(saved["sources"])
            yield {"type": "results", "tracks": saved["tracks"]}
            yield {"type": "done", "cached": True, "stats": saved["stats"], "warnings": saved["warnings"]}
            return

        if AUDIO_ANALYSIS:
            self.pool.start()
        warnings: list[str] = []
        yield _progress("source", "Analyse du titre de départ" if len(ids) == 1 else "Analyse des titres de départ")
        found = await asyncio.gather(*(self.deezer.track(i, fresh_preview=True, direct=True) for i in ids))
        if None in found:
            raise TrackNotFound("Ce titre n’existe pas sur Deezer." if len(ids) == 1 else "Un des titres de départ n’existe pas sur Deezer.")
        sources = [Candidate(t["artist"], t["title"], isrc=t["isrc"], deezer=t) for t in found]
        # Pochette et nom tout de suite : les mesures suivent.
        yield self._origin([self._present(s) for s in sources])

        early: dict[str, asyncio.Task] = {}  # extraits déjà en cours d'écoute, par titre
        background: list[asyncio.Future] = [asyncio.create_task(self._describe(s, warnings)) for s in sources]
        try:
            identified = asyncio.gather(*(self._soft(self._recording_ids(s), [], warnings) for s in sources))
            background.append(identified)
            yield _progress("candidates", "Recherche de titres candidats")
            altered = slowed == "oui" or slowed == "pareil" and any(text.speed_change(s.title) for s in sources)
            candidates, enough = await self._soft(self._from_radios(sources, depth, altered, slowed), ([], False), warnings)
            mbids = await identified
            if not enough:
                groups = await asyncio.gather(*(
                    self._gather_candidates(s, m, warnings, share=len(sources), altered=altered)
                    for s, m in zip(sources, mbids)
                ))
                candidates = _completed(candidates, _united(sources, groups))
            if not candidates:
                await asyncio.gather(*background)
                yield self._origin([self._present(s) for s in sources])
                yield {"type": "results", "tracks": []}
                yield {"type": "done", "cached": False, "stats": {"candidates": 0}, "warnings": _unique(warnings)}
                return

            yield _progress("features", f"Comparaison de {len(candidates)} candidats")
            # Les titres les plus liés seront presque sûrement retenus : autant les écouter dès maintenant.
            likely = sorted(candidates, key=lambda c: -c.bond)
            await self._identify(likely, warnings)
            self._listen_ahead(likely, early, EARLY)
            # De quoi lire et écouter sans attendre : les titres les plus liés, encore sans mesure. Venus des radios,
            # ils ont déjà l'essentiel de leur score.
            linked = [c for c in likely if c.deezer and (c.deezer["preview"] or c.video) and c.bond > 0]
            linked = linked if enough else linked[:FIRST]
            for c in linked:
                c.compare(sources, TagSpace([]))
            if linked:
                yield {"type": "results", "tracks": [self._present(c) for c in linked], "unmeasured": not enough}
            space = await self._enrich(sources, mbids, candidates, warnings)
            await asyncio.gather(*background)
            for c in candidates:
                c.compare(sources, space)

            selected = self._shortlist([c for c in candidates if not _is_cover(sources, c)], size)
            yield self._origin([self._present(s) for s in sources])
            # Les titres déjà connus de Deezer s'affichent sans attendre les autres.
            ready = [c for c in selected if c.deezer and (c.deezer["preview"] or c.video)]
            yield {"type": "results", "tracks": [self._present(c) for c in ready]}
            self._listen_ahead(ready, early, size)

            shortlist = await self._resolve(sources, selected, warnings)
            await self._complete_features(shortlist, warnings)
            for source in sources:
                shortlist = _without_versions(source, shortlist)
            shortlist = _one_per_song(shortlist)[:size]
            self.deezer.keep([c.deezer for c in shortlist])
            self.full.learn({c.deezer["id"]: c.video["id"] for c in shortlist if c.video})
            self.full.prepare([c.deezer["artist_id"] for c in (*sources, *shortlist) if not c.video])
            if self.lastfm.enabled:
                await self._lastfm_tags(sources, shortlist, warnings)
                space = TagSpace([*(s.tags for s in sources), *(c.tags for c in candidates)])
            for c in shortlist:
                c.compare(sources, space)
            if AUDIO_ANALYSIS:
                yield {"type": "results", "tracks": [self._present(c) for c in shortlist]}
                async for event in self._listen_to(shortlist, sources, space, early, background):
                    yield event
        finally:
            for task in (*background, *early.values()):
                task.cancel()

        listened = shortlist
        # La texture révèle des versions que les titres ne montraient pas.
        shortlist = sorted(shortlist, key=lambda c: -total(c.criteria, self.weights))
        for source in sources:
            shortlist = _without_versions(source, shortlist)
        shortlist = _spread(_one_per_song(shortlist))
        yield {"type": "results", "tracks": [self._present(c) for c in shortlist]}
        analysed = sum(c.audio is not None for c in shortlist)
        if AUDIO_ANALYSIS and analysed < len(shortlist) / 2:
            warnings.append("Peu d’extraits audio disponibles : la texture sonore est moins fiable.")
        stats = {
            "candidates": len(candidates), "compared": len(shortlist),
            "analysed": analysed,
            # Rien de plus à comparer : inutile de proposer d'aller plus loin.
            "more": depth < MAX_DEPTH and (enough or len(selected) >= size),
            "seconds": round(time.monotonic() - started, 1),
        }
        payload = {
            "sources": [self._present(s) for s in sources],
            "tracks": [self._present(c) for c in shortlist],
            "stats": stats,
            "warnings": _unique(warnings),
        }
        # Un résultat dégradé par une panne n'est gardé qu'une heure.
        degraded = warnings or any(c.unheard for c in listened)
        self.cache.set("results", cache_key, payload, 3600 if degraded else 7 * DAY)
        yield {"type": "done", "cached": False, "stats": stats, "warnings": _unique(warnings)}
        self.cache.purge()
        if self.cache.size() > CACHE_MAX_MB * 1_000_000:
            await asyncio.to_thread(self.cache.trim, CACHE_MAX_MB * 1_000_000)

    async def _describe(self, source: Candidate, warnings: list[str]) -> None:
        """Mesures et écoute d'un titre de départ."""
        recco, source.audio = await asyncio.gather(
            self._soft(self.recco.features([source.isrc] if source.isrc else []), {}, warnings), self._audio(source)
        )
        source.recco = recco.get(source.isrc)
        if AUDIO_ANALYSIS and source.audio is None:
            warnings.append(f"L’extrait de « {source.title} », titre de départ, n’a pas pu être écouté\u00a0: la texture n’est pas comparée.")
        source.refresh()

    def _listen_ahead(self, candidates: list[Candidate], early: dict[str, asyncio.Task], count: int) -> None:
        """Lance l'écoute de titres probables. Sans processus dédiés, cela ralentirait le reste : on s'abstient."""
        if not AUDIO_ANALYSIS or getattr(self.pool, "threaded", False):
            return
        for c in candidates[:count]:
            if c.key not in early and c.deezer and c.deezer["preview"]:
                early[c.key] = asyncio.create_task(self._audio(c))

    # ------------------------------------------------------------- mode infini

    async def upcoming(self, session: Session, count: int) -> list[dict[str, Any]]:
        """Prochains titres du mode infini, avec leur pochette et une vidéo lisible ici."""
        if session.intensity == "libre":
            picks = await self.endless.next(session, count + SPARE)
        else:
            ranking = await self.endless.ranked(session, count + SPARE, MEASURED)
            measured = [Candidate(p.video["artist"], p.video["title"], video=p.video) for p in ranking.picks]
            await self._identify(measured, [])
            energy = await self._soft(self.recco.features([c.isrc for c in measured if c.isrc]), {}, [])
            energies = [(energy.get(c.isrc) or {}).get("energy") for c in measured]
            ranking.picks = by_energy(ranking.picks, energies, session.intensity)
            picks = self.endless.sequence(session, ranking, count + SPARE)
        candidates = [Candidate(p.video["artist"], p.video["title"], video=p.video) for p in picks]
        await self._identify(candidates, [])
        self.full.learn({c.deezer["id"]: c.video["id"] for c in candidates})
        videos = await asyncio.gather(*(self.full.known_videos(c.deezer["id"]) for c in candidates))
        tracks = [present(p, c.deezer) | {"video": v[0]} for p, c, v in zip(picks, candidates, videos) if v]
        return tracks[:count]

    # --------------------------------------------------------------- candidats

    async def _recording_ids(self, source: Candidate) -> list[str]:
        ids = await self.listenbrainz.recording_ids(source.artist, source.title)
        if not ids and source.isrc:
            wanted = text.norm(text.clean_title(source.title))
            rows = await self.musicbrainz.recordings_by_isrc(source.isrc)
            ids = [r["mbid"] for r in rows if text.norm(text.clean_title(r["title"])) == wanted]
        return ids

    async def _from_radios(self, sources: list[Candidate], depth: int, altered: bool, slowed: str) -> tuple[list[Candidate], bool]:
        """Titres écoutés par les mêmes personnes, du plus proche au moins proche, et vrai s'ils suffisent."""
        if not self.radios.enabled:
            return [], False
        zones = await asyncio.gather(*(
            self.radios.around(s.artist, s.title, s.deezer["duration"], self.full.learned(s.deezer["id"])) for s in sources
        ))
        found = await self.radios.compare(
            zones, lambda v: not text.is_imitation(v["artist"], v["title"], speed_allowed=altered or slowed == "non"), WIDTH * depth,
            same_speed=slowed == "pareil",
        )
        if slowed == "non":
            normal = await self.radios.unaltered([video for video, _ in found])
            found = [(video, near) for video, (_, near) in zip(normal, found) if video]
        for source, zone in zip(sources, zones):
            source.charted = zone is not None and bool(found)
        songs = _one_per_song([Candidate(video["artist"], video["title"], near=near, video=video) for video, near in found])
        per_artist: Counter[str] = Counter()
        kept = []
        for c in songs:
            artist = text.artist_names(c.artist)[0]
            per_artist[artist] += 1
            if per_artist[artist] <= PER_ARTIST + 1:
                kept.append(c)
        return kept[: SONGS * depth], len(found) >= ENOUGH and all(zones)

    async def _identify(self, candidates: list[Candidate], warnings: list[str]) -> None:
        """Fiche Deezer des titres venus des radios. Ceux que Deezer n'a pas gardent leur seule vidéo."""

        async def one(c: Candidate, insist: bool) -> None:
            match = self.deezer.match(c.artist, c.title, c.video["duration"], insist=insist)
            c.deezer = await self._soft(match, None, warnings) or self.deezer.adopt(c.video)
            c.isrc = c.deezer["isrc"]

        await asyncio.gather(*(one(c, rank < SECOND_TRY) for rank, c in enumerate(candidates) if c.video and not c.deezer))
        self.full.spawn(self.deezer.save_adopted())

    async def _gather_candidates(
        self, source: Candidate, mbids: list[str], warnings: list[str], *, share: int = 1, altered: bool = False
    ) -> list[Candidate]:
        """Candidats liés à un titre de départ. `share` : nombre de titres qui se partagent le quota de Deezer.

        `altered` : un des titres de départ est ralenti ou accéléré, ses semblables sont donc admis.
        """
        groups = await asyncio.gather(
            self._soft(self._from_listening(mbids), [], warnings),
            self._soft(self._from_playlists(source, warnings, REACH[share][0]), [], warnings),
            self._soft(self._from_artists(source, warnings, REACH[share][1]), [], warnings),
            self._soft(self._from_lastfm(source), [], warnings),
        )
        merged: dict[str, Candidate] = {}
        for candidate in (c for group in groups for c in group):
            if (
                not candidate.title
                or text.is_imitation(candidate.artist, candidate.title, speed_allowed=altered)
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

    async def _from_playlists(self, source: Candidate, warnings: list[str], count: int) -> list[Candidate]:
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
        playlists = await self._each([self.deezer.playlist_tracks(p) for p in list(found)[:count]], warnings)
        songs = [{text.song_key(t["artist"], t["title"]): t for t in tracks} for tracks in playlists if tracks]
        with_source = [s for s in songs if source.key in s]
        chosen, trust = (with_source, 1.0) if len(with_source) >= 2 else (songs, 0.4)
        if trust < 1 and text.speed_change(source.title):
            chosen = with_source  # les autres n'ont en commun avec lui que les mots du titre d'origine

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

    async def _from_artists(self, source: Candidate, warnings: list[str], count: int) -> list[Candidate]:
        """Titres phares des artistes proches, et radio de l'artiste."""
        artist_id = (source.deezer or {}).get("artist_id")
        if not artist_id:
            return []
        related = await self._soft(self.deezer.related_artists(artist_id, count), [], warnings)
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
        self, sources: list[Candidate], mbids: list[list[str]], candidates: list[Candidate], warnings: list[str]
    ) -> TagSpace:
        """Identifiants, tags et mesures de tous les candidats, par lots menés de front."""

        async def by_isrc() -> dict[str, dict[str, Any]]:
            return await self._soft(self.recco.features([c.isrc for c in candidates if c.isrc]), {}, warnings)

        async def by_name() -> tuple[dict, dict, dict]:
            unknown = {c.key: (c.artist, c.title) for c in candidates if not c.mbid}
            found = await self._soft(self.listenbrainz.lookup_ids(unknown), {}, warnings)
            for c in candidates:
                c.mbid = c.mbid or found.get(c.key)

            async def without_isrc() -> tuple[dict, dict]:
                # Plusieurs éditions par titre : les trois premières sont demandées d'un coup.
                ids = await self._soft(
                    # Un titre ralenti y porte l'identifiant de l'original, donc un autre tempo.
                    self.listenbrainz.spotify_ids(
                        [c.mbid for c in candidates if not c.isrc and c.mbid and not text.speed_change(c.title)]
                    ), {}, warnings,
                )
                wanted = [i for rank in range(3) for v in ids.values() for i in v[rank : rank + 1]]
                return ids, await self._soft(self.recco.features(wanted), {}, warnings)

            known = [m for m in (*(m for group in mbids for m in group), *(c.mbid for c in candidates)) if m]
            tags, (spotify, measured) = await asyncio.gather(
                self._soft(self.listenbrainz.tags(known), {}, warnings), without_isrc()
            )
            return tags, spotify, measured

        measured, (tags, spotify, by_spotify) = await asyncio.gather(by_isrc(), by_name())
        artists = {text.norm(c.artist) for c in (*sources, *candidates)}
        for c in candidates:
            if c.isrc:
                c.recco = measured.get(c.isrc)
            else:
                c.recco = next((by_spotify[i] for i in spotify.get(c.mbid, [])[:3] if i in by_spotify), None)
                c.isrc = (c.recco or {}).get("isrc")
            c.tags = clean(tags.get(c.mbid, {}), artists)
        for source, group in zip(sources, mbids):
            merged: dict[str, float] = {}
            for mbid in group:
                for tag, weight in tags.get(mbid, {}).items():
                    merged[tag] = max(merged.get(tag, 0.0), weight)
            source.tags = clean(merged, artists)
            source.refresh()
        return TagSpace([*(s.tags for s in sources), *(c.tags for c in candidates)])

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

    async def _lastfm_tags(self, sources: list[Candidate], shortlist: list[Candidate], warnings: list[str]) -> None:
        async def add(candidate: Candidate) -> None:
            extra = clean(await self._soft(self.lastfm.tags(candidate.artist, candidate.title), {}, warnings))
            candidate.tags = {t: max(candidate.tags.get(t, 0), extra.get(t, 0)) for t in candidate.tags | extra}

        await asyncio.gather(*(add(c) for c in (*sources, *shortlist)))
        for source in sources:
            source.refresh()

    def _shortlist(self, candidates: list[Candidate], size: int) -> list[Candidate]:
        """Les meilleurs au global, puis les meilleurs de chaque critère.

        Ainsi, un slider poussé à fond trouve encore de vrais bons résultats.
        """
        target = round(size * 1.25)  # marge pour les titres absents de Deezer
        usable = [c for c in candidates if c.recco or c.deezer or c.bond > 0]
        ranking = sorted(usable, key=lambda c: -total(c.criteria, self.weights))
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
                key=lambda c, n=name: -(0.75 * c.criteria[n]["score"] * c.criteria[n]["confidence"] + 0.25 * total(c.criteria, self.weights)),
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
        return sorted(chosen.values(), key=lambda c: -total(c.criteria, self.weights))

    async def _resolve(
        self, sources: list[Candidate], shortlist: list[Candidate], warnings: list[str]
    ) -> list[Candidate]:
        """Associe chaque titre retenu à sa fiche Deezer (pochette, lien, extrait)."""

        async def attach(c: Candidate) -> Candidate | None:
            track = c.deezer
            if track is None and c.isrc:
                track = await self._soft(self.deezer.by_isrc(c.isrc), None, warnings)
                if track and not text.same_artist(track["artist"], c.artist):
                    track = None
            if track is None or not (track["preview"] or c.video):
                track = await self._soft(self.deezer.find(c.artist, c.title), None, warnings) or track
            if track is None:
                return None
            c.deezer = track
            return c

        resolved: dict[int, Candidate] = {}
        for c in await asyncio.gather(*(attach(c) for c in shortlist)):
            if c is None or any(
                c.deezer["id"] == s.deezer["id"]
                or text.is_duplicate_of(s.artist, s.title, c.deezer["artist"], c.deezer["title"])
                for s in sources
            ):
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

    async def artist_article(self, track_id: int) -> dict[str, Any] | None:
        """Article Wikipédia de l'artiste d'un titre, en entier, ou None s'il n'en a pas."""
        track = await self.deezer.track(track_id, direct=True)
        if track is None:
            raise TrackNotFound("Titre introuvable.")
        page = await self.full.wikidata.article(track["artist_id"]) if track["artist_id"] else None
        return await self.wikipedia.article(page["lang"], page["title"]) if page else None

    async def _audio(self, candidate: Candidate) -> dict[str, Any] | None:
        track = candidate.deezer
        if not track or not AUDIO_ANALYSIS:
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

    async def _listen_to(
        self, shortlist: list[Candidate], sources: list[Candidate], space: TagSpace,
        early: dict[str, asyncio.Task], background: list[asyncio.Future],
    ) -> AsyncIterator[Event]:
        """Écoute les extraits, et envoie les titres par petits groupes à mesure qu'ils sont comparés."""
        done, batch = 0, []
        yield _progress("audio", "Écoute des extraits", 0, len(shortlist))
        listening = [asyncio.create_task(self._listen(c, early.get(c.key))) for c in shortlist]
        background += listening
        for task in asyncio.as_completed(listening):
            candidate = await task
            done += 1
            if candidate.audio:
                candidate.compare(sources, space)
                batch.append(self._present(candidate))
            if len(batch) >= 6 or (done == len(listening) and batch):
                yield {"type": "update", "tracks": batch}
                yield _progress("audio", "Écoute des extraits", done, len(listening))
                batch = []

    async def _listen(self, candidate: Candidate, started: asyncio.Task | None = None) -> Candidate:
        candidate.audio = await (started or self._audio(candidate))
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
            if len(c.pairs) > 1:
                result["versus"] = c.pairs  # face à chaque titre de départ, dans leur ordre
            result["score"] = round(total(c.criteria, self.weights), 4)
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


def _one_per_song(ranked: list[Candidate]) -> list[Candidate]:
    """La mieux classée des versions de chaque chanson."""
    kept: dict[str, Candidate] = {}
    for c in ranked:
        name = text.song_name(c.title)
        if not any(text.same_song(name, other) for other in kept):
            kept[name] = c
    return list(kept.values())


def _spread(ranked: list[Candidate]) -> list[Candidate]:
    """De la variété en tête : au-delà de deux titres, un artiste attend la suite de la liste."""
    first: list[Candidate] = []
    per_artist: Counter[str] = Counter()
    for c in ranked:
        artist = text.artist_names(c.deezer["artist"])[0]
        if len(first) < TOP and per_artist[artist] < PER_ARTIST:
            per_artist[artist] += 1
            first.append(c)
    chosen = {id(c) for c in first}
    return first + [c for c in ranked if id(c) not in chosen]


def _is_cover(sources: list[Candidate], c: Candidate) -> bool:
    """Même titre, même tempo et tonalité compatible chez un autre artiste : une reprise."""
    return any(
        text.is_homonym(source.artist, source.title, c.artist, c.title)
        and pair["tempo"]["score"] > 0.8
        and pair["harmony"]["score"] >= 0.85
        for source, pair in zip(sources, c.pairs)
    )


def _united(sources: list[Candidate], groups: list[list[Candidate]]) -> list[Candidate]:
    """Réunit les candidats de chaque titre de départ, en gardant leur lien avec chacun."""
    if len(groups) == 1:
        return groups[0]
    merged: dict[str, Candidate] = {}
    for index, group in enumerate(groups):
        for c in group:
            if any(text.is_duplicate_of(s.artist, s.title, c.artist, c.title) for s in sources):
                continue
            known = merged.setdefault(c.key, c)
            known.links[index] = (c.listening, c.playlists)
            known.listening, known.playlists = max(known.listening, c.listening), max(known.playlists, c.playlists)
            known.mbid, known.isrc = known.mbid or c.mbid, known.isrc or c.isrc
            known.deezer = known.deezer or c.deezer
    return list(merged.values())


def _completed(near: list[Candidate], others: list[Candidate]) -> list[Candidate]:
    """Ajoute aux titres des radios ceux des autres sources, en réunissant ce que l'on sait des mêmes titres."""
    known = {c.key: c for c in others}
    for c in near:
        if same := known.get(c.key):
            same.near, same.video = c.near, c.video
        else:
            known[c.key] = c
    return list(known.values())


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
