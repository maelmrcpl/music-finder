"""Cache local SQLite : évite de refaire appels d'API et calculs audio."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
import zlib
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any

MISSING = object()


class Cache:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._inflight: dict[tuple[str, str], asyncio.Future] = {}
        with self._lock, self._db:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS entries ("
                "ns TEXT NOT NULL, key TEXT NOT NULL, value BLOB NOT NULL, expires REAL NOT NULL,"
                "PRIMARY KEY (ns, key)) WITHOUT ROWID"
            )
            self._db.execute("DELETE FROM entries WHERE expires < ?", (time.time(),))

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
                found[key] = json.loads(zlib.decompress(blob))
        return found

    def set(self, ns: str, key: str, value: Any, ttl: float) -> None:
        self.set_many(ns, {key: value}, ttl)

    def set_many(self, ns: str, values: dict[str, Any], ttl: float) -> None:
        expires = time.time() + ttl
        rows = [
            (ns, k, zlib.compress(json.dumps(v, ensure_ascii=False).encode(), 3), expires)
            for k, v in values.items()
        ]
        with self._lock, self._db:
            self._db.executemany("INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?)", rows)

    async def remember(
        self, ns: str, key: str, ttl: float, producer: Callable[[], Awaitable[Any]]
    ) -> Any:
        """Valeur en cache, sinon calcul unique même si plusieurs appels arrivent ensemble."""
        value = self.get(ns, key)
        if value is not MISSING:
            return value
        slot = (ns, key)
        if slot in self._inflight:
            return await asyncio.shield(self._inflight[slot])
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._inflight[slot] = future
        try:
            value = await producer()
            self.set(ns, key, value, ttl)
            future.set_result(value)
            return value
        except BaseException as exc:
            if isinstance(exc, asyncio.CancelledError):
                future.cancel()
            else:
                future.set_exception(exc)
                future.exception()  # évite l'avertissement si personne n'attend
            raise
        finally:
            self._inflight.pop(slot, None)

    def trim(self, max_bytes: int) -> int:
        """Si le cache dépasse sa taille maximale, retire les entrées les plus proches de l'expiration."""
        with self._lock:
            size = self._db.execute("SELECT COALESCE(SUM(LENGTH(value)), 0) FROM entries").fetchone()[0]
            if size <= max_bytes:
                return 0
            doomed, freed = [], 0
            for ns, key, length in self._db.execute("SELECT ns, key, LENGTH(value) FROM entries ORDER BY expires"):
                if size - freed <= max_bytes * 0.8:
                    break
                doomed.append((ns, key))
                freed += length
            with self._db:
                self._db.executemany("DELETE FROM entries WHERE ns = ? AND key = ?", doomed)
            self._db.execute("VACUUM")
            return len(doomed)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return dict(self._db.execute("SELECT ns, COUNT(*) FROM entries GROUP BY ns").fetchall())

    def close(self) -> None:
        with self._lock:
            self._db.close()
