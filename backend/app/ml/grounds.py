"""Which reasons for rejection does a sentence state?"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.ml.embedder import get_embedder
from app.schemas import Ground

MODEL = Path(__file__).resolve().parent.parent / "data" / "grounds_model.npz"


# Claims desks write in shorthand. Spelling it out helps an encoder trained on general English.
SHORTHAND = {
    r"\bHTN\b": "hypertension",
    r"\b(?:T2)?DM\b": "diabetes mellitus",
    r"\bCAD\b": "coronary artery disease",
    r"\bK/?C/?O\b": "known case of",
    r"\bH/O\b": "history of",
    r"\bPED\b": "pre-existing disease",
    r"\bPF\b": "proposal form",
    r"\bW/P\b": "waiting period",
    r"\bDOA\b": "date of admission",
    r"\bDOD\b": "date of discharge",
    r"\bSI\b": "sum insured",
    r"\bRR\b": "room rent",
    r"\bICPs?\b": "indoor case papers",
    r"\bIPD\b": "inpatient",
    r"\bOPD\b": "outpatient",
    r"\bIx\b": "investigations",
    r"\bRx\b": "treatment",
    r"\bPt\b": "patient",
    r"\bNC\b": "no claim",
    r"\b(\d+)\s?M\b": r"\1 months",
    r"\b(\d+)\s?D\b": r"\1 days",
    r"\bhrs?\b": "hours",
    r"\byrs?\b": "years",
}


def spell_out(text: str) -> str:
    """Expand shorthand and undo the commonest OCR slips (prop0sal, disc1osure)."""
    text = re.sub(r"(?<=[a-z])0(?=[a-z])", "o", text)
    text = re.sub(r"(?<=[a-z])1(?=[a-z])", "l", text)
    for pattern, full in SHORTHAND.items():
        text = re.sub(pattern, full, text)
    return text


@dataclass
class Prediction:
    ground: Ground | None  # None means the sentence states no reason
    confidence: float
    probs: dict[str, float]


class GroundClassifier:
    def __init__(self) -> None:
        data = np.load(MODEL, allow_pickle=False)
        self._coef, self._intercept = data["coef"], data["intercept"]
        self.classes: list[str] = data["classes"].tolist()

    def predict_vectors(self, vectors: np.ndarray) -> list[Prediction]:
        logits = vectors @ self._coef.T + self._intercept
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)
        out = []
        for row in probs:
            best = int(row.argmax())
            label = self.classes[best]
            out.append(
                Prediction(
                    None if label == "none" else Ground(label),
                    float(row[best]),
                    dict(zip(self.classes, row.tolist(), strict=True)),
                )
            )
        return out

    def predict(self, texts: list[str]) -> list[Prediction]:
        return self.predict_vectors(get_embedder().encode([spell_out(t) for t in texts])) if texts else []


@lru_cache(maxsize=1)
def get_classifier() -> GroundClassifier:
    return GroundClassifier()
