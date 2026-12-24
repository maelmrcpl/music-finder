"""Statistiques de référence, apprises sur un échantillon varié (voir backend/scripts).

Elles servent à trois choses :
- mettre tous les descripteurs à la même échelle ;
- traduire une similarité cosinus brute en score 0-1 lisible ;
- estimer énergie, valence, etc. depuis le son quand ReccoBeats ne connaît pas le titre.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from ..config import CALIBRATION_PATH

MOOD_FIELDS = ("energy", "danceability", "valence", "acousticness", "instrumentalness", "speechiness")


class Calibration:
    def __init__(self, data: dict[str, np.ndarray]):
        self.data = data

    def _embedding(self, vector: np.ndarray) -> np.ndarray:
        centred = (np.asarray(vector) - self.data["emb_mean"]) @ self.data["emb_axes"].T
        return centred / (np.linalg.norm(centred) + 1e-9)

    def _descriptors(self, vector: np.ndarray) -> np.ndarray:
        scaled = (np.asarray(vector) - self.data["desc_mean"]) / self.data["desc_std"]
        scaled = np.clip(scaled, -4, 4) * self.data["desc_weight"]
        return scaled / (np.linalg.norm(scaled) + 1e-9)

    def texture_vectors(self, audio: dict[str, Any]) -> dict[str, np.ndarray]:
        vectors = {"desc": self._descriptors(audio["descriptors"])}
        if audio.get("embedding"):
            vectors["emb"] = self._embedding(audio["embedding"])
        return vectors

    def texture(self, a: dict[str, np.ndarray], b: dict[str, np.ndarray]) -> float:
        """Similarité de texture 0-1 : cosinus des embeddings et des descripteurs."""
        desc = float(a["desc"] @ b["desc"])
        if "emb" in a and "emb" in b:
            weight = float(self.data["emb_share"])
            raw = weight * float(a["emb"] @ b["emb"]) + (1 - weight) * desc
            return float(np.interp(raw, self.data["mix_x"], self.data["score_y"]))
        return float(np.interp(desc, self.data["desc_x"], self.data["score_y"]))

    def estimate_mood(self, audio: dict[str, Any]) -> dict[str, float] | None:
        if not audio.get("embedding"):
            return None
        projected = (np.asarray(audio["embedding"]) - self.data["emb_mean"]) @ self.data["emb_axes"].T
        values = projected @ self.data["mood_coef"] + self.data["mood_bias"]
        return {f: round(float(np.clip(v, 0, 1)), 3) for f, v in zip(MOOD_FIELDS, values)}


@lru_cache(maxsize=1)
def load() -> Calibration:
    with np.load(CALIBRATION_PATH) as archive:
        return Calibration({k: archive[k] for k in archive.files})
