"""Analyse audio sur des sons de synthèse dont on connaît le tempo et la tonalité."""

import io

import numpy as np
import pytest
import soundfile as sf

from backend.app.audio.analysis import SR, AudioError, _strip_id3, analyze, decode, describe
from backend.app.audio.calibration import MOOD_FIELDS, load


def wav(y, rate=44_100):
    buffer = io.BytesIO()
    sf.write(buffer, y, rate, format="WAV")
    return buffer.getvalue()


def song(bpm=120, chords=((57, 60, 64), (62, 65, 69), (64, 68, 71), (57, 60, 64)), seconds=16, rate=44_100, bright=1.0):
    """Percussion régulière et accords ; par défaut la mineur : Am, Dm, E, Am."""
    t = np.arange(int(seconds * rate)) / rate
    y = np.zeros_like(t)
    beat = 60 / bpm
    for i in range(int(seconds / beat)):
        start = int(i * beat * rate)
        length = min(int(0.06 * rate), len(y) - start)
        y[start : start + length] += np.random.default_rng(i).normal(size=length) * np.exp(-np.arange(length) / (0.012 * rate))
    for i, chord in enumerate(np.array_split(np.arange(len(t)), len(chords))):
        for note in chords[i]:
            f = 440 * 2 ** ((note - 69) / 12)
            y[chord] += 0.15 * sum(bright**k * np.sin(2 * np.pi * f * (k + 1) * t[chord]) / (k + 1) for k in range(4))
    return (y / np.abs(y).max() * 0.8).astype(np.float32)


@pytest.mark.parametrize("bpm", [90, 120, 140])
def test_tempo(bpm):
    found = describe(decode(wav(song(bpm))))["tempo"]
    assert min(abs(np.log2(found / bpm) - k) for k in (-1, 0, 1)) < 0.05


def test_tonalite():
    result = describe(decode(wav(song())))
    assert (result["key"], result["mode"]) == (9, 0)


def test_extraits_invalides():
    for data in (b"", b"pas du son", wav(np.zeros(44_100 * 10)), wav(song(seconds=2))):
        with pytest.raises(AudioError):
            decode(data)


def test_en_tete_id3_retire():
    assert _strip_id3(b"ID3\x04\x00\x00\x00\x00\x00\x02xxSON") == b"SON"
    assert _strip_id3(b"RIFF1234567") == b"RIFF1234567"


def test_texture_et_ambiance_estimee():
    a, b, c = analyze(wav(song())), analyze(wav(song(bpm=122))), analyze(wav(np.random.default_rng(1).normal(size=44_100 * 12) * 0.2))
    calibration = load()
    va, vb, vc = (calibration.texture_vectors(x) for x in (a, b, c))
    assert calibration.texture(va, va) == pytest.approx(1, abs=0.01)
    assert calibration.texture(va, vb) > calibration.texture(va, vc)
    mood = calibration.estimate_mood(a)
    if a.get("embedding"):  # modèle présent : voir backend/scripts/fetch_model.sh
        assert set(mood) == set(MOOD_FIELDS) and all(0 <= v <= 1 for v in mood.values())
    assert len(decode(wav(song()))) == pytest.approx(16 * SR, rel=0.01)


async def test_processus_liberes_au_repos(monkeypatch):
    import asyncio

    from backend.app.audio import pool as pool_module

    monkeypatch.setattr(pool_module, "IDLE_SECONDS", 0.05)
    pool = pool_module.AudioPool(workers=1)
    assert "tempo" in await pool.analyze(wav(song(seconds=8)))
    assert pool._pool is not None
    await asyncio.sleep(0.15)
    assert pool._pool is None
    assert "error" in await pool.analyze(b"pas du son")  # le groupe se relance à la demande
    pool.close()


async def test_analyse_dans_le_serveur_sans_processus(monkeypatch):
    """Certains hébergements refusent les processus : l'analyse doit alors s'en passer."""
    import asyncio

    from backend.app.audio import pool as pool_module

    def refused(*_, **__):
        raise OSError("processus interdits")

    monkeypatch.setattr(pool_module, "ProcessPoolExecutor", refused)
    pool = pool_module.AudioPool(workers=0)
    pool.start()
    good, bad = await asyncio.gather(pool.analyze(wav(song(seconds=8))), pool.analyze(b"pas du son"))
    pool.close(force=True)
    assert "tempo" in good and "error" in bad


def _crash_on_marker(data):
    import os

    from backend.app.audio.pool import _analyze

    if data == b"fatal":
        os._exit(1)
    return {"ok": True} if data.startswith(b"bon") else _analyze(data)


async def test_un_extrait_fatal_n_emporte_pas_les_autres(monkeypatch):
    import asyncio

    from backend.app.audio import pool as pool_module

    monkeypatch.setattr(pool_module, "_analyze", _crash_on_marker)
    monkeypatch.setattr(pool_module, "_init", int)
    pool = pool_module.AudioPool(workers=2)
    results = await asyncio.gather(*(pool.analyze(b"fatal" if i == 3 else b"bon%d" % i) for i in range(8)))
    pool.close()
    assert [i for i, r in enumerate(results) if "error" in r] == [3]
