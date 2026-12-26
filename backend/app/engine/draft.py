"""Write the appeal. The rules always produce a complete letter; Claude may improve on it."""

from __future__ import annotations

import logging

from app.engine import llm
from app.engine.rules import Context, day, rupees
from app.engine.verify import verify
from app.schemas import Draft, Finding, Paragraph, Verdict

log = logging.getLogger(__name__)


def compose(ctx: Context, findings: list[Finding], verdict: Verdict) -> Draft:
    f = ctx.facts
    ref = f" {f.claim_number}" if f.claim_number else ""
    subject = f"Request to reconsider claim{ref}"
    if f.policy_number:
        subject += f", policy {f.policy_number}"

    opening = "I am writing about "
    opening += f"your letter of {day(f.letter_date)} " if f.letter_date else "your recent letter "
    opening += f"on claim{ref}"
    if f.admission_date:
        opening += f", for the hospitalisation that began on {day(f.admission_date)}"
        if f.hospital:
            opening += f" at {f.hospital}"
    if f.claimed_amount:
        opening += f". The amount claimed is {rupees(f.claimed_amount)}"
    opening += "."
    weak = verdict.level == "weak"
    opening += (" I ask you to review this decision and answer the points below."
                if weak else " I do not accept the decision and ask you to review it for the reasons below.")

    paragraphs = [Paragraph(text=opening)]
    attach: list[str] = []
    for finding in findings:
        if finding.argument and finding.stance in {"you", "ask"}:
            paragraphs.append(Paragraph(text=finding.argument, cites=finding.evidence))
            attach += finding.attach

    r = ctx.book.rule
    ask = ("Please review the claim, and if you still decide to reject it, send me the full reasons, the policy terms relied on "
           "and the medical opinion you considered." if weak
           else "Please withdraw the rejection and settle the claim. If you do not agree, send me a reply that answers "
                "each point above and names the policy terms you rely on.")
    paragraphs.append(Paragraph(text=ask))
    paragraphs.append(Paragraph(
        text="If I do not receive a satisfactory reply within one month, I may take this matter to the Insurance "
             "Ombudsman. Please include the Ombudsman's contact details in your reply.",
        cites=[r("OR-14-3a"), r("HC-19")]))
    draft = Draft(subject=subject, paragraphs=paragraphs, attach=list(dict.fromkeys(["Copy of the rejection letter", *attach])))
    draft.checks = verify(draft.paragraphs, ctx.book.items, f, subject)
    return draft


def write(ctx: Context, findings: list[Finding], verdict: Verdict, use_llm: bool) -> Draft:
    base = compose(ctx, findings, verdict)
    if not use_llm or not llm.available():
        return base
    try:
        paragraphs = llm.improve_draft(base, ctx.book.items, findings)
    except llm.LLMUnavailable as exc:
        log.warning("Draft stays rule-written: %s", exc)
        return base
    checks = verify(paragraphs, ctx.book.items, ctx.facts, base.subject)
    if not paragraphs or not all(c.ok for c in checks):
        log.warning("Rejected the model's draft: %s", [c.problem for c in checks if not c.ok])
        return base
    return base.model_copy(update={"paragraphs": paragraphs, "checks": checks, "written_by": "claude"})
