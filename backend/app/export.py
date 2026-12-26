from __future__ import annotations

import io

from docx import Document
from docx.shared import Pt

from app.engine.rules import day
from app.schemas import Case


def appeal_docx(case: Case, today) -> bytes:
    """A letter ready to sign, with a numbered list of what it relies on."""
    draft, facts = case.analysis.draft, case.facts
    evidence = {e.id: e for e in case.analysis.evidence}
    order = list(dict.fromkeys(c for p in draft.paragraphs for c in p.cites if evidence[c].source != "facts"))
    number = {c: i + 1 for i, c in enumerate(order)}

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)
    style.paragraph_format.space_after = Pt(8)

    doc.add_paragraph(day(today))
    doc.add_paragraph(f"To\nThe Grievance Redressal Officer\n{facts.insurer or '[Name of the insurer]'}")
    doc.add_paragraph().add_run(f"Subject: {draft.subject}").bold = True
    doc.add_paragraph("Dear Sir or Madam,")
    for p in draft.paragraphs:
        refs = sorted(number[c] for c in p.cites if c in number)
        doc.add_paragraph(p.text + (f" [{', '.join(map(str, refs))}]" if refs else ""))
    doc.add_paragraph("Yours faithfully,\n\n\n[Your name and signature]\n[Phone and email]")
    if draft.attach:
        doc.add_paragraph().add_run("Enclosed").bold = True
        for item in draft.attach:
            doc.add_paragraph(item, style="List Bullet")
    if order:
        doc.add_paragraph().add_run("References").bold = True
        for c in order:
            e = evidence[c]
            page = f", page {e.page}" if e.page else ""
            text = f"[{number[c]}] {e.label}{page}."
            if e.source == "letter":
                text += f" “{e.text}”"
            doc.add_paragraph(text)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
