#!/bin/sh
# Télécharge le modèle audio s'il manque. Échoue si le fichier est indisponible ou altéré.
set -e
cd "$(dirname "$0")/../.."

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
    echo "Modèle audio indisponible ou altéré." >&2
    exit 1
  }
fi
