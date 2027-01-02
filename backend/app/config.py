"""Configuration, lue depuis l'environnement et le fichier .env à la racine."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _on(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return value not in ("0", "non", "false", "off") if value else default


LASTFM_API_KEY = os.environ.get("LASTFM_API_KEY", "").strip()
DATA_DIR = Path(os.environ.get("DATA_DIR", "") or ROOT / "data")
MODEL_PATH = ROOT / "backend" / "models" / "discogs-effnet-bsdynamic-1.onnx"
CALIBRATION_PATH = ROOT / "backend" / "app" / "audio" / "calibration.npz"
FRONTEND_DIST = ROOT / "frontend" / "dist"

# Comptes : une base Postgres si elle est indiquée, sinon un fichier local. Sur Vercel, les fichiers
# disparaissent avec l'instance : sans base, les comptes y restent désactivés.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip() or (
    "" if os.environ.get("VERCEL") else str(DATA_DIR / "accounts.sqlite")
)
# Une même application Google sert à la connexion et à l'export vers YouTube.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
# Clé d'API simple : complète la recherche de vidéos pour l'écoute intégrale.
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
SPOTIFY_CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "").strip()
# Facultatif : retrouver sur Spotify les titres que les bases libres ne connaissent pas.
SPOTIFY_CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "").strip()
SOUNDCLOUD_CLIENT_ID = os.environ.get("SOUNDCLOUD_CLIENT_ID", "").strip()
SOUNDCLOUD_CLIENT_SECRET = os.environ.get("SOUNDCLOUD_CLIENT_SECRET", "").strip()

# Radios de YouTube Music, source principale des candidats. API non officielle : de quoi la couper si elle change.
YOUTUBE_RADIOS = _on("YOUTUBE_RADIOS", True)
# Écoute des extraits. Coupée avec les radios : elle occupe le processeur sans rien changer de mesurable au classement.
# Sans les radios, l'ancien moteur revient en entier, et il a besoin d'elle.
AUDIO_ANALYSIS = _on("AUDIO_ANALYSIS", not YOUTUBE_RADIOS)
# Nombre de titres comparés quand les radios ne suffisent pas.
SHORTLIST_SIZE = max(5, min(200, _int("SHORTLIST_SIZE", 60)))
# Processus d'analyse audio : on laisse de la marge au reste de la machine. 0 : dans le serveur même.
AUDIO_WORKERS = max(0, _int("AUDIO_WORKERS", max(1, min(5, (os.cpu_count() or 2) - 2))))

# Taille maximale du cache local, en mégaoctets.
CACHE_MAX_MB = max(10, _int("CACHE_MAX_MB", 300))
# Noms sous lesquels l'application accepte d'être appelée (protège du « DNS rebinding »).
ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()
] or ["localhost", "127.0.0.1", "[::1]"]

USER_AGENT = "music-similarity-finder/1.0"

DAY = 86_400
