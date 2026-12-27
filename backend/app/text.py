"""Normalisation des titres et artistes, pour dédoublonner et reconnaître les versions."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

MAX_LENGTH = 300  # au-delà, ce n'est plus un titre, et les motifs deviendraient lents

# « with » et « avec » font partie de vrais titres (« Stay With Me ») : ils ne comptent
# comme mention d'invité qu'entre parenthèses, déjà retirées par _BRACKETS.
_FEAT = re.compile(r" (?:feat|ft|featuring)\b\.? .*$", re.I)
_GUESTS = re.compile(r"[\(\[][^\)\]]*\b(?:feat|ft|avec|with|prod)\b[^\)\]]*[\)\]]", re.I)
_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_SUFFIX = re.compile(
    r"\s+-\s+(?:.*\b(?:remaster(?:ed)?|version|edit|mix|remix|live|mono|stereo|single|album|bonus|"
    r"acoustic|instrumental|demo|original|deluxe|session|soundtrack|from)\b.*|\d{4}.*)$",
    re.I,
)
_SPLIT_ARTISTS = re.compile(r"\s*(?:,|;|/|&|\+|\bfeat\b\.?|\bft\b\.?|\bfeaturing\b|\bx\b|\bvs\b\.?|\bwith\b|\band\b)\s*", re.I)

_VERSIONS = {
    "live": r"\blive\b(?! (?:forever|your|my|in|and|to|like|it|for|a|is|the)\b)|\ben concert\b|\bunplugged\b|\d{4}[‐-]\d{2}[‐-]\d{2}",
    "remix": r"\bremix(?:ed)?\b|\bflip\b|\bbootleg\b|\bmashup\b|\brework\b|\bvip mix\b",
    "cover": r"\btv[ -]size\b|\bcover(?:ed)?\b|\btribute\b|\bmade (?:famous|popular)\b|\bin the style of\b|\boriginally performed\b|\bhommage\b|\breprise de\b|"
    r"\bvocal version\b|\blullaby (?:version|rendition)\b|\bal estilo de\b|\bcomo lo canta\b|オルゴール",
    "karaoke": r"\bkaraok[eé]\b|カラオケ|\bbacking track\b|\bminus one\b|\bplayback\b",
    "speed": r"\bsped[ -]?up\b|\bslowed\b|\bnightcore\b|\b8d\b|\breverb\b",
    "instrumental": r"\binstrumental\b|\bacapella\b|\ba cappella\b",
}
_VERSIONS_RE = {name: re.compile(rx, re.I) for name, rx in _VERSIONS.items()}

_OTHER_TAKE = re.compile(r"\b(?:acoustic|acoustique|demo|re-?recorded|extended|session|orchestral|piano version|english version)\b", re.I)
# Titre ralenti ou accéléré par un auditeur. « Reverb » et « 8D » seuls ne changent pas la vitesse.
_SPEEDS = {
    "slowed": re.compile(r"\bslowed\b|\b(?:super|ultra|hyper|extremely)[ -]+slow\b", re.I),
    "sped up": re.compile(r"\bspe+d[ -]?up\b|\bnightcore\b", re.I),
}
# Ce qu'une mise en ligne ajoute au nom de la chanson : vitesse, format, style du remix.
_EXTRAS = re.compile(
    r"\b(?:(?:super|ultra|hyper|extremely|perfect(?:ly)?|over|hell|mega)[ -]+)?(?:slowed|sped)(?:[ -]?(?:down|up))?(?: to perfection)?\b|"
    r"\b(?:super|ultra|hyper|extremely)[ -]+slow\b|\bspeed[ -]?up\b|"
    r"\b(?:nightcore|reverb(?:ed)?|8d|bass ?boosted|best part|second drop|instrumental|remaster(?:ed)?|radio edit|extended(?: mix)?|"
    r"original mix|official(?: music)?(?: video| audio)?|lyrics?|tiktok|version|visuali[sz]er|audio|clip officiel)\b|"
    r"\b(?:(?:hyper|hard) ?techno|techno|(?:hard ?)?tekk(?:no)?|hard ?style|hardstylish|jump ?style|phonk|frenchcore|remix|mix|edit|"
    r"cover|bootleg|flip|rework|mashup|epic|orchestral|piano)\b",
    re.I,
)
_MASHUP = re.compile(r" (?:x|vs) ")
_FAKE_ARTIST = re.compile(
    r"\bkaraok[eé]\b|\btribute\b|\bcover(?:s| band| version)\b|\bhits? (?:factory|crew|masters)\b|"
    r"\blullab(?:y|ies)\b|\brockabye baby\b|\b8[- ]?bit\b|\bpiano dreamers\b|\bvitamin string\b|\bringtone|\bmusic box\b|\bparty tyme\b|\bameritz\b|\bzzang\b|\bsing2piano\b|\borgel\b|オルゴール|カラオケ|歌っちゃ王",
    re.I,
)


_LETTERS = str.maketrans({
    "ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i", "æ": "ae", "œ": "oe", "ß": "ss", "þ": "th",
})


def _tidy(value: str) -> str:
    """Espaces réduits et longueur bornée."""
    return " ".join((value or "")[: 4 * MAX_LENGTH].split())[:MAX_LENGTH]


@lru_cache(maxsize=20_000)
def norm(value: str) -> str:
    """Minuscules, sans accents ni ponctuation.

    Les accents ne sont retirés que des alphabets latin, grec et cyrillique : en japonais ou en
    hindi, ces signes changent le mot. Un nom fait uniquement de symboles (« !!! ») est gardé.
    """
    value = _tidy(value).lower()
    letters: list[str] = []
    european = False
    for char in unicodedata.normalize("NFKD", value.translate(_LETTERS)):
        if unicodedata.category(char) in ("Mn", "Mc"):
            if not european:
                letters.append(char)
            continue
        european = char < "\u0530"
        letters.append(char)
    text = unicodedata.normalize("NFC", "".join(letters)).replace("&", " and ")
    text = re.sub(r"[’'`´.]", "", text)
    text = "".join(c if c.isalnum() or unicodedata.category(c) in ("Mn", "Mc") else " " for c in text)
    return " ".join(text.split()) or value


def clean_title(title: str) -> str:
    """Titre sans mentions de version : « Hey (feat. X) [Remastered] » devient « Hey »."""
    title = _tidy(title)
    stripped = _SUFFIX.sub("", _BRACKETS.sub("", title))
    return (_FEAT.sub("", stripped) or stripped or title).strip()


def display_title(short: str, full: str) -> str:
    """Titre à afficher : la version complète quand elle désigne un autre enregistrement."""
    if not short or versions(full) - versions(short) or _OTHER_TAKE.search(full) and not _OTHER_TAKE.search(short):
        return full or short
    return short


def versions(title: str) -> set[str]:
    title = _tidy(title)
    return {name for name, rx in _VERSIONS_RE.items() if rx.search(title)}


def artist_names(credit: str) -> list[str]:
    names = [norm(part) for part in _SPLIT_ARTISTS.split(_tidy(credit))]
    names = [re.sub(r"^the ", "", n) for n in names if n]
    return names or [norm(credit)]


def same_artist(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return re.sub(r"^the ", "", norm(a)) == re.sub(r"^the ", "", norm(b)) or bool(
        set(artist_names(a)) & set(artist_names(b))
    )


def song_key(artist: str, title: str) -> str:
    key = f"{artist_names(artist)[0]}|{norm(clean_title(title)) or norm(title)}"
    return f"{key}|{speed}" if (speed := speed_change(title)) else key  # ralenti, ce n'est plus le même titre


def title_within(short: str, long: str) -> bool:
    """Un titre en contient un autre, par mots entiers : « Rap » n'est pas dans « Trap »."""
    return bool(short) and f" {short} " in f" {long} "


