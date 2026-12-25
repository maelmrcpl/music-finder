"""Normalisation des titres et artistes, pour dédoublonner et reconnaître les versions."""

from __future__ import annotations

import re
import unicodedata

_FEAT = re.compile(r"\s*[\(\[]?\s*\b(?:feat|ft|featuring|with|avec)\b\.?\s.*$", re.I)
_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_SUFFIX = re.compile(
    r"\s+-\s+(?:.*\b(?:remaster(?:ed)?|version|edit|mix|remix|live|mono|stereo|single|album|bonus|"
    r"acoustic|instrumental|demo|original|deluxe|session|soundtrack|from)\b.*|\d{4}.*)$",
    re.I,
)
_SPLIT_ARTISTS = re.compile(r"\s*(?:,|;|/|&|\+|\bfeat\b\.?|\bft\b\.?|\bfeaturing\b|\bx\b|\bvs\b\.?|\bwith\b|\band\b)\s*", re.I)

_VERSIONS = {
    "live": r"\blive\b|\ben concert\b|\bunplugged\b|\d{4}[‐-]\d{2}[‐-]\d{2}",
    "remix": r"\bremix(?:ed)?\b|\bflip\b|\bbootleg\b|\bmashup\b|\brework\b|\bvip mix\b",
    "cover": r"\bcover(?:ed)?\b|\btribute\b|\bmade famous\b|\bin the style of\b|\boriginally performed\b|\bhommage\b|\breprise de\b",
    "karaoke": r"\bkaraok[eé]\b|カラオケ|\bbacking track\b|\bminus one\b|\bplayback\b",
    "speed": r"\bsped[ -]?up\b|\bslowed\b|\bnightcore\b|\b8d\b|\breverb\b",
    "instrumental": r"\binstrumental\b|\bacapella\b|\ba cappella\b",
}
_VERSIONS_RE = {name: re.compile(rx, re.I) for name, rx in _VERSIONS.items()}

_FAKE_ARTIST = re.compile(
    r"\bkaraok[eé]\b|\btribute\b|\bcover(?:s| band| version)\b|\bhits? (?:factory|crew|masters)\b|"
    r"\blullab(?:y|ies)\b|\brockabye baby\b|\b8[- ]?bit\b|\bpiano dreamers\b|\bvitamin string\b|\bringtone",
    re.I,
)


def norm(value: str) -> str:
    """Minuscules, sans accents ni ponctuation. Garde les alphabets non latins."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c)).lower()
    value = value.replace("&", " and ")
    value = re.sub(r"[’'`´.]", "", value)
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).replace("_", " ")
    return re.sub(r"\s+", " ", value).strip()


def clean_title(title: str) -> str:
    """Titre sans mentions de version : « Hey (feat. X) [Remastered] » devient « Hey »."""
    stripped = _BRACKETS.sub("", title or "")
    stripped = _SUFFIX.sub("", stripped)
    without_feat = _FEAT.sub("", stripped)
    return (without_feat or stripped or title or "").strip()


def versions(title: str) -> set[str]:
    return {name for name, rx in _VERSIONS_RE.items() if rx.search(title or "")}


def artist_names(credit: str) -> list[str]:
    names = [norm(part) for part in _SPLIT_ARTISTS.split(credit or "")]
    names = [re.sub(r"^the ", "", n) for n in names if n]
    return names or [norm(credit)]


def same_artist(a: str, b: str) -> bool:
    return re.sub(r"^the ", "", norm(a)) == re.sub(r"^the ", "", norm(b)) or bool(
        set(artist_names(a)) & set(artist_names(b))
    )


def song_key(artist: str, title: str) -> str:
    return f"{artist_names(artist)[0]}|{norm(clean_title(title)) or norm(title)}"


def is_fake_artist(artist: str) -> bool:
    """Orchestres de reprises, karaokés et autres comptes de remplissage."""
    return bool(_FAKE_ARTIST.search(artist or ""))


def is_imitation(artist: str, title: str) -> bool:
    return is_fake_artist(artist) or bool(versions(title) & {"cover", "karaoke", "speed"})


def is_duplicate_of(source_artist: str, source_title: str, artist: str, title: str) -> bool:
    """Même chanson que la source : autre version, ou reprise par un autre artiste."""
    mine, other = norm(clean_title(source_title)), norm(clean_title(title))
    if not other:
        return False
    if same_artist(source_artist, artist):
        return mine == other or (len(mine) > 5 and mine in other) or (len(other) > 5 and other in mine)
    if mine == other:
        # Un titre d'un seul mot (« Hello ») peut être une simple homonymie : voir is_homonym.
        return len(mine.split()) > 1 or bool(versions(title) & {"cover", "karaoke", "remix", "speed"})
    return len(mine) > 5 and mine in norm(title) and norm(source_artist) in norm(title)


def is_homonym(source_artist: str, source_title: str, artist: str, title: str) -> bool:
    """Même titre chez un autre artiste : une reprise, ou une chanson sans rapport."""
    same_title = norm(clean_title(source_title)) == norm(clean_title(title))
    return same_title and not same_artist(source_artist, artist)
