from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.engine.pipeline import read_policy

FOLDER = Path(__file__).resolve().parent.parent / "samples"

SAMPLES = [
    {"key": "moratorium", "title": "Undisclosed blood pressure",
     "summary": "A heart claim refused for non-disclosure, after six years of cover.", "file": "letter_moratorium"},
    {"key": "wrong_clause", "title": "Cataract surgery, wrong clause",
     "summary": "Refused under a clause that is about something else.", "file": "letter_wrong_clause"},
    {"key": "documents", "title": "Closed for missing papers",
     "summary": "A dengue claim closed because hospital papers never arrived.", "file": "letter_documents"},
    {"key": "exclusion", "title": "Nose surgery for appearance",
     "summary": "A refusal that holds up. See what Dobara says when the insurer is right.", "file": "letter_exclusion"},
]


def sample(key: str) -> dict | None:
    return next((s for s in SAMPLES if s["key"] == key), None)


def letter_bytes(name: str) -> bytes:
    return (FOLDER / f"{name}.txt").read_bytes()


def pdf_path(name: str) -> Path:
    return FOLDER / f"{name}.pdf"


@lru_cache(maxsize=1)
def sample_policy():
    """Read once. All four samples share a policy, so later runs skip the embedding step."""
    return read_policy(pdf_path("policy").read_bytes())
