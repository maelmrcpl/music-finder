"""Moteur de score hybride : cinq critères, chacun avec un score, une confiance et une explication."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..audio.calibration import MOOD_FIELDS, load
from . import camelot
from .tags import TagSpace

CRITERIA = ("tempo", "harmony", "mood", "texture", "culture")
# Mesuré sur 27 titres de départ, face à des playlists humaines : les affinités seules y arrivent aussi bien (0,512)
# qu'avec la texture (0,517, à 0,04 près). Le reste ne départage que des titres au public voisin.
# Mêmes valeurs que DEFAULT_WEIGHTS dans frontend/src/scoring.ts ; tests/scoring-cases.json vérifie les deux.
DEFAULT_WEIGHTS = {"tempo": 0, "harmony": 0, "mood": 5, "texture": 10, "culture": 85}
# Sans les radios (YOUTUBE_RADIOS=0), réglage de l'ancien moteur : le son compte alors le plus.
CLASSIC_WEIGHTS = {"tempo": 10, "harmony": 5, "mood": 15, "texture": 40, "culture": 30}

TEMPO_SIGMA = 0.06  # écart-type en octaves : environ 4 % d'écart de BPM
OCTAVE_CEILING = 0.92  # 75 contre 150 BPM : équivalent, mais pas identique
UNSEEN = 0.5  # part gardée par les autres liens d'un titre que les radios n'ont pas cité
COVERAGE_FLOOR = 0.6  # part du score conservée quand presque aucun critère n'est mesurable

# (poids, écart-type mesuré sur l'échantillon de calibration) : met les dimensions à la même échelle.
MOOD_SCALE = {
    "energy": (1.3, 0.23),
    "danceability": (1.0, 0.18),
    "valence": (1.2, 0.26),
    "acousticness": (1.0, 0.30),
    "instrumentalness": (0.8, 0.33),
    "speechiness": (0.6, 0.12),
}
MOOD_LABELS = {
    "energy": ("plus énergique", "plus calme"),
    "danceability": ("plus dansant", "moins dansant"),
    "valence": ("plus joyeux", "plus mélancolique"),
    "acousticness": ("plus acoustique", "moins acoustique"),
    "instrumentalness": ("plus instrumental", "plus chanté"),
    "speechiness": ("plus parlé", "moins parlé"),
}


HARMONY_LABELS = {
    "relative": "Tonalité compatible",
    "voisine": "Tonalité compatible",
    "parallèle": "Tonalité assez proche",
    "proche": "Tonalité assez proche",
    "éloignée": "Tonalité éloignée",
}


@dataclass
class Profile:
    """Tout ce que l'on sait d'un titre au moment de le comparer."""

    tempo: float | None = None
    tempo_confidence: float = 0.0
    key: tuple[int, int] | None = None
    key_confidence: float = 0.0
    mood: dict[str, float] | None = None
    mood_confidence: float = 0.0
    texture: dict[str, np.ndarray] | None = None
    tags: dict[str, float] = field(default_factory=dict)
    listening: float = 0.0  # co-écoute 0-1
    playlists: float = 0.0  # co-occurrence en playlists 0-1
    proximity: float | None = None  # recoupement des radios 0-1 ; None si elles ne savent rien du titre de départ


def build_profile(recco: dict[str, Any] | None, audio: dict[str, Any] | None) -> Profile:
    """Fusionne ReccoBeats (prioritaire) et l'analyse locale."""
    profile = Profile()
    if recco:
        if (recco.get("tempo") or 0) > 30:
            profile.tempo, profile.tempo_confidence = float(recco["tempo"]), 1.0
        if recco.get("key") is not None and recco["key"] >= 0 and recco.get("mode") is not None:
            profile.key, profile.key_confidence = (int(recco["key"]), int(recco["mode"])), 0.9
        if all(recco.get(f) is not None for f in MOOD_FIELDS):
            profile.mood, profile.mood_confidence = {f: float(recco[f]) for f in MOOD_FIELDS}, 1.0
    if audio and "error" not in audio:
        if profile.tempo is None and audio.get("tempo"):
            profile.tempo, profile.tempo_confidence = audio["tempo"], 0.7
        if audio.get("key_clarity", 0) > 0:
            local = (audio["key"], audio["mode"])
            if profile.key is None:
                profile.key = local
                profile.key_confidence = round(0.25 + 0.35 * audio["key_clarity"], 2)
            elif camelot.compatibility(profile.key, local)[0] >= 0.85:
                profile.key_confidence = 1.0  # deux analyses indépendantes concordent
        if profile.mood is None:
            profile.mood = load().estimate_mood(audio)
            profile.mood_confidence = 0.6 if profile.mood else 0.0
        profile.texture = load().texture_vectors(audio)
    return profile


