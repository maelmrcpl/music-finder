"""Comptes : utilisateurs, sessions et sélection enregistrée, dans Postgres ou SQLite."""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from .config import DAY

log = logging.getLogger("music-finder")
T = TypeVar("T")

SESSION_SECONDS = 60 * DAY
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, google_sub TEXT NOT NULL UNIQUE, "
    "email TEXT NOT NULL, name TEXT NOT NULL, created DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
    "expires DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS libraries (user_id TEXT PRIMARY KEY, version INTEGER NOT NULL, data TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS profiles (user_id TEXT PRIMARY KEY, version INTEGER NOT NULL, data TEXT NOT NULL)",
    # Parrainage : le code de chacun, et qui a créé son compte avec lequel.
    "CREATE TABLE IF NOT EXISTS invitations (user_id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE)",
    "CREATE TABLE IF NOT EXISTS referrals (user_id TEXT PRIMARY KEY, referrer_id TEXT NOT NULL, created DOUBLE PRECISION NOT NULL)",
    # Rien de personnel ici : correspondances entre titres et vidéos, et contenu des liens de partage.
    "CREATE TABLE IF NOT EXISTS shared (key TEXT PRIMARY KEY, data TEXT NOT NULL, expires DOUBLE PRECISION NOT NULL)",
)


class StoreError(Exception):
    """La base des comptes ne répond pas."""


