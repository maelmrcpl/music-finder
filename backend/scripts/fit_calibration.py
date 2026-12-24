"""Étape 2 de la calibration : apprend les statistiques utilisées par le score de texture.

Usage : .venv/bin/python -m backend.scripts.fit_calibration
Lit data/calibration_raw.json, écrit backend/app/audio/calibration.npz.
"""

from __future__ import annotations

import json

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import roc_auc_score

from ..app.audio.calibration import MOOD_FIELDS, Calibration
from ..app.config import CALIBRATION_PATH, DATA_DIR
from ..app.text import norm

COMPONENTS = 64
WHITENING = 0.25  # blanchiment partiel : 0 = PCA simple, 1 = axes tous égaux
EMBEDDING_SHARE = 0.8
# Score affiché pour chaque centile de similarité entre deux titres pris au hasard.
QUANTILES = [0.05, 0.50, 0.80, 0.95, 0.99, 0.998]
SCORES = [0.0, 0.18, 0.34, 0.50, 0.62, 0.72]  # le haut de l'échelle reste ouvert, pour départager un même genre


def main() -> None:
    rows = json.loads((DATA_DIR / "calibration_raw.json").read_text())
    emb = np.array([r["audio"]["embedding"] for r in rows])
    desc = np.array([r["audio"]["descriptors"] for r in rows])

    centred = emb - emb.mean(0)
    _, strengths, axes = np.linalg.svd(centred, full_matrices=False)
    axes = axes[:COMPONENTS] * (strengths[:COMPONENTS, None] / strengths[0]) ** -WHITENING

    # 13 moyennes MFCC, 13 variations MFCC, 7 contrastes, 9 descripteurs de brillance et de rythme
    weight = np.concatenate([np.full(13, 1.2), np.full(13, 0.7), np.full(7, 0.8), np.full(9, 1.3)])
    data = {
        "emb_mean": emb.mean(0), "emb_axes": axes, "emb_share": np.array(EMBEDDING_SHARE),
        "desc_mean": desc.mean(0), "desc_std": desc.std(0) + 1e-6, "desc_weight": weight,
        "score_y": np.array([*SCORES, 1.0]),
    }

    labelled = [i for i, r in enumerate(rows) if r["recco"]]
    target = np.array([[rows[i]["recco"][f] for f in MOOD_FIELDS] for i in labelled])
    projected = (centred @ axes.T)[labelled]
    model = Ridge(alpha=100 * float(projected.var())).fit(projected, target)
    data["mood_coef"], data["mood_bias"] = model.coef_.T, model.intercept_

    calibration = Calibration(data)
    vectors = [calibration.texture_vectors(r["audio"]) for r in rows]
    e, d = np.array([v["emb"] for v in vectors]), np.array([v["desc"] for v in vectors])
    pairs = np.triu_indices(len(rows), 1)
    cos_desc = (d @ d.T)[pairs]
    mixed = EMBEDDING_SHARE * (e @ e.T)[pairs] + (1 - EMBEDDING_SHARE) * cos_desc
    data["mix_x"] = np.array([*np.quantile(mixed, QUANTILES), 1.0])
    data["desc_x"] = np.array([*np.quantile(cos_desc, QUANTILES), 1.0])
    np.savez_compressed(CALIBRATION_PATH, **{k: np.asarray(v, dtype=np.float32) for k, v in data.items()})

    scores = np.interp(mixed, data["mix_x"], data["score_y"])
    genres, artists = np.array([r["genre"] for r in rows]), np.array([norm(r["artist"]) for r in rows])
    for label, groups in (("même style", genres), ("même artiste", artists)):
        same = (groups[:, None] == groups[None])[pairs]
        print(f"{label:13} score médian {np.median(scores[same]):.2f} contre {np.median(scores[~same]):.2f}"
              f" ailleurs, AUC {roc_auc_score(same, scores):.3f}")
    print("cosinus aux centiles", dict(zip([*QUANTILES, 1], data["mix_x"].round(2).tolist())))
    print(f"{len(rows)} titres, {CALIBRATION_PATH.stat().st_size / 1024:.0f} Ko")


if __name__ == "__main__":
    main()
