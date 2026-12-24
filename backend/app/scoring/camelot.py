"""Roue de Camelot : compatibilité harmonique entre deux tonalités."""

from __future__ import annotations

NOTES_FR = ["Do", "Do♯", "Ré", "Mi♭", "Mi", "Fa", "Fa♯", "Sol", "La♭", "La", "Si♭", "Si"]

# Position sur la roue pour chaque tonique (0 = Do), en majeur (B) puis mineur (A).
_MAJOR = [8, 3, 10, 5, 12, 7, 2, 9, 4, 11, 6, 1]
_MINOR = [5, 12, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10]

# Score selon le nombre de crans sur la roue, pour un même mode puis pour un mode différent.
_SAME_MODE = [1.0, 0.85, 0.5, 0.32, 0.2, 0.1, 0.05]
_OTHER_MODE = [0.9, 0.6, 0.35, 0.2, 0.12, 0.06, 0.0]
_PARALLEL = 0.45  # même tonique, mode différent (Do majeur / Do mineur)


def position(key: int, mode: int) -> tuple[int, str]:
    return (_MAJOR[key], "B") if mode == 1 else (_MINOR[key], "A")


def code(key: int, mode: int) -> str:
    number, letter = position(key, mode)
    return f"{number}{letter}"


def name(key: int, mode: int) -> str:
    return f"{NOTES_FR[key]} {'majeur' if mode == 1 else 'mineur'}"


def compatibility(a: tuple[int, int], b: tuple[int, int]) -> tuple[float, str]:
    """Score 0-1 et relation entre deux tonalités (tonique, mode)."""
    (number_a, letter_a), (number_b, letter_b) = position(*a), position(*b)
    gap = abs(number_a - number_b)
    steps = min(gap, 12 - gap)
    if letter_a == letter_b:
        relation = {0: "identique", 1: "voisine"}.get(steps, "éloignée" if steps > 2 else "proche")
        return _SAME_MODE[steps], relation
    if steps == 0:
        return _OTHER_MODE[0], "relative"
    if a[0] == b[0]:
        return _PARALLEL, "parallèle"
    return _OTHER_MODE[steps], "proche" if steps == 1 else "éloignée"
