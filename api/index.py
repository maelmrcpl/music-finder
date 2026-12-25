"""Point d'entrée de l'API sur Vercel. L'interface, elle, est servie à part en fichiers statiques.

Seul /tmp est accessible en écriture, et le cache y disparaît avec l'instance. L'analyse audio se
fait dans le serveur : l'hébergement n'offre qu'un cœur et pas de mémoire partagée entre processus.
"""

import os
from pathlib import Path

import lazy_loader

for name, value in {
    "DATA_DIR": "/tmp/music-finder",
    "NUMBA_CACHE_DIR": "/tmp/numba",
    "AUDIO_WORKERS": "0",
    "ALLOWED_HOSTS": "*",  # Vercel ne transmet que les domaines du projet
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
}.items():
    os.environ.setdefault(name, value)

# Vercel retire les fichiers .pyi des librairies, or librosa s'en sert pour se charger : on lui
# fournit une copie. L'extension finit par « i » car lazy_loader lit alors le fichier tel quel.
STUBS = Path(__file__).parent / "librosa_stubs"
_attach_stub = lazy_loader.attach_stub


def _attach_stub_or_copy(package: str, filename: str):
    copy = STUBS / f"{package}.stubi"
    missing = not Path(filename).with_suffix(".pyi").exists()
    return _attach_stub(package, str(copy) if missing and copy.exists() else filename)


lazy_loader.attach_stub = _attach_stub_or_copy

from backend.app.main import app  # noqa: E402

__all__ = ["app"]
