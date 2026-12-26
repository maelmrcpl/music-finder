"""Hébergement sur Vercel : point d'entrée de l'API et en-têtes des fichiers statiques."""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from importlib.util import find_spec
from pathlib import Path

from backend.app.config import ROOT
from backend.app.security import HEADERS, SPOTIFY_HEADERS, SPOTIFY_PAGE

START = """
from fastapi.testclient import TestClient
from api.index import app
with TestClient(app, base_url="https://music-finder-abc.vercel.app") as client:
    assert client.get("/api/health").json()["ok"]
    assert app.state.finder.pool.threaded
"""


ANALYSE = """
import api.index, librosa
from backend.app.audio.analysis import analyze
from backend.tests.test_audio import song, wav
assert librosa.__file__.startswith({folder!r})
assert "tempo" in analyze(wav(song(seconds=8)))
"""


def execute(code, tmp_path, **extra):
    names = ("AUDIO_WORKERS", "ALLOWED_HOSTS")
    env = {k: v for k, v in os.environ.items() if k not in names} | {"DATA_DIR": str(tmp_path)} | extra
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr


def test_l_api_demarre_avec_les_reglages_de_vercel(tmp_path):
    execute(START, tmp_path)


def test_librosa_fonctionne_sans_les_fichiers_pyi_retires_par_vercel(tmp_path):
    installed = Path(find_spec("librosa").origin).parent
    shutil.copytree(installed, tmp_path / "librosa", ignore=shutil.ignore_patterns("*.pyi", "__pycache__"))
    execute(ANALYSE.format(folder=str(tmp_path)), tmp_path, PYTHONPATH=str(tmp_path))


def test_les_copies_des_fichiers_pyi_sont_a_jour():
    installed = Path(find_spec("librosa").origin).parent
    expected = {
        ".".join(("librosa", *f.parent.relative_to(installed).parts)): f.read_text()
        for f in installed.rglob("__init__.pyi")
    }
    assert {f.stem: f.read_text() for f in (ROOT / "api" / "librosa_stubs").iterdir()} == expected


def test_l_interface_garde_les_memes_en_tetes_de_securite():
    rules = json.loads((ROOT / "vercel.json").read_text())["headers"]
    by_source = {r["source"]: {h["key"]: h["value"] for h in r["headers"]} for r in rules}
    assert by_source["/((?!api/|lecteur-spotify\\.html$).*)"] == HEADERS
    assert by_source[SPOTIFY_PAGE] == SPOTIFY_HEADERS
    # Aucune adresse ne doit échapper aux deux règles.
    general = re.compile("/((?!api/|lecteur-spotify\\.html$).*)")
    for path in ("/", "/inconnue", "/lecteur-spotify.htmlx", "/lecteur-spotify.html/x", "/lecteur-spotify.js"):
        assert general.fullmatch(path), path
    assert not general.fullmatch(SPOTIFY_PAGE)


def test_aucune_dependance_oubliee():
    def names(lines):
        return {re.split(r"[=<>]", line)[0].lower() for line in lines}

    deployed = tomllib.loads((ROOT / "api" / "pyproject.toml").read_text())["project"]["dependencies"]
    assert names((ROOT / "backend" / "requirements.txt").read_text().split()) <= names(deployed)
