#!/bin/sh
# Installe ce qui manque, construit l'interface si besoin, puis lance l'application.
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
URL="http://localhost:$PORT"

case "$PORT" in
  '' | *[!0-9]*) echo "PORT doit être un nombre (reçu : $PORT)." >&2; exit 1 ;;
esac
if curl -s -m 2 "$URL/api/health" 2>/dev/null | grep -q '"model"'; then
  echo "Music Finder tourne déjà : $URL"
  exit 0
fi
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null || curl -s -m 2 -o /dev/null "$URL" 2>/dev/null; then
  echo "Le port $PORT est déjà pris par une autre application. Essaie : PORT=$((PORT + 1)) ./run.sh" >&2
  exit 1
fi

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
MODEL_SHA256=a280825b334797cf677939db8cd5762c0392aedd0ca6415dbc1cd083f045e43c
matches() {
  { shasum -a 256 "$1" 2>/dev/null || sha256sum "$1"; } | grep -q "^$MODEL_SHA256"
}
if [ ! -f "$MODEL" ]; then
  echo "Téléchargement du modèle audio (18 Mo)..."
  mkdir -p backend/models
  curl -fL --progress-bar -o "$MODEL.part" \
    "https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bsdynamic-1.onnx" &&
    matches "$MODEL.part" &&
    mv "$MODEL.part" "$MODEL" || {
    rm -f "$MODEL.part"
    echo "Modèle indisponible ou altéré : la texture sonore reposera sur librosa seul." >&2
  }
fi

if [ ! -f frontend/dist/index.html ] ||
  [ -n "$(find frontend/src frontend/index.html frontend/public -newer frontend/dist/index.html | head -1)" ]; then
  command -v npm >/dev/null 2>&1 || { echo "Node.js est nécessaire pour construire l'interface." >&2; exit 1; }
  echo "Construction de l'interface..."
  (cd frontend && { [ node_modules/.package-lock.json -nt package-lock.json ] || npm ci --silent --no-audit --no-fund; } && npm run build --silent)
fi

# Ouvre le navigateur dès que le serveur répond (désactivable avec OPEN=0).
if [ "${OPEN:-1}" = "1" ] && [ -t 1 ]; then
  (
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
      if curl -s -m 1 -o /dev/null "$URL/api/health"; then
        if command -v open >/dev/null 2>&1; then open "$URL"
        elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL"; fi
        break
      fi
      sleep 0.5
    done
  ) &
fi

echo "Music Finder : $URL (Ctrl+C pour arrêter)"
exec .venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$PORT" --timeout-graceful-shutdown 3
