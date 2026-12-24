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


LASTFM_API_KEY = os.environ.get("LASTFM_API_KEY", "").strip()
DATA_DIR = Path(os.environ.get("DATA_DIR", "") or ROOT / "data")
MODEL_PATH = ROOT / "backend" / "models" / "discogs-effnet-bsdynamic-1.onnx"
CALIBRATION_PATH = ROOT / "backend" / "app" / "audio" / "calibration.npz"
FRONTEND_DIST = ROOT / "frontend" / "dist"

# Nombre de titres analysés en profondeur (audio) pour chaque recherche.
SHORTLIST_SIZE = _int("SHORTLIST_SIZE", 60)
# Processus d'analyse audio : on laisse de la marge au reste de la machine.
AUDIO_WORKERS = _int("AUDIO_WORKERS", max(1, min(5, (os.cpu_count() or 2) - 2)))

USER_AGENT = "music-similarity-finder/1.0"

DAY = 86_400
