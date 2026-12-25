"""Similarité de tags communautaires (TF-IDF calculé sur les titres comparés)."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable

from ..text import norm

# Tags sans contenu musical.
_NOISE = re.compile(
    r"^(?:seen live|favou?rites?|my .*|love|awesome|best.*|good|cool|amazing|epic|beautiful|spotify|albums?.*|"
    r"\d{4}|\d+ .*|under \d+.*|.*\bstars?\b|check.*|owned|wishlist|fixme.*|to listen|.*\d{4}.*|"
    r"english|american|british|uk|usa|male|female|male vocalists?|female vocalists?|offizielle charts|"
    r"british|britannique|american|americain|french|francais|german|canadian|swedish|australian|irish|scottish|european|"
    r"france|germany|sweden|canada|australia|japan|italy|england|united kingdom|united states|"
    r"discogs.*|.*\bvinyls?\b.*|sacd|multichannel|dr\d+|.*\bisrc\b.*|barcode|.*cover art.*|do not .*|needs .*|laut ?de|nigerian|brazilian|spanish|italian|belgian|icelandic|norwegian|dsd|flac|cd|lp|compilation|instrument|jazz instrument|"
    r"death by .*|billboard.*|grammy.*|certified.*|.*\blyrics\b|explicit)$"
)
_ALIASES = {
    "hiphop": "hip hop", "rnb": "r and b", "r b": "r and b", "r n b": "r and b", "contemporary r and b": "r and b", "rhythm and blues": "r and b", "electronica": "electronic",
    "electro": "electronic", "dnb": "drum and bass", "drum n bass": "drum and bass", "synthpop": "synth pop",
    "lofi": "lo fi", "alt rock": "alternative rock", "french rap": "rap francais", "french hip hop": "rap francais",
    "kpop": "k pop", "chillout": "chill out", "triphop": "trip hop", "house music": "house",
    "dance music": "dance", "hiphop rap": "hip hop", "electronica dance": "electronic",
    "dance and electronica": "electronic", "pop rap": "rap",
}


def clean(tags: dict[str, float], banned: frozenset[str] | set[str] = frozenset()) -> dict[str, float]:
    """Uniformise les tags et retire le bruit. `banned` : noms d'artistes, qui ne décrivent pas le son."""
    result: dict[str, float] = {}
    for raw, weight in tags.items():
        tag = norm(raw)
        tag = _ALIASES.get(tag, tag)
        if len(tag) < 3 or len(tag) > 32 or tag in banned or _NOISE.match(tag):
            continue
        result[tag] = max(result.get(tag, 0.0), weight)
    # Un vote isolé sur l'artiste pèse peu : on l'écarte dès que d'autres tags existent.
    solid = {t: w for t, w in result.items() if w > 0.55}
    return solid if len(solid) >= 3 else result


class TagSpace:
    def __init__(self, documents: Iterable[dict[str, float]]):
        documents = [d for d in documents if d]
        # Plus un tag est rare, plus il distingue ; le lissage évite qu'un tag quasi unique domine.
        counts = Counter(tag for d in documents for tag in d)
        self.size = len(documents)
        self._idf = {t: math.log((1 + self.size) / (3 + n)) + 0.8 for t, n in counts.items()}

    def _vector(self, tags: dict[str, float]) -> dict[str, float]:
        default = math.log((1 + self.size) / 3) + 0.8
        return {t: w * self._idf.get(t, default) for t, w in tags.items()}

    def similarity(self, a: dict[str, float], b: dict[str, float]) -> tuple[float, list[str]]:
        """Cosinus TF-IDF et tags communs, du plus caractéristique au moins caractéristique."""
        va, vb = self._vector(a), self._vector(b)
        shared = {t: va[t] * vb[t] for t in va.keys() & vb.keys()}
        norm_a = math.sqrt(sum(v * v for v in va.values()))
        norm_b = math.sqrt(sum(v * v for v in vb.values()))
        if not shared or not norm_a or not norm_b:
            return 0.0, []
        return sum(shared.values()) / (norm_a * norm_b), sorted(shared, key=lambda t: -shared[t])
