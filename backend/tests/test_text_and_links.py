import pytest

from backend.app import text
from backend.app.sources.links import looks_like_url, matches_video, parse_link, video_queries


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
    assert text.is_imitation("X", "Hello (Slowed)") and not text.is_imitation("X", "Hello (Slowed)", speed_allowed=True)
    assert text.is_imitation("X", "Hello (Karaoke Slowed)", speed_allowed=True)


@pytest.mark.parametrize("title, name, speed", [
    ("PRAYER IN C (Hardtekk Slowed)", "prayer in c", "slowed"), ("Heaven - Hyper Slow", "heaven", "slowed"),
    ("Mr. Saxobeat Hypertechno Sped Up", "mr saxobeat", "sped up"), ("(Slowed) [Heaven]", "heaven", "slowed"),
    ("Best Part (feat. H.E.R.)", "best part", ""), ("Slow Dancing in the Dark", "slow dancing in the dark", ""),
    ("Money (2011 Remastered Version)", "money", ""), ("アイドル", "アイドル", ""), ("!!!", "!!!", ""),
])
def test_nom_et_vitesse_d_une_version(title, name, speed):
    assert (text.song_name(title), text.speed_change(title)) == (name, speed)


def test_meme_chanson():
    assert text.same_song("the fox and the farmer", "the farmer and the fox")
    assert text.same_song("around the world", "around the world la la la")
    assert not text.same_song("crazy", "crazy in love") and not text.same_song("hello", "home")


def test_un_titre_ralenti_n_est_pas_l_original():
    assert text.song_key("A", "Hello (Slowed)") != text.song_key("A", "Hello") == text.song_key("A", "Hello [Remastered]")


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


@pytest.mark.parametrize("title, channel, expected", [
    ("Daft Punk - Get Lucky (Official Audio) ft. Pharrell", "DaftPunkVEVO", "Daft Punk Get Lucky"),
    ("Queen – Bohemian Rhapsody (Official Video Remastered)", "Queen Official", "Queen Bohemian Rhapsody"),
    ("Au DD [Clip Officiel]", "PNL", "PNL Au DD"),
    ("Around the World", "Daft Punk - Topic", "Daft Punk Around the World"),
    ("YOASOBI「アイドル」 Official Music Video", "Ayase / YOASOBI", "YOASOBI アイドル"),
    ("BTS (방탄소년단) 'Dynamite' Official MV", "HYBE LABELS", "BTS Dynamite"),
])
def test_recherches_pour_une_video(title, channel, expected):
    assert any(q.endswith(expected) for q in video_queries(title, channel)), video_queries(title, channel)


def test_video_sans_rapport_refusee():
    track = {"title": "Bohemian Rhapsody", "artist": "Queen"}
    assert matches_video(track, "Queen – Bohemian Rhapsody (Official Video)", "Queen Official")
    assert not matches_video({"title": "Killer Queen", "artist": "Queen"}, "Queen – Bohemian Rhapsody", "Queen Official")
    assert not matches_video({"title": "Beats", "artist": "DJ X"}, "lofi hip hop radio beats to relax", "Lofi Girl")
    assert not matches_video({"title": "Fairytale", "artist": "Air"}, "Alexander Rybak - Fairytale", "Rybak")
    assert matches_video({"title": "One Dance", "artist": "Drake"}, "One Dance", "DrakeVEVO")


@pytest.mark.parametrize("url", ["https://[", "https://deezer.com\u2100/track/1", "http://", "https://youtu.be/", "spotify:track:x"])
def test_liens_mal_formes(url):
    assert parse_link(url) is None


def test_titres_avec_with():
    for title in ("Stay With Me", "Die With A Smile", "A Horse With No Name", "Vivre avec toi"):
        assert text.clean_title(title) == title
    assert text.clean_title("Señorita (with Camila Cabello)") == "Señorita"


def test_alphabets_et_symboles():
    assert text.norm("Beyoncé") == "beyonce" and text.norm("Røyksopp") == text.norm("Royksopp")
    assert text.norm("バス") != text.norm("パス") and text.norm("दिल") != text.norm("दाल")
    assert text.norm("!!!") != text.norm("†††") and not text.same_artist("!!!", "†††")
    assert text.norm("D.A.N.C.E.") == "dance" and text.norm("  ") == ""


def test_version_affichee():
    assert text.display_title("Are You Ready", "Are You Ready (Sam de Jong Remix)") == "Are You Ready (Sam de Jong Remix)"
    assert text.display_title("Get Lucky", "Get Lucky (feat. Pharrell Williams)") == "Get Lucky"
    assert text.display_title("Live Forever", "Live Forever (Remastered)") == "Live Forever"


def test_motifs_rapides_sur_entree_hostile():
    import time

    start = time.perf_counter()
    for hostile in ("a" + " " * 5000 + "b", "(" * 5000, "feat " * 2000, " - " * 2000, "[" + "official " * 2000):
        text.clean_title(hostile), text.versions(hostile), text.norm(hostile), text.artist_names(hostile)
        video_queries(hostile, hostile)
    assert time.perf_counter() - start < 0.5


def test_chanson_reconnue_dans_un_mashup():
    from backend.app.text import same_song, song_name

    def same(a, b):
        return same_song(song_name(a), song_name(b))

    assert same("Basic Minimum", "iPhone Kupi x Bare Minimum")
    assert same("Titanium × Roses (Slowed)", "Roses x Papaoutai")
    assert not same("Basic Minimum", "Bare Necessities")
    assert not same("Malcolm X", "X Gon' Give It To Ya")
    assert not same("Believer x Thunder", "Demons x Natural")
