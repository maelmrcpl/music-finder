"""Cache local SQLite : évite de refaire appels d'API et calculs audio."""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import threading
import time
import zlib
from collections.abc import Awaitable, Callable, Iterable
from contextvars import ContextVar
from pathlib import Path
from typing import Any

log = logging.getLogger("music-finder")

MISSING = object()
# Vrai pendant une recherche relancée à la main : les sources sont alors réinterrogées.
refreshing: ContextVar[bool] = ContextVar("refreshing", default=False)


class Cache:
    def __init__(self, path: Path | str):
        self._lock = threading.Lock()
        self._inflight: dict[tuple[str, str], asyncio.Task] = {}
        try:
            self._db = self._open(path)
        except sqlite3.DatabaseError as exc:
            if getattr(exc, "sqlite_errorcode", None) not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                # Fichier sain mais inutilisable pour l'instant (verrouillé, disque plein...).
                log.warning("Cache indisponible (%s) : rien ne sera mémorisé cette fois.", exc)
                self._db = self._open(":memory:")
                return
            # Fichier abîmé : on le met de côté (en ne gardant que le dernier) et on repart de zéro.
            damaged = Path(path)
            for older in damaged.parent.glob(f"{damaged.name}.abime-*"):
                older.unlink(missing_ok=True)
            damaged.replace(damaged.with_name(f"{damaged.name}.abime-{int(time.time())}"))
            for suffix in ("-wal", "-shm"):
                damaged.with_name(damaged.name + suffix).unlink(missing_ok=True)
            log.warning("Cache illisible (%s) : mis de côté, un nouveau est créé.", exc)
            self._db = self._open(path)

    @staticmethod
    def _open(path: Path | str) -> sqlite3.Connection:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(path), check_same_thread=False)
        try:
            with db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA synchronous=NORMAL")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS entries ("
                    "ns TEXT NOT NULL, key TEXT NOT NULL, value BLOB NOT NULL, expires REAL NOT NULL,"
                    "PRIMARY KEY (ns, key)) WITHOUT ROWID"
                )
                db.execute("DELETE FROM entries WHERE expires < ?", (time.time(),))
        except sqlite3.DatabaseError:
            db.close()
            raise
        return db

    def get(self, ns: str, key: str) -> Any:
        return self.get_many(ns, [key]).get(key, MISSING)

    def get_many(self, ns: str, keys: Iterable[str]) -> dict[str, Any]:
        keys = list(dict.fromkeys(keys))
        found: dict[str, Any] = {}
        now = time.time()
        for start in range(0, len(keys), 400):
            chunk = keys[start : start + 400]
            marks = ",".join("?" * len(chunk))
            with self._lock:
                rows = self._db.execute(
                    f"SELECT key, value FROM entries WHERE ns = ? AND expires > ? AND key IN ({marks})",
                    (ns, now, *chunk),
                ).fetchall()
            for key, blob in rows:
                try:
                    value = json.loads(zlib.decompress(blob))
                except (zlib.error, ValueError):
                    continue  # entrée abîmée : comme si elle manquait
                if value is None and refreshing.get():
                    continue  # « introuvable la dernière fois » : on redemande
                found[key] = value
        return found

    def set(self, ns: str, key: str, value: Any, ttl: float) -> None:
        self.set_many(ns, {key: value}, ttl)

    def set_many(self, ns: str, values: dict[str, Any], ttl: float) -> None:
        expires = time.time() + ttl
        rows = [
            (ns, k, zlib.compress(json.dumps(v, ensure_ascii=False).encode(), 3), expires)
            for k, v in values.items()
        ]
        try:
            with self._lock, self._db:
                self._db.executemany("INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?)", rows)
        except sqlite3.Error as exc:  # disque plein, par exemple : on continue sans mémoriser
            log.warning("Cache non enregistré : %s", exc)

    async def remember(
        self, ns: str, key: str, ttl: float, producer: Callable[[], Awaitable[Any]], *, discovery: bool = False
    ) -> Any:
        """Valeur en cache, sinon calcul unique même si plusieurs appels arrivent ensemble.

        Le calcul a sa propre tâche : si celui qui l'a demandé en premier abandonne, les autres
        le reçoivent quand même. `discovery` : donnée réinterrogée quand on relance une recherche.
        """
        if not (discovery and refreshing.get()):
            value = self.get(ns, key)
            if value is not MISSING:
                return value
        slot = (ns, key)
        task = self._inflight.get(slot)
        if task is None:
            task = asyncio.create_task(self._produce(ns, key, ttl, producer))
            self._inflight[slot] = task
            task.add_done_callback(lambda done: self._finished(slot, done))
        return await asyncio.shield(task)

    async def _produce(self, ns: str, key: str, ttl: float, producer: Callable[[], Awaitable[Any]]) -> Any:
        value = await producer()
        self.set(ns, key, value, ttl)
        return value

    def _finished(self, slot: tuple[str, str], task: asyncio.Task) -> None:
        self._inflight.pop(slot, None)
        if not task.cancelled():
            task.exception()  # consultée ici pour éviter un avertissement si plus personne n'attend

    async def cancel_pending(self) -> None:
        tasks = list(self._inflight.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def purge(self) -> None:
        """Efface ce qui a expiré : certaines données ne doivent pas être gardées plus longtemps que prévu."""
        try:
            with self._lock, self._db:
                self._db.execute("DELETE FROM entries WHERE expires < ?", (time.time(),))
        except sqlite3.Error as exc:
            log.warning("Cache non nettoyé : %s", exc)

    def size(self) -> int:
        """Place réellement occupée, en octets."""
        with self._lock:
            read = lambda name: self._db.execute(f"PRAGMA {name}").fetchone()[0]  # noqa: E731
            return (read("page_count") - read("freelist_count")) * read("page_size")

    def trim(self, max_bytes: int, *, compact: bool = False) -> int:
        """Si le cache dépasse sa taille maximale, retire les entrées les plus proches de l'expiration.

        Par petits lots, pour ne pas bloquer les lectures. `compact` réduit aussi le fichier : c'est
        lent, donc réservé au démarrage.
        """
        if self.size() <= max_bytes:
            return 0
        removed = 0
        while self.size() > max_bytes * 0.8:
            with self._lock, self._db:
                batch = self._db.execute(
                    "DELETE FROM entries WHERE (ns, key) IN (SELECT ns, key FROM entries ORDER BY expires "
                    "LIMIT (SELECT 1 + COUNT(*) / 20 FROM entries))"
                ).rowcount
            if not batch:
                break
            removed += batch
        if compact:
            with self._lock:
                self._db.execute("VACUUM")
        return removed

    def stats(self) -> dict[str, int]:
        with self._lock:
            return dict(self._db.execute("SELECT ns, COUNT(*) FROM entries GROUP BY ns").fetchall())

    def close(self) -> None:
        with self._lock:
            self._db.close()