def is_fake_artist(artist: str) -> bool:
    """Orchestres de reprises, karaokés et autres comptes de remplissage."""
    return bool(_FAKE_ARTIST.search(artist or ""))


def speed_change(title: str) -> str:
    """« slowed » ou « sped up » si le titre l'annonce, sinon une chaîne vide."""
    title = _tidy(title)
    return next((name for name, rx in _SPEEDS.items() if rx.search(title)), "")


def is_altered(title: str) -> bool:
    """Titre ralenti, accéléré ou noyé dans l'écho par un auditeur."""
    return "speed" in versions(title) or bool(speed_change(title))


def is_remake(title: str) -> bool:
    """Le titre annonce une version : vitesse, remix, style, format."""
    return bool(_EXTRAS.search(_tidy(title)))


@lru_cache(maxsize=20_000)
def song_name(title: str) -> str:
    """Nom de la chanson, le même pour toutes ses versions : « PRAYER IN C (Hardtekk Slowed) » donne « prayer in c »."""
    title = _GUESTS.sub(" ", _tidy(title)).replace("×", " x ")
    for base in (_FEAT.sub("", _BRACKETS.sub(" ", title)), title):
        name = _EXTRAS.sub(" ", base)
        if any(c.isalnum() for c in name):
            return norm(name)
    return norm(clean_title(title))


def same_song(a: str, b: str) -> bool:
    """Deux noms de chanson identiques, à l'ordre ou à un ajout près."""
    if a == b or min(len(a), len(b)) > 7 and (title_within(a, b) or title_within(b, a)):
        return True
    x, y = set(a.split()), set(b.split())
    if min(len(x), len(y)) > 1 and len(x & y) / len(x | y) >= 0.75:
        return True
    halves = _halves(a), _halves(b)
    return max(map(len, halves)) > 1 and any(_alike(p, q) for p in halves[0] for q in halves[1])


def _halves(name: str) -> list[str]:
    """Les chansons d'un mashup : « iphone kupi x bare minimum » en réunit deux."""
    return [part for part in _MASHUP.split(name) if part]


def _alike(a: str, b: str) -> bool:
    """La même chanson, au besoin déformée : un mashup écrit « Bare Minimum » pour « Basic Minimum »."""
    if a == b:
        return len(a) >= 5
    return min(len(a), len(b)) >= 10 and " " in a and " " in b and SequenceMatcher(None, a, b).ratio() >= 0.8


def is_imitation(artist: str, title: str, *, speed_allowed: bool = False) -> bool:
    """`speed_allowed` : garder les titres ralentis ou accélérés, quand on part de l'un d'eux."""
    refused = {"cover", "karaoke"} if speed_allowed and speed_change(title) else {"cover", "karaoke", "speed"}
    return is_fake_artist(artist) or bool(versions(title) & refused)


_ORIGINAL = re.compile(r"(?:originally performed by|made famous by|in the style of|原曲歌手[:：])\s*([^\])）]+)", re.I)


def original_artist(title: str) -> str:
    """Artiste original cité par un karaoké ou une reprise : « Lemon [Originally Performed By X] »."""
    found = _ORIGINAL.search(_tidy(title))
    return found.group(1).strip() if found else ""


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
