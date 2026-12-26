"""Answer questions about the policy and the rules, or say that they do not cover it."""

from __future__ import annotations

import logging
import re

import numpy as np

from app.engine import llm
from app.engine.evidence import provisions
from app.engine.verify import verify
from app.ml.embedder import get_embedder
from app.ml.retrieval import Index
from app.schemas import Answer, Clause, Evidence, Facts, Paragraph

log = logging.getLogger(__name__)

# BGE models expect this prefix on short questions, not on passages.
QUERY = "Represent this sentence for searching relevant passages: "
# Chosen on the questions in ml/data/questions_dev.tsv.
MIN_COSINE = 0.60
# People ask in everyday words; policies answer in their own.
EVERYDAY = [
    (r"\b(root canal|tooth|teeth|dentist)\b", "dental treatment"),
    (r"\b(pregnan\w*|(?:normal|baby) delivery|childbirth|c-section)\b", "maternity childbirth"),
    (r"\b(?:move|switch|shift|transfer)\b.*\b(?:company|insurer|insurance)\b", "portability port the policy to other insurers"),
    (r"\b(sugar|bp|blood pressure)\b", "pre-existing disease"),
]
_rules: Index | None = None


def _rule_index() -> tuple[Index, list[Evidence]]:
    global _rules
    items = list(provisions().values())
    if _rules is None:
        _rules = Index([e.text for e in items])
    return _rules, items


def search(question: str, clauses: list[Clause], index: Index | None, k: int = 5) -> list[tuple[Evidence, float]]:
    question += "".join(f" ({term})" for pattern, term in EVERYDAY if re.search(pattern, question, re.IGNORECASE))
    vector = get_embedder().encode([QUERY + question])[0]
    found: list[tuple[Evidence, float]] = []
    if index and clauses:
        scores, overlap = index.dense(vector), index.overlap(question)
        for i in np.argsort(-(scores + 0.15 * overlap))[:k]:
            c = clauses[i]
            found.append((Evidence(
                id=f"P{c.ref}", source="policy", label=f"Policy clause {c.ref}, {c.title}", text=c.text,
                clause_ref=c.ref, page=c.page), float(scores[i] + 0.15 * overlap[i])))
    rules, items = _rule_index()
    scores, overlap = rules.dense(vector), rules.overlap(question)
    for i in np.argsort(-(scores + 0.15 * overlap))[:3]:
        found.append((items[i], float(scores[i] + 0.15 * overlap[i])))
    return sorted(found, key=lambda x: -x[1])[:k]


def ask(question: str, clauses: list[Clause], index: Index | None, facts: Facts) -> Answer:
    hits = search(question, clauses, index)
    best = hits[0][1] if hits else 0.0
    if best < MIN_COSINE:
        return Answer(
            answered=False, method="abstain", confidence=round(best, 3),
            text="Nothing in your policy or in the rules we hold answers that. Try naming the treatment, the charge or "
                 "the condition you are asking about." if clauses else
                 "The rules we hold do not answer that. Add your policy document and ask again.")
    evidence = [e for e, _ in hits]
    if llm.available():
        try:
            out = llm.answer(question, evidence)
            cites = [c for c in out.cites if any(e.id == c for e in evidence)]
            check = verify([Paragraph(text=out.text, cites=cites)], evidence, facts, question)[0]
            if out.answered and cites and check.ok:
                return Answer(answered=True, text=out.text, method="claude", confidence=round(best, 3),
                              evidence=[e for e in evidence if e.id in cites])
            if not out.answered:
                return Answer(answered=False, text=out.text, method="abstain", confidence=round(best, 3))
        except llm.LLMUnavailable as exc:
            log.warning("Answering by extraction: %s", exc)
    top = evidence[0]
    return Answer(answered=True, text=_best_sentences(question, top.text), evidence=evidence[:2], method="extract",
                  confidence=round(best, 3))


def _best_sentences(question: str, text: str, limit: int = 2) -> str:
    sentences = [s for s in re.split(r"(?<=[a-z)\d][.;])\s+(?=[A-Z])", text) if len(s) > 25] or [text]
    if len(sentences) <= limit:
        return " ".join(sentences)
    vectors = get_embedder().encode([QUERY + question, *sentences])
    keep = sorted(np.argsort(-(vectors[1:] @ vectors[0]))[:limit])
    return " ".join(sentences[i] for i in keep)
