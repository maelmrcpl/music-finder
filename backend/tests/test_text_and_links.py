import pytest

from backend.app import text
from backend.app.sources.links import clean_video_title, looks_like_url, parse_link


@pytest.mark.parametrize("raw, expected", [
    ("Get Lucky (feat. Pharrell Williams)", "Get Lucky"),
    ("Come As You Are - Remastered 2021", "Come As You Are"),
    ("Hurt [Live]", "Hurt"),
    ("One More Time feat. Romanthony", "One More Time"),
    ("Weird Fishes / Arpeggi", "Weird Fishes / Arpeggi"),
    ("(Sittin' On) The Dock of the Bay", "The Dock of the Bay"),
    ("Anti-Hero", "Anti-Hero"),
])
def test_titre_nettoye(raw, expected):
    assert text.clean_title(raw) == expected


@pytest.mark.parametrize("title", ["(Interlude)", "Feat. X", "", "1999"])
def test_titre_jamais_vide_sans_raison(title):
    assert bool(text.clean_title(title)) == bool(title)


@pytest.mark.parametrize("artist, title, duplicate", [
    ("Daft Punk", "Get Lucky (Radio Edit)", True),
    ("Daft Punk feat. Pharrell Williams", "Get Lucky", True),
    ("Daughter", "Get Lucky", True),
    ("Walt Ribeiro", "Daft Punk Get Lucky For Orchestra", True),
    ("Daft Punk", "Instant Crush", False),
    ("Kylie Minogue", "Lucky", False),
])
def test_versions_du_meme_titre(artist, title, duplicate):
    assert text.is_duplicate_of("Daft Punk", "Get Lucky", artist, title) is duplicate


def test_homonymes_gardes():
    assert not text.is_duplicate_of("Adele", "Hello", "Lionel Richie", "Hello")


def test_homonymes_reperes():
    assert text.is_homonym("Fleetwood Mac", "Dreams - 2004 Remaster", "Glee Cast", "Dreams (feat. Kristin Chenoweth)")
    assert not text.is_homonym("Fleetwood Mac", "Dreams", "Fleetwood Mac", "Dreams (Live)")
    assert not text.is_homonym("Fleetwood Mac", "Dreams", "Gabrielle", "Dreams Come True")


def test_imitations():
    assert text.is_imitation("Karaoke Hits Band", "Hello")
    assert text.is_imitation("歌っちゃ王", "Lemon [カラオケ]")
    assert not text.is_imitation("Adele", "Hello")


@pytest.mark.parametrize("url, expected", [
    ("https://www.deezer.com/fr/track/3135556?utm=x", ("deezer", "3135556")),
    ("open.spotify.com/intl-fr/track/3mJniN9tHOtKru4vhsuiHu", ("spotify", "3mJniN9tHOtKru4vhsuiHu")),
    ("https://youtu.be/5NV6Rdv1a3I?t=3", ("youtube", "5NV6Rdv1a3I")),
    ("https://music.youtube.com/watch?v=5NV6Rdv1a3I&list=x", ("youtube", "5NV6Rdv1a3I")),
    ("https://link.deezer.com/s/abc", ("deezer_short", "https://link.deezer.com/s/abc")),
    ("https://www.deezer.com/album/12", None),
    ("https://deezer.com.pirate.example/track/1", None),
    ("https://pirate.example/?u=deezer.com/track/1", None),
])
def test_liens(url, expected):
    assert parse_link(url) == expected


def test_texte_et_lien_distingues():
    assert looks_like_url("https://exemple.fr") and looks_like_url("deezer.com/track/1")
    assert not looks_like_url("deezer nuts") and not looks_like_url("Daft Punk")


def test_titre_de_video():
    assert clean_video_title("Daft Punk - Get Lucky (Official Audio) ft. Pharrell", "DaftPunkVEVO") == "Daft Punk Get Lucky"
    assert clean_video_title("Au DD [Clip Officiel]", "PNL") == "PNL Au DD"
    assert clean_video_title("Around the World", "Daft Punk - Topic") == "Daft Punk Around the World"