def _hash(token: str) -> str:
    # Seule l'empreinte est gardée : une fuite de la base ne donne accès à aucune session.
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    """Une connexion partagée, ouverte au premier besoin et rouverte si la base l'a coupée."""

    def __init__(self, url: str):
        self.url = url
        self._postgres = url.startswith(("postgres://", "postgresql://"))
        self._lock = threading.Lock()
        self._db: Any = None
        self._lost: tuple[type[Exception], ...] = (sqlite3.OperationalError,)
        if self._postgres:
            import psycopg

            self._lost = (psycopg.OperationalError, psycopg.InterfaceError)

    def _connect(self) -> Any:
        if self._postgres:
            import psycopg

            # Pas de requêtes préparées : les bases hébergées passent souvent par un répartiteur.
            db = psycopg.connect(self.url, connect_timeout=10, prepare_threshold=None)
        else:
            Path(self.url).parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.url, check_same_thread=False)
            db.execute("PRAGMA journal_mode=WAL")
        for statement in SCHEMA:
            db.execute(statement)
        db.commit()
        return db

    def _execute(self, sql: str, *values: Any) -> Any:
        return self._db.execute(sql.replace("?", "%s") if self._postgres else sql, values)

    def _do(self, work: Callable[[Callable[..., Any]], T]) -> T:
        """Exécute `work` dans une transaction."""
        with self._lock:
            for last in (False, True):
                try:
                    if self._db is None:
                        self._db = self._connect()
                    result = work(self._execute)
                    self._db.commit()
                    return result
                except self._lost as exc:
                    self._drop()  # connexion coupée au repos : une seconde tentative suffit
                    if last:
                        log.error("Base des comptes injoignable (%s)", type(exc).__name__)
                        raise StoreError from exc
                except Exception:
                    self._db.rollback()
                    raise
        raise AssertionError("inatteignable")

    def _drop(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            except self._lost:
                pass
            self._db = None

    def close(self) -> None:
        with self._lock:
            self._drop()

    # ----------------------------------------------------------------- sessions

    def sign_in(self, google_sub: str, email: str, name: str, invitation: str = "") -> str:
        """Crée ou met à jour le compte, et renvoie le jeton d'une nouvelle session.

        `invitation` : code de parrainage, qui ne compte que si le compte est créé à l'instant.
        """
        token, now, fresh = secrets.token_urlsafe(32), time.time(), secrets.token_hex(8)

        def work(run: Callable[..., Any]) -> None:
            user_id = run(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?) ON CONFLICT (google_sub) "
                "DO UPDATE SET email = excluded.email, name = excluded.name RETURNING id",
                fresh, google_sub, email, name, now,
            ).fetchone()[0]
            if invitation and user_id == fresh:
                run(
                    "INSERT INTO referrals SELECT ?, user_id, ? FROM invitations WHERE code = ?",
                    user_id, now, invitation,
                )
            run("DELETE FROM sessions WHERE expires < ?", now)
            run("INSERT INTO sessions VALUES (?, ?, ?)", _hash(token), user_id, now + SESSION_SECONDS)

        self._do(work)
        return token

    def user(self, token: str) -> dict[str, str] | None:
        row = self._do(lambda run: run(
            "SELECT users.id, email, name FROM sessions JOIN users ON users.id = user_id "
            "WHERE token_hash = ? AND expires > ?", _hash(token), time.time(),
        ).fetchone())
        return dict(zip(("id", "email", "name"), row)) if row else None

    def sign_out(self, token: str) -> None:
        self._do(lambda run: run("DELETE FROM sessions WHERE token_hash = ?", _hash(token)))

    def delete_user(self, user_id: str) -> None:
        def work(run: Callable[..., Any]) -> None:
            run("DELETE FROM libraries WHERE user_id = ?", user_id)
            run("DELETE FROM profiles WHERE user_id = ?", user_id)
            run("DELETE FROM invitations WHERE user_id = ?", user_id)
            run("DELETE FROM referrals WHERE user_id = ? OR referrer_id = ?", user_id, user_id)
            run("DELETE FROM sessions WHERE user_id = ?", user_id)
            run("DELETE FROM users WHERE id = ?", user_id)

        self._do(work)

    def invitation(self, user_id: str) -> dict[str, Any]:
        """Code de parrainage, créé à la première demande, et nombre de comptes créés avec lui."""

        def work(run: Callable[..., Any]) -> dict[str, Any]:
            run("INSERT INTO invitations VALUES (?, ?) ON CONFLICT (user_id) DO NOTHING", user_id, secrets.token_urlsafe(6))
            return {
                "code": run("SELECT code FROM invitations WHERE user_id = ?", user_id).fetchone()[0],
                "count": run("SELECT COUNT(*) FROM referrals WHERE referrer_id = ?", user_id).fetchone()[0],
            }

        return self._do(work)

    # ----------------------------------------------------- sélection et profils

    def library(self, user_id: str) -> dict[str, Any]:
        return self._document("libraries", user_id) or {"version": 0, "selection": [], "recents": []}

    def save_library(self, user_id: str, version: int, data: dict[str, Any]) -> bool:
        return self._save_document("libraries", user_id, version, data)

    def profiles(self, user_id: str) -> dict[str, Any]:
        """Profils du mode infini : titres de départ, avis et réglages."""
        return self._document("profiles", user_id) or {"version": 0, "profiles": [], "tired": []}

    def save_profiles(self, user_id: str, version: int, data: dict[str, Any]) -> bool:
        return self._save_document("profiles", user_id, version, data)

    def _document(self, table: str, user_id: str) -> dict[str, Any] | None:
        row = self._do(lambda run: run(f"SELECT version, data FROM {table} WHERE user_id = ?", user_id).fetchone())
        return {"version": row[0], **json.loads(row[1])} if row else None

    def _save_document(self, table: str, user_id: str, version: int, data: dict[str, Any]) -> bool:
        """Enregistre par-dessus `version`. Faux si un autre appareil a enregistré entre-temps."""
        text = json.dumps(data, ensure_ascii=False)
        if version == 0:
            sql = f"INSERT INTO {table} VALUES (?, 1, ?) ON CONFLICT (user_id) DO NOTHING"
            return self._do(lambda run: run(sql, user_id, text).rowcount) == 1
        sql = f"UPDATE {table} SET version = version + 1, data = ? WHERE user_id = ? AND version = ?"
        return self._do(lambda run: run(sql, text, user_id, version).rowcount) == 1

    # ------------------------------------------------------- mémoire partagée

    def recall(self, key: str) -> tuple[Any, float] | None:
        """Valeur gardée et secondes qui lui restent. Ce qui a expiré est effacé au passage."""

        def work(run: Callable[..., Any]) -> Any:
            now = time.time()
            run("DELETE FROM shared WHERE expires <= ?", now)
            return run("SELECT data, expires FROM shared WHERE key = ?", key).fetchone(), now

        row, now = self._do(work)
        return (json.loads(row[0]), row[1] - now) if row else None

    def keep(self, key: str, value: Any, seconds: float) -> None:
        self.keep_many({key: value}, seconds)

    def keep_many(self, values: dict[str, Any], seconds: float) -> None:
        def work(run: Callable[..., Any]) -> None:
            now = time.time()
            for key, value in values.items():
                run(
                    "INSERT INTO shared VALUES (?, ?, ?) ON CONFLICT (key) DO UPDATE SET data = excluded.data, expires = excluded.expires",
                    key, json.dumps(value), now + seconds,
                )

        self._do(work)
