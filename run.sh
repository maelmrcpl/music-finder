#!/bin/sh
# Installe ce qui manque, construit l'interface si besoin, puis lance l'application.
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8000}"

if [ ! -x .venv/bin/python ]; then
  PYTHON=""
  for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))'; then
      PYTHON="$candidate"
      break
    fi
  done
  [ -n "$PYTHON" ] || { echo "Python 3.11, 3.12 ou 3.13 est nécessaire." >&2; exit 1; }
  echo "Création de l'environnement Python..."
  "$PYTHON" -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ backend/requirements.txt -nt .venv/.installed ]; then
  echo "Installation des librairies Python..."
  .venv/bin/pip install -q -r backend/requirements.txt
  touch .venv/.installed
fi

MODEL=backend/models/discogs-effnet-bsdynamic-1.onnx
if [ ! -f "$MODEL" ]; then
  echo "Téléchargement du modèle audio (18 Mo)..."
  mkdir -p backend/models
  curl -fL --progress-bar -o "$MODEL.part" \
    "https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bsdynamic-1.onnx" &&
    mv "$MODEL.part" "$MODEL" ||
    echo "Modèle indisponible : la texture sonore reposera sur librosa seul." >&2
fi

if [ ! -f frontend/dist/index.html ] ||
  [ -n "$(find frontend/src frontend/index.html frontend/public -newer frontend/dist/index.html | head -1)" ]; then
  command -v npm >/dev/null 2>&1 || { echo "Node.js est nécessaire pour construire l'interface." >&2; exit 1; }
  echo "Construction de l'interface..."
  (cd frontend && { [ -d node_modules ] || npm ci --silent; } && npm run build --silent)
fi

echo "Music Finder : http://localhost:$PORT"
exec .venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$PORT"