def shown_bpm(tempo: float) -> int:
    """BPM entier, arrondi partout de la même façon."""
    return math.floor(tempo + 0.5)


def tempo_similarity(a: float, b: float) -> tuple[float, str]:
    """Gaussienne sur l'écart en octaves, en reconnaissant le half-time et le double-time."""
    gap = math.log2(b / a)
    options = [(abs(gap), 1.0, "direct"), (abs(gap - 1), OCTAVE_CEILING, "double"), (abs(gap + 1), OCTAVE_CEILING, "half")]
    scored = [(ceiling * math.exp(-0.5 * (d / TEMPO_SIGMA) ** 2), kind) for d, ceiling, kind in options]
    return max(scored)


def mood_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    """Distance euclidienne pondérée et normalisée, convertie en score 0-1."""
    total = sum(w for w, _ in MOOD_SCALE.values())
    distance = sum(w * ((a[f] - b[f]) / s) ** 2 for f, (w, s) in MOOD_SCALE.items()) / total
    return math.exp(-0.5 * distance / 0.55)


def _tempo(source: Profile, other: Profile) -> dict[str, Any]:
    if source.tempo is None or other.tempo is None:
        return _missing("Tempo inconnu")
    score, kind = tempo_similarity(source.tempo, other.tempo)
    bpm = f"{shown_bpm(source.tempo):.0f} et {shown_bpm(other.tempo):.0f} BPM"
    if score < 0.35:
        ratio = other.tempo / source.tempo
        text = f"Tempo {'plus rapide' if ratio > 1 else 'plus lent'} ({bpm})"
    elif kind != "direct":
        text = f"Tempo deux fois plus {'rapide' if kind == 'double' else 'lent'}, donc compatible ({bpm})"
    else:
        text = f"{'Même tempo' if score > 0.93 else 'Tempo proche'} ({bpm})"
    return _result(score, min(source.tempo_confidence, other.tempo_confidence), text)


def _harmony(source: Profile, other: Profile) -> dict[str, Any]:
    if source.key is None or other.key is None:
        return _missing("Tonalité inconnue")
    score, relation = camelot.compatibility(source.key, other.key)
    code_a, code_b = camelot.code(*source.key), camelot.code(*other.key)
    if relation == "identique":
        text = f"Même tonalité ({camelot.name(*other.key)}, {code_b})"
    else:
        text = f"{HARMONY_LABELS[relation]} ({code_a} et {code_b})"
    return _result(score, source.key_confidence * other.key_confidence, text)


def _mood(source: Profile, other: Profile) -> dict[str, Any]:
    if not source.mood or not other.mood:
        return _missing("Ambiance inconnue")
    score = mood_similarity(source.mood, other.mood)
    gaps = {f: (other.mood[f] - source.mood[f]) / MOOD_SCALE[f][1] for f in MOOD_FIELDS}
    marked = sorted((f for f in gaps if abs(gaps[f]) > 0.75), key=lambda f: -abs(gaps[f]))[:2]
    differences = " et ".join(MOOD_LABELS[f][0 if gaps[f] > 0 else 1] for f in marked)
    if score > 0.8:
        text = "Énergie et humeur presque identiques"
    else:
        label = "Ambiance proche" if score > 0.6 else "Ambiance un peu différente" if score > 0.35 else "Ambiance différente"
        text = f"{label}\u00a0: {differences}" if differences else label
    return _result(score, min(source.mood_confidence, other.mood_confidence), text)


def _texture(source: Profile, other: Profile) -> dict[str, Any]:
    if not source.texture or not other.texture:
        return _missing("Texture sonore non analysée")
    score = load().texture(source.texture, other.texture)
    label = next(
        text for floor, text in (
            (0.85, "Texture sonore quasi identique"), (0.65, "Texture sonore très proche"),
            (0.45, "Texture sonore apparentée"), (0.0, "Texture sonore différente"),
        ) if score >= floor
    )
    return _result(score, 1.0 if "emb" in source.texture and "emb" in other.texture else 0.7, label)


