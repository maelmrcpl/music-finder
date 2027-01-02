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

# Windows (Git Bash) range Python ailleurs, et son « python3 » n'est souvent qu'un raccourci vers le Microsoft Store.
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*) VENV=.venv/Scripts/python.exe ;;
  *) VENV=.venv/bin/python ;;
esac
if [ ! -x "$VENV" ]; then
  [ "$VENV" = .venv/bin/python ] && PYTHONS="python3.13 python3.12 python3.11 python3.14 python3" ||
    PYTHONS="py:-3.13 py:-3.12 py:-3.11 py:-3.14 python"
  CREATED=""
  for candidate in $PYTHONS; do
    command="${candidate%%:*}" version=""
    [ "$command" = "$candidate" ] || version="${candidate#*:}"
    if command -v "$command" >/dev/null 2>&1 &&
      "$command" $version -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null; then
      echo "Création de l'environnement Python..."
      had=$([ -e .venv ] && echo 1 || true)
      # Interrompu en route, un environnement à moitié fait passerait ensuite pour bon.
      "$command" $version -m venv .venv || { [ -n "$had" ] || rm -rf .venv; echo "Environnement Python impossible à créer." >&2; exit 1; }
      CREATED=1
      break
    fi
  done
  [ -n "$CREATED" ] || { echo "Python 3.11 à 3.14 est nécessaire." >&2; exit 1; }
fi
if [ ! -f .venv/.installed ] || [ backend/requirements.txt -nt .venv/.installed ]; then
  echo "Installation des librairies Python..."
  "$VENV" -m pip install -q --disable-pip-version-check -r backend/requirements.txt
  touch .venv/.installed
fi

# Le modèle ne sert qu'à l'écoute des extraits, coupée par défaut (AUDIO_ANALYSIS).
if "$VENV" -c 'import sys; from backend.app.config import AUDIO_ANALYSIS; sys.exit(not AUDIO_ANALYSIS)'; then
  backend/scripts/fetch_model.sh ||
    echo "La texture sonore reposera sur librosa seul." >&2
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
        elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL"
        elif command -v cmd.exe >/dev/null 2>&1; then cmd.exe //c start "" "$URL"; fi
        break
      fi
      sleep 0.5
    done
  ) &
fi

echo "Music Finder : $URL (Ctrl+C pour arrêter)"
exec "$VENV" -m backend.app --port "$PORT"
