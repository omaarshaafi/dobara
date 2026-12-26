"""The whole journey from two files to an appeal, one stage at a time."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

import numpy as np

from app.engine import llm
from app.engine.audit import PolicyMatcher, audit_citations, find_reasons
from app.engine.draft import write
from app.engine.facts import extract_facts
from app.engine.route import build_route
from app.engine.rules import Context, build_timeline, judge, run_rules
from app.ingest.clauses import split_clauses
from app.ingest.reader import (
    Page,
    ScannedDocument,
    UnreadableDocument,
    normalise,
    read_pages,
    sniff,
)
from app.ml.retrieval import Index
from app.schemas import GROUND_LABELS, Analysis, Case, Clause, Facts, FactSource, Reason, Span

log = logging.getLogger(__name__)
Progress = Callable[[str], None]


def load_text(data: bytes, what: str) -> tuple[list[Page], bool]:
    """Pages of text, and whether Claude had to read a scan."""
    try:
        return read_pages(data), False
    except ScannedDocument as exc:
        if not llm.available():
            raise UnreadableDocument(
                f"The {what} is a scan or a photo, and reading those is not switched on here. "
                f"Paste the text instead, or upload a PDF you can select text in.") from exc
        try:
            return [Page(1, normalise(llm.transcribe(data, sniff(data))))], True
        except llm.LLMUnavailable as why:
            raise UnreadableDocument(
                f"We could not read the {what}. Try a sharper photo, or paste the text.") from why


def locate(quote: str, text: str) -> Span | None:
    """Find a quote in the source, forgiving only differences in spacing and case."""
    squashed, positions = [], []
    for i, ch in enumerate(text):
        if not ch.isspace():
            squashed.append(ch.lower())
            positions.append(i)
    needle = "".join(quote.lower().split())
    at = "".join(squashed).find(needle) if len(needle) >= 3 else -1
    return Span(start=positions[at], end=positions[at + len(needle) - 1] + 1) if at >= 0 else None


def read_letter(case: Case) -> list[Reason]:
    """Fill the case's facts and return the reasons. Claude's reading is kept only where its quote is real."""
    facts, sources = extract_facts(case.letter_text)
    reasons = find_reasons(case.letter_text)
    if llm.available():
        try:
            found = llm.extract(case.letter_text)
            case.used_claude = True
            values = facts.model_dump()
            for name in Facts.model_fields:
                item = getattr(found, name, None)
                if item is None or not (span := locate(item.quote, case.letter_text)):
                    continue
                values[name] = getattr(item, "value", None) or getattr(item, "rupees", None)
                sources[name] = FactSource(quote=item.quote, span=span, method="claude")
            facts = Facts(**values)
            known = {r.ground for r in reasons}
            for item in found.reasons:
                span = locate(item.quote, case.letter_text)
                if span and item.ground not in known:
                    reasons.append(Reason(
                        ground=item.ground, label=GROUND_LABELS[item.ground], sentence=item.quote, span=span,
                        confidence=0.5, needs_review=True))
        except (llm.LLMUnavailable, ValueError) as exc:
            log.warning("Reading the letter with local models only: %s", exc)
    case.facts, case.fact_sources = facts, sources
    return reasons


def read_policy(data: bytes) -> tuple[list[Clause], Index, list[str]]:
    pages, _ = load_text(data, "policy document")
    clauses = split_clauses(pages)
    if not clauses:
        raise UnreadableDocument(
            "We could not find any numbered clauses in the policy. Upload the full policy wording, not only the schedule.")
    warnings = []
    if len(clauses) < 10:
        warnings.append(
            f"We found only {len(clauses)} clauses in the policy. If this is just the schedule, add the full policy wording.")
    return clauses, Index([c.text for c in clauses]), warnings


def analyse(case: Case, index: Index | None, today: date | None = None, use_llm: bool = True,
            progress: Progress = lambda _: None) -> None:
    progress("Checking the clauses the insurer cites")
    reasons = case.analysis.reasons if case.analysis else find_reasons(case.letter_text)
    if case.ground_override is not None:
        # Start from the letter again, so a reason switched off and back on regains its quote.
        read = {r.sentence: r for r in [*find_reasons(case.letter_text), *reasons] if r.span}
        reasons = [r.model_copy(update={"needs_review": False}) for r in read.values() if r.ground in case.ground_override]
        have = {r.ground for r in reasons}
        reasons += [Reason(ground=g, label=GROUND_LABELS[g], sentence=GROUND_LABELS[g], confidence=1.0)
                    for g in case.ground_override if g not in have]
    _finish(case, reasons, index, today or date.today(), use_llm, progress)


def analyse_new(case: Case, index: Index | None, today: date | None = None, progress: Progress = lambda _: None) -> None:
    progress("Finding the reasons for rejection")
    reasons = read_letter(case)
    progress("Checking the clauses the insurer cites")
    _finish(case, reasons, index, today or date.today(), True, progress)


def _finish(case: Case, reasons: list[Reason], index: Index | None, today: date, use_llm: bool, progress: Progress) -> None:
    matcher = PolicyMatcher(case.clauses, index) if index and case.clauses else None
    citations = audit_citations(case.letter_text, reasons, matcher)
    ctx = Context(case.letter_text, case.facts, reasons, citations, matcher)
    progress("Testing the reasons against IRDAI's rules")
    findings = run_rules(ctx)
    verdict = judge(ctx, findings)
    route = build_route(case.facts, ctx.book, today)
    progress("Writing your appeal")
    draft = write(ctx, findings, verdict, use_llm)
    case.analysis = Analysis(
        reasons=reasons, citations=citations, findings=findings, evidence=ctx.book.items, verdict=verdict,
        route=route, timeline=build_timeline(ctx), draft=draft)


def pack_vectors(index: Index) -> bytes:
    return index.vectors.astype(np.float16).tobytes()


def unpack_index(clauses: list[Clause], raw: bytes) -> Index:
    vectors = np.frombuffer(raw, dtype=np.float16).reshape(-1, 384).astype(np.float32)
    return Index([c.text for c in clauses], vectors)
