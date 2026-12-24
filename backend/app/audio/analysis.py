"""Analyse d'un extrait audio : tempo, tonalité, descripteurs de timbre et embedding.

Ces fonctions tournent dans des processus dédiés (voir pool.py) : elles ne dépendent
ni du cache ni du réseau.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import warnings
from functools import lru_cache
from typing import Any

import numpy as np

from ..config import MODEL_PATH

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

VERSION = 2  # à incrémenter si le calcul change : invalide les analyses en cache
SR = 22_050
MODEL_SR = 16_000

# Profils de tonalité d'Albrecht et Shanahan (majeur, mineur). Sur 160 titres comparés à
# ReccoBeats, avec un chroma CQT : 42 % d'accord exact et 73 % de tonalités compatibles,
# contre 35 % et 56 % avec un chroma STFT et les profils de Krumhansl.
MAJOR = np.array([0.238, 0.006, 0.111, 0.006, 0.137, 0.094, 0.016, 0.214, 0.009, 0.080, 0.008, 0.081])
MINOR = np.array([0.220, 0.006, 0.104, 0.123, 0.019, 0.103, 0.012, 0.214, 0.062, 0.022, 0.061, 0.052])


class AudioError(Exception):
    pass


def _strip_id3(data: bytes) -> bytes:
    """Retire l'en-tête ID3v2, que libsndfile ne sait pas ignorer en mémoire."""
    if data[:3] != b"ID3" or len(data) < 10:
        return data
    size = (data[6] & 0x7F) << 21 | (data[7] & 0x7F) << 14 | (data[8] & 0x7F) << 7 | (data[9] & 0x7F)
    return data[10 + size :]


def decode(data: bytes) -> np.ndarray:
    """Décode un extrait MP3 ou AAC en mono 22,05 kHz."""
    import soundfile as sf
    from scipy.signal import resample_poly

    try:
        samples, rate = sf.read(io.BytesIO(_strip_id3(data)), dtype="float32", always_2d=True)
        mono = samples.mean(axis=1)
        if rate != SR:
            divisor = int(np.gcd(rate, SR))
            mono = resample_poly(mono, SR // divisor, rate // divisor)
    except Exception:
        if not shutil.which("ffmpeg"):
            raise AudioError("format non lu, et ffmpeg est absent") from None
        run = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"],
            input=data, capture_output=True, timeout=30,
        )
        mono = np.frombuffer(run.stdout, dtype=np.float32)
    mono = np.asarray(mono, dtype=np.float32)
    if len(mono) < 5 * SR or float(np.abs(mono).max(initial=0.0)) < 1e-4:
        raise AudioError("extrait trop court ou silencieux")
    return mono


@lru_cache(maxsize=1)
def _session() -> Any:
    import onnxruntime as ort

    if not MODEL_PATH.exists():
        return None
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1  # le parallélisme se fait entre titres
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(MODEL_PATH), options, providers=["CPUExecutionProvider"])