def _culture(source: Profile, other: Profile, tags: TagSpace) -> dict[str, Any]:
    """Radios d'abord, sinon tags communs, co-écoutes et playlists, dont chaque preuve renforce les autres."""
    together = 1 - (1 - 0.9 * other.listening) * (1 - 0.8 * other.playlists)
    if source.tags and other.tags:
        cosine, shared = tags.similarity(source.tags, other.tags)
        tag_score = min(1.0, cosine / 0.85) ** 0.8
        # On ne cite que des tags mis en avant pour le titre de départ : les autres étonnent.
        main = sorted(source.tags, key=lambda t: -source.tags[t])[:6]
        shared = [t for t in shared if t in main]
        score, confidence = 1 - (1 - 0.75 * tag_score) * (1 - 0.6 * together), 1.0
    elif together > 0:
        shared, score, confidence = [], together, 0.6
    elif other.proximity is None:
        return _missing("Pas de données communautaires")
    else:
        shared, score = [], 0.0
    if other.proximity is not None:
        score, confidence = other.proximity or UNSEEN * score, 1.0
    parts = []
    if shared:
        parts.append("Tags communs\u00a0: " + ", ".join(shared[:3]))
    if other.proximity:
        often = "" if other.proximity >= 0.65 else "souvent " if other.proximity >= 0.45 else "parfois "
        parts.append(f"{often}écouté par les mêmes personnes")
    elif other.listening >= 0.5:
        parts.append("souvent écoutés ensemble")
    elif other.playlists >= 0.4:
        parts.append("réunis dans les mêmes playlists")
    text = "\u00a0; ".join(parts) or "Peu de liens dans les écoutes"
    return _result(score, confidence, text[0].upper() + text[1:]) | {"tags": shared[:6]}


def _result(score: float, confidence: float, text: str) -> dict[str, Any]:
    return {"score": round(min(1.0, max(0.0, score)), 4), "confidence": round(confidence, 3), "text": text}


def _missing(text: str) -> dict[str, Any]:
    return {"score": 0.0, "confidence": 0.0, "text": text}


def compare(source: Profile, other: Profile, tags: TagSpace) -> dict[str, dict[str, Any]]:
    return {
        "tempo": _tempo(source, other),
        "harmony": _harmony(source, other),
        "mood": _mood(source, other),
        "texture": _texture(source, other),
        "culture": _culture(source, other, tags),
    }


def blend(pairs: list[dict[str, dict[str, Any]]], names: list[str]) -> dict[str, dict[str, Any]]:
    """Critères face à plusieurs titres de départ.

    La moyenne seule placerait en tête la copie d'un des titres : le lien le plus faible compte double.
    """
    if len(pairs) == 1:
        return pairs[0]
    result: dict[str, dict[str, Any]] = {}
    for name in CRITERIA:
        known = [(p[name], n) for p, n in zip(pairs, names) if p[name]["confidence"] > 0]
        if not known:
            result[name] = pairs[0][name]
            continue
        scores = [c["score"] for c, _ in known]
        best, near = max(known, key=lambda item: item[0]["score"])
        confidence = sum(c["confidence"] for c, _ in known) / len(pairs)
        score = 0.6 * sum(scores) / len(scores) + 0.4 * min(scores)
        result[name] = best | _result(score, confidence, f"{best['text']}, avec «\u00a0{near}\u00a0»")
    return result


def total(criteria: dict[str, dict[str, Any]], weights: dict[str, float] | None = None) -> float:
    """Moyenne pondérée par l'importance et la confiance.

    Même formule que frontend/src/scoring.ts ; tests/scoring-cases.json vérifie les deux.
    """
    weights = weights or DEFAULT_WEIGHTS
    asked = sum(max(0.0, weights.get(c, 0)) for c in CRITERIA)
    known = sum(max(0.0, weights.get(c, 0)) * criteria[c]["confidence"] for c in CRITERIA)
    if asked <= 0 or known <= 0:
        return 0.0
    mean = sum(max(0.0, weights.get(c, 0)) * criteria[c]["confidence"] * criteria[c]["score"] for c in CRITERIA) / known
    return mean * (COVERAGE_FLOOR + (1 - COVERAGE_FLOOR) * known / asked)
