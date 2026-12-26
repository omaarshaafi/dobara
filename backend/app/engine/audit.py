"""Check every clause the insurer cites against the policy the customer actually holds."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from app.engine.facts import split_sentences
from app.ingest.clauses import STANDARD_CODES, find_clause, norm_ref
from app.ml.embedder import get_embedder
from app.ml.grounds import get_classifier, spell_out
from app.ml.retrieval import Index
from app.schemas import GROUND_LABELS, Citation, Clause, Ground, Reason, Span

# Chosen on ml/data/dev.tsv; see ml/evaluate.py. A wrong accusation is worse than a missed one,
# so "mismatch" needs a wide gap and everything in between is reported as unclear.
GROUND_WEIGHT = 0.3
SUPPORT_GAP = 0.10
MISMATCH_GAP = 0.20
REASON_MIN = 0.40
REASON_SURE = 0.60

CITE = re.compile(
    r"(?:clauses?|sections?|conditions?|exclusions?|para(?:graph)?s?|articles?)\s*"
    r"(?:no\.?|number|nos\.?)?\s*[:.]?\s*(?P<ref>[A-Z]?\.?\d{1,2}(?:\.\d{1,2}){0,3})(?![\d/])"
    r"|(?P<code>\bexcl\.?\s*[-:]?\s*\d{1,2}\b)",
    re.IGNORECASE,
)
FIELD = re.compile(r"^(?:[A-Z][A-Za-z/.() ]{1,34}:|To:|Dear\b|Subject\b)")


def find_reasons(letter: str) -> list[Reason]:
    sentences = [
        (s, span) for s, span in split_sentences(letter) if len(s) > 12 and not FIELD.match(s)
    ]
    reasons = []
    for (sentence, span), p in zip(
        sentences, get_classifier().predict([s for s, _ in sentences]), strict=True
    ):
        if p.ground and p.confidence >= REASON_MIN:
            reasons.append(
                Reason(
                    ground=p.ground,
                    label=GROUND_LABELS[p.ground],
                    sentence=sentence,
                    span=span,
                    confidence=round(p.confidence, 3),
                    needs_review=p.confidence < REASON_SURE,
                )
            )
    # A weak guess is dropped when the same letter states another reason clearly.
    if any(not r.needs_review for r in reasons):
        sure = {r.ground for r in reasons if not r.needs_review}
        reasons = [r for r in reasons if not r.needs_review or r.ground in sure]
    return reasons


@dataclass
class Match:
    clause: Clause
    score: float


class PolicyMatcher:
    """Ranks clauses for a reason by meaning plus what each clause is for."""

    def __init__(self, clauses: list[Clause], index: Index) -> None:
        self.clauses = clauses
        self.index = index
        classifier = get_classifier()
        self._classes = classifier.classes
        self._affinity = np.zeros((len(clauses), len(self._classes)))
        if clauses:
            for owner, p in zip(index.owner, classifier.predict_vectors(index.vectors), strict=True):
                row = [p.probs[c] for c in self._classes]
                self._affinity[owner] = np.maximum(self._affinity[owner], row)
        for i, clause in enumerate(clauses):
            for code in clause.codes:
                if code in STANDARD_CODES:
                    self._affinity[i] = 0
                    self._affinity[i][self._classes.index(STANDARD_CODES[code][1].value)] = 1

    def scores(self, text: str, ground: Ground) -> np.ndarray:
        vector = get_embedder().encode([spell_out(text)])[0]
        return self.index.dense(vector) + GROUND_WEIGHT * self._affinity[
            :, self._classes.index(ground.value)
        ]

    def rank(self, text: str, ground: Ground, k: int = 3) -> list[Match]:
        if not self.clauses:
            return []
        scores = self.scores(text, ground)
        return [Match(self.clauses[i], float(scores[i])) for i in np.argsort(-scores)[:k]]

    def is_about(self, clause: Clause, ground: Ground) -> bool:
        i = self.clauses.index(clause)
        return self._affinity[i][self._classes.index(ground.value)] >= 0.5


def audit_citations(
    letter: str, reasons: list[Reason], matcher: PolicyMatcher | None
) -> list[Citation]:
    out: list[Citation] = []
    seen: set[str] = set()
    for m in CITE.finditer(letter):
        ref = norm_ref(m["ref"] or m["code"])
        if not ref or ref in seen:
            continue
        seen.add(ref)
        reason = _reason_for(m.start(), m.end(), reasons)
        base = Citation(
            raw=" ".join(m.group().split()),
            ref=ref,
            span=Span(start=m.start(), end=m.end()),
            verdict="no_policy",
            explanation="Add your policy document to check this clause.",
            reason_ground=reason.ground if reason else None,
            reason_sentence=reason.sentence if reason else None,
        )
        if matcher is None or not matcher.clauses:
            out.append(_check_code_only(base))
            continue
        clause = find_clause(matcher.clauses, ref)
        if clause and any(c.clause and c.clause.ref == clause.ref for c in out):
            continue  # "clause 5.4 (Code Excl08)" names one clause twice
        out.append(_judge(base, clause, reasons, matcher))
    return out


def _reason_for(start: int, end: int, reasons: list[Reason]) -> Reason | None:
    """The reason in the same sentence, or else the closest one stated before the citation."""
    for r in reasons:
        if r.span and r.span.start <= start and end <= r.span.end:
            return r
    before = [r for r in reasons if r.span and r.span.end <= start]
    if before:
        return max(before, key=lambda r: r.span.end)
    return min(reasons, key=lambda r: r.span.start if r.span else 0, default=None)


def _check_code_only(base: Citation) -> Citation:
    """Standard exclusion codes mean the same in every policy, so they need no upload."""
    known = STANDARD_CODES.get(base.ref)
    if not known or not base.reason_ground:
        return base
    title, ground = known
    if ground == base.reason_ground:
        return base.model_copy(update={
            "verdict": "supports",
            "explanation": f"{base.raw} is the standard code for “{title}”, which fits the reason given.",
        })
    return base.model_copy(update={
        "verdict": "mismatch",
        "explanation": f"{base.raw} is the standard code for “{title}”. The letter gives a different "
        f"reason: {GROUND_LABELS[base.reason_ground].lower()}.",
    })


def _judge(
    base: Citation, clause: Clause | None, reasons: list[Reason], matcher: PolicyMatcher
) -> Citation:
    if clause is None:
        return base.model_copy(update={
            "verdict": "not_found",
            "explanation": f"There is no clause {base.ref} in the policy document you added. Check that "
            "it is the same policy and the full wording.",
        })
    base = base.model_copy(update={"clause": clause})
    if base.reason_ground is None:
        return base.model_copy(update={
            "verdict": "unclear",
            "explanation": "The letter does not say how this clause applies to your claim.",
        })
    query = " ".join(r.sentence for r in reasons if r.ground == base.reason_ground)
    scores = matcher.scores(query, base.reason_ground)
    cited = matcher.clauses.index(clause)
    best = int(scores.argmax())
    gap = float(scores[best] - scores[cited])
    base = base.model_copy(update={
        "support_score": round(float(scores[cited]), 3),
        "better_score": round(float(scores[best]), 3),
    })
    reason = GROUND_LABELS[base.reason_ground].lower()
    if gap <= SUPPORT_GAP or matcher.is_about(clause, base.reason_ground):
        return base.model_copy(update={
            "verdict": "supports",
            "explanation": f"Clause {clause.ref} does deal with the reason given ({reason}).",
        })
    better = matcher.clauses[best]
    if gap >= MISMATCH_GAP:
        return base.model_copy(update={
            "verdict": "mismatch",
            "better_clause": better,
            "explanation": f"The letter relies on clause {clause.ref}, but that clause is “{clause.title}”. "
            f"The reason given ({reason}) is dealt with in clause {better.ref}, “{better.title}”.",
        })
    return base.model_copy(update={
        "verdict": "unclear",
        "better_clause": better,
        "explanation": f"Clause {clause.ref} may not be the right one for the reason given. "
        f"Compare it with clause {better.ref}.",
    })
