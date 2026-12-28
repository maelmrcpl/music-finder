import json
from pathlib import Path

import pytest

from backend.app.scoring import camelot
from backend.app.scoring.engine import CRITERIA, DEFAULT_WEIGHTS, Profile, blend, build_profile, compare, mood_similarity, tempo_similarity, total
from backend.app.scoring.tags import TagSpace, clean

CASES = json.loads((Path(__file__).parent / "scoring-cases.json").read_text())
MOOD = dict(energy=0.7, danceability=0.6, valence=0.5, acousticness=0.1, instrumentalness=0.0, speechiness=0.05)
RECCO = MOOD | {"tempo": 120.0, "key": 9, "mode": 0}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_total_partage_avec_le_frontend(case):
    assert total(case["criteria"], case["weights"]) == pytest.approx(case["expected"], abs=1e-6)


def test_memes_poids_par_defaut_que_le_frontend():
    assert [c["weights"] for c in CASES if c.get("defaults")] == [DEFAULT_WEIGHTS]


def test_la_proximite_des_radios_prime():
    def culture(tags=None, **links):
        other = Profile(tags=tags or {}, **links)
        return compare(Profile(tags={"rap": 1, "drill": 1}), other, TagSpace([{"rap": 1, "drill": 1}] * 3))["culture"]

    near, cited, unseen = culture(proximity=0.9), culture(proximity=0.4, listening=1), culture(proximity=0.0, listening=1, tags={"rap": 1, "drill": 1})
    assert (near["score"], near["confidence"], cited["score"]) == (0.9, 1.0, 0.4)
    assert unseen["score"] <= 0.5 and unseen["confidence"] == 1, "absent des radios : en retrait, même très lié ailleurs"
    assert culture(proximity=0.0)["confidence"] == 1 and culture()["confidence"] == 0, "sans radio, l'absence ne dit rien"
    assert "mêmes personnes" in near["text"]


def test_tempo_identique_et_equivalent():
    assert tempo_similarity(120, 120) == (1.0, "direct")
    assert tempo_similarity(75, 150) == (pytest.approx(0.92), "double")
    assert tempo_similarity(150, 75) == (pytest.approx(0.92), "half")


def test_tempo_decroit_avec_l_ecart():
    scores = [tempo_similarity(120, b)[0] for b in (120, 123, 126, 132, 145)]
    assert scores == sorted(scores, reverse=True)
    assert scores[1] > 0.8 and scores[-1] < 0.05


@pytest.mark.parametrize("key, expected", [
    ((9, 0), "8A"), ((0, 1), "8B"), ((6, 0), "11A"), ((11, 1), "1B"), ((8, 0), "1A"), ((5, 1), "7B"),
])
def test_codes_camelot(key, expected):
    assert camelot.code(*key) == expected


def test_chaque_tonalite_a_un_code_unique():
    assert len({camelot.code(k, m) for k in range(12) for m in (0, 1)}) == 24


def test_compatibilite_harmonique():
    la_mineur = (9, 0)
    assert camelot.compatibility(la_mineur, la_mineur) == (1.0, "identique")
    assert camelot.compatibility(la_mineur, (0, 1)) == (0.9, "relative")
    assert camelot.compatibility(la_mineur, (4, 0)) == (0.85, "voisine")
    assert camelot.compatibility(la_mineur, (9, 1))[1] == "parallèle"
    assert camelot.compatibility(la_mineur, (3, 0))[0] < 0.1
    for a in range(12):
        for b in range(12):
            assert camelot.compatibility((a, 0), (b, 1)) == camelot.compatibility((b, 1), (a, 0))


def test_ambiance():
    assert mood_similarity(MOOD, MOOD) == 1.0
    close = mood_similarity(MOOD, MOOD | {"energy": 0.75})
    far = mood_similarity(MOOD, MOOD | {"energy": 0.1, "valence": 0.05, "acousticness": 0.95})
    assert close > 0.95 and far < 0.1


def test_reccobeats_prioritaire_et_confiance_renforcee_si_accord():
    audio = {"tempo": 60.0, "key": 9, "mode": 0, "key_clarity": 0.8, "descriptors": [0.0] * 42}
    profile = build_profile(RECCO, audio)
    assert (profile.tempo, profile.key, profile.key_confidence) == (120.0, (9, 0), 1.0)
    fallback = build_profile(None, audio)
    assert fallback.tempo == 60.0 and 0 < fallback.key_confidence < 0.6 and fallback.tempo_confidence < 1


def test_donnees_absentes_sans_plantage():
    criteria = compare(build_profile(RECCO, None), Profile(), TagSpace([]))
    assert all(c["confidence"] == 0 for c in criteria.values())
    assert total(criteria) == 0


def test_reccobeats_incomplet():
    profile = build_profile({"tempo": 0, "key": -1, "mode": 1, "energy": 0.5}, None)
    assert profile.tempo is None and profile.key is None and profile.mood is None


def test_tags():
    assert clean({"Hip-Hop": 2, "seen live": 9, "discogs 100 vinyls": 3, "2013": 1, "cloud rap": 1, "PNL": 4}, {"pnl"}) == {
        "hip hop": 2, "cloud rap": 1,
    }
    docs = [{"rap": 1, "cloud rap": 1}, {"rap": 1, "cloud rap": 1}, {"rap": 1, "boom bap": 1}, {"rap": 1}, {"rap": 1}]
    space = TagSpace(docs)
    near, shared = space.similarity(docs[0], docs[1])
    far, _ = space.similarity(docs[0], docs[2])
    assert near == pytest.approx(1) and far < near and shared[0] == "cloud rap"
    assert space.similarity(docs[0], {}) == (0.0, [])


def test_plusieurs_titres_de_depart_favorisent_ce_qui_les_relie():
    def pair(a, b, confidence=1.0):
        rows = [{c: {"score": s, "confidence": confidence, "text": "Même tempo"} for c in CRITERIA} for s in (a, b)]
        return blend(rows, ["A", "B"])["tempo"]

    assert pair(0.6, 0.6)["score"] > pair(1.0, 0.1)["score"], "la copie d'un seul des titres passe après"
    assert pair(0.2, 0.9)["text"] == "Même tempo, avec «\u00a0B\u00a0»"
    assert pair(0.5, 0.5, 0.0)["confidence"] == 0