def embed(y: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Embedding Discogs-EffNet (1280 valeurs) et probabilités des 400 styles Discogs.

    Le prétraitement reproduit celui d'Essentia (TensorflowInputMusiCNN) : 16 kHz,
    fenêtres de 512, pas de 256, 96 bandes mel en puissance, log10(1 + 10000 x),
    découpés en blocs de 128 trames tous les 62.
    """
    import librosa
    from scipy.signal import resample_poly

    session = _session()
    if session is None:
        return None
    y16 = resample_poly(y, 320, 441)  # 22 050 vers 16 000 Hz
    mel = librosa.feature.melspectrogram(y=y16, sr=MODEL_SR, n_fft=512, hop_length=256, n_mels=96)
    frames = np.log10(1 + 10_000 * mel).T.astype(np.float32)
    patches = np.stack([frames[i : i + 128] for i in range(0, len(frames) - 127, 62)])
    outputs = session.run(None, {session.get_inputs()[0].name: patches})
    styles = next(o for o in outputs if o.shape[1] == 400).mean(axis=0)
    vector = next(o for o in outputs if o.shape[1] == 1280).mean(axis=0)
    return vector, styles


def _tonality(chroma: np.ndarray) -> tuple[int, int, float]:
    """(tonique 0-11, mode 1=majeur, netteté 0-1) par corrélation avec les profils."""
    scores = np.array(
        [[np.corrcoef(np.roll(profile, k), chroma)[0, 1] for k in range(12)] for profile in (MINOR, MAJOR)]
    )
    mode, key = np.unravel_index(int(scores.argmax()), scores.shape)
    ranked = np.sort(scores.ravel())
    clarity = float(np.clip((ranked[-1] - ranked[-3]) / 0.15, 0, 1)) * float(np.clip(ranked[-1], 0, 1))
    return int(key), int(mode), round(clarity, 3)


def waveform(y: np.ndarray, bars: int = 96) -> list[int]:
    """Niveau de chaque tranche de l'extrait (0 à 100), pour dessiner sa forme d'onde."""
    levels = np.array([np.sqrt(np.mean(part**2)) for part in np.array_split(y, bars)])
    return [int(round(v)) for v in 100 * (levels / (levels.max() + 1e-9)) ** 0.8]


def loudness(y: np.ndarray) -> float:
    """Niveau moyen perçu en dB, sans les silences : sert à égaliser deux extraits comparés."""
    frames = y[: len(y) // SR * SR].reshape(-1, SR // 2)
    levels = 20 * np.log10(np.sqrt(np.mean(frames**2, axis=1)) + 1e-9)
    return round(float(np.mean(levels[levels > levels.max() - 20])), 1)


def describe(y: np.ndarray) -> dict[str, Any]:
    """Descripteurs librosa, calculés sur un seul spectrogramme pour aller vite."""
    import librosa

    y = librosa.util.normalize(y)
    spectrum = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
    power = spectrum**2
    mel_db = librosa.power_to_db(librosa.feature.melspectrogram(S=power, sr=SR, n_mels=96))
    mfcc = librosa.feature.mfcc(S=mel_db, n_mfcc=14)[1:]
    onset = librosa.onset.onset_strength(S=mel_db, sr=SR)
    # La médiane des bandes ignore les attaques isolées : tempo plus stable.
    pulse_env = librosa.onset.onset_strength(S=mel_db, sr=SR, aggregate=np.median)
    tempo = float(np.atleast_1d(librosa.feature.tempo(onset_envelope=pulse_env, sr=SR))[0])
    tuning = librosa.estimate_tuning(S=spectrum, sr=SR)
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=1024, tuning=tuning)
    key, mode, clarity = _tonality(chroma.mean(axis=1))
    centroid = librosa.feature.spectral_centroid(S=spectrum, sr=SR)[0]
    rolloff = librosa.feature.spectral_rolloff(S=spectrum, sr=SR)[0]
    flatness = librosa.feature.spectral_flatness(S=spectrum)[0]
    contrast = librosa.feature.spectral_contrast(S=spectrum, sr=SR)
    rms = librosa.feature.rms(S=spectrum)[0]
    beats = np.fft.irfft(np.abs(np.fft.rfft(onset - onset.mean(), 2 * len(onset))) ** 2)[1:200]
    pulse = float(beats.max() / (np.sum((onset - onset.mean()) ** 2) + 1e-9))
    peaks = librosa.util.peak_pick(onset, pre_max=3, post_max=3, pre_avg=10, post_avg=10, delta=0.4, wait=3)

    vector = np.concatenate([
        mfcc.mean(axis=1),
        np.log1p(mfcc.std(axis=1)),
        contrast.mean(axis=1),
        [
            np.log(centroid.mean() + 1), np.log(centroid.std() + 1), np.log(rolloff.mean() + 1),
            np.log(flatness.mean() + 1e-6), rms.std() / (rms.mean() + 1e-6),
            np.log1p(onset.mean()), np.log1p(onset.std()), len(peaks) / (len(y) / SR), pulse,
        ],
    ])
    return {
        "tempo": round(tempo, 2),
        "key": key,
        "mode": mode,
        "key_clarity": clarity,
        "brightness": round(float(centroid.mean()), 1),
        "percussiveness": round(float(onset.mean()), 4),
        "dynamics": round(float(rms.std() / (rms.mean() + 1e-6)), 4),
        "descriptors": [round(float(v), 5) for v in vector],
    }


def analyze(data: bytes) -> dict[str, Any]:
    y = decode(data)
    result = describe(y) | {"waveform": waveform(y), "loudness": loudness(y)}
    embedded = embed(y)
    if embedded is not None:
        vector, styles = embedded
        top = styles.argsort()[::-1][:5]
        result["embedding"] = [round(float(v), 4) for v in vector]
        result["styles"] = [[int(i), round(float(styles[i]), 3)] for i in top]
    return result


def warm_up() -> None:
    """Compile et charge tout au démarrage, pour que la première recherche soit rapide."""
    rng = np.random.default_rng(0)
    y = rng.normal(size=SR * 6).astype(np.float32) * 0.1
    describe(y)
    embed(y)
