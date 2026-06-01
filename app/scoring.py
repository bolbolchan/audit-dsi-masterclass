from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models import Submission, SubmissionStored

BENCHMARKS_PATH = Path(__file__).parent / "data" / "benchmarks.json"

# Chargement des benchmarks nationaux
with open(BENCHMARKS_PATH) as f:
    BENCHMARKS: dict = json.load(f)

# Définition des axes du radar
AXES = [
    {"key": "q2", "label": "Onboarding IT", "max_score": 3},
    {"key": "q3", "label": "Identité (SSO)", "max_score": 3},
    {"key": "q4", "label": "Source de vérité", "max_score": 2},
    {"key": "q5", "label": "Souveraineté Data", "max_score": 3},
    {"key": "q6", "label": "Pilotage BI", "max_score": 2},
    {"key": "q7", "label": "Maturité IA", "max_score": 4},
]


def normalize_score(raw: int, max_score: int) -> float:
    """Normalise un score brut en pourcentage 0-100."""
    if max_score <= 1:
        return 0.0
    return round((raw - 1) / (max_score - 1) * 100, 1)


def compute_scores(submission: Submission) -> dict[str, float]:
    """Calcule les scores normalisés pour chaque axe."""
    scores: dict[str, float] = {}
    for axis in AXES:
        key = axis["key"]
        max_score = axis["max_score"]
        if key == "q7":
            raw = max(submission.q7) if submission.q7 else 1
        else:
            raw = getattr(submission, key)
        scores[key] = normalize_score(raw, max_score)
    return scores


def get_national_averages() -> list[float]:
    """Retourne les moyennes nationales dans l'ordre des axes."""
    return [BENCHMARKS["axes"][axis["key"]]["national_avg"] for axis in AXES]


def compute_room_averages(submissions: list[SubmissionStored]) -> list[float]:
    """Calcule les moyennes de la salle pour chaque axe."""
    if not submissions:
        return [0.0] * len(AXES)

    averages = []
    for axis in AXES:
        key = axis["key"]
        values = [s.scores.get(key, 0.0) for s in submissions]
        avg = sum(values) / len(values)
        averages.append(round(avg, 1))
    return averages


def get_axis_labels() -> list[str]:
    """Retourne les labels des axes dans l'ordre."""
    return [axis["label"] for axis in AXES]


def get_axis_keys() -> list[str]:
    """Retourne les clés des axes dans l'ordre."""
    return [axis["key"] for axis in AXES]
