"""Where the appeal goes next, and by when."""

from __future__ import annotations

import calendar
from datetime import date

from app.engine.evidence import EvidenceBook
from app.engine.rules import rupees
from app.schemas import Facts, RouteStep

OMBUDSMAN_CAP = 50_00_000


def add_months(d: date, months: int) -> date:
    year, month = divmod(d.year * 12 + d.month - 1 + months, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def build_route(facts: Facts, book: EvidenceBook, today: date) -> list[RouteStep]:
    sent, reply = facts.complaint_date, facts.complaint_reply_date
    disputed = (facts.claimed_amount or 0) - (facts.approved_amount or 0)

    steps = [RouteStep(
        title="Send this appeal to the insurer's grievance officer",
        detail="Send it by email so you have proof of the date. The Ombudsman will only look at your case after you "
               "have written to the insurer.",
        state="done" if sent else "now", evidence=[book.rule("OR-14-3a")], due=None)]

    answer_by = add_months(sent, 1) if sent else None
    waited = bool(answer_by and today > answer_by)
    if reply:
        state = "done"
    elif not sent:
        state = "later"
    else:
        state = "done" if waited else "now"
    steps.append(RouteStep(
        title="Give the insurer one month to reply",
        detail="You can also log the complaint on IRDAI's Bima Bharosa portal, which forwards it to the insurer. "
               "The reply must include the Ombudsman's contact details.",
        state=state, due=answer_by, evidence=[book.rule("HC-19")], link="https://bimabharosa.irdai.gov.in/"))

    opens = reply or answer_by
    closes = add_months(opens, 12) if opens else None
    if not opens:
        state = "later"
    elif today > closes:
        state = "closed"
    else:
        state = "now" if (reply or waited) else "later"
    detail = ("If the insurer says no, or a month passes without a reply, complain to the Insurance Ombudsman. "
              "It is free and you do not need a lawyer. Do not file in a consumer court first: the Ombudsman cannot "
              "take a case that is already there.")
    ev = [book.rule("OR-14-3b"), book.rule("OR-14-5"), book.rule("OR-17-3")]
    if disputed > OMBUDSMAN_CAP:
        detail += (f" You are disputing {rupees(disputed)}. The Ombudsman cannot award more than Rs 50 lakh, so take "
                   "legal advice about a consumer court instead.")
    if state == "closed":
        detail += " One year has passed, but the Ombudsman can excuse a delay if you explain it."
        ev.append(book.rule("OR-14-4"))
    steps.append(RouteStep(title="Go to the Insurance Ombudsman", detail=detail, state=state, opens=opens, due=closes,
                           evidence=ev, link="https://www.cioins.co.in/"))
    steps.append(RouteStep(
        title="The Ombudsman decides, and the insurer must follow",
        detail="An award is due within three months of the Ombudsman receiving everything needed. The insurer then has "
               "30 days to comply, or it owes you Rs 5,000 for each day of delay.",
        state="later", evidence=[book.rule("OR-17-4"), book.rule("OR-17-8"), book.rule("HC-20")]))
    return steps
