"""Test the insurer's reasons against the facts, the policy and the regulations.

These rules are ordinary code, not a model, because dates and limits must be exact and every
conclusion must be traceable. Each finding names the evidence it rests on.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.engine.audit import PolicyMatcher
from app.engine.evidence import EvidenceBook
from app.engine.facts import months_between
from app.ml.retrieval import tokens
from app.schemas import (
    GROUND_LABELS,
    Citation,
    Clause,
    CoverTimeline,
    Facts,
    Finding,
    Ground,
    Reason,
    TimelineMarker,
    Verdict,
)

MORATORIUM_MONTHS = 60
GRACE_DAYS = 30


def day(d) -> str:
    return f"{d.day} {d:%B %Y}"


def rupees(amount: int) -> str:
    s = str(amount)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        s = f"{head},{tail}"
    return f"Rs {s}"


@dataclass
class Context:
    letter: str
    facts: Facts
    reasons: list[Reason]
    citations: list[Citation]
    matcher: PolicyMatcher | None
    book: EvidenceBook = field(default_factory=EvidenceBook)

    @property
    def grounds(self) -> list[Ground]:
        return list(dict.fromkeys(r.ground for r in self.reasons))

    @property
    def months(self) -> int | None:
        f = self.facts
        if f.cover_start and f.admission_date and f.admission_date >= f.cover_start:
            return months_between(f.cover_start, f.admission_date)
        return None

    def quote(self, ground: Ground) -> list[str]:
        return [self.book.letter(r.sentence) for r in self.reasons if r.ground == ground and r.span][:2]

    def clause_for(self, ground: Ground) -> Clause | None:
        if not self.matcher or not self.matcher.clauses:
            return None
        text = " ".join(r.sentence for r in self.reasons if r.ground == ground)
        best = self.matcher.rank(text or GROUND_LABELS[ground], ground, 1)[0]
        return best.clause if self.matcher.is_about(best.clause, ground) else None

    def clause_containing(self, pattern: str) -> Clause | None:
        for clause in self.matcher.clauses if self.matcher else []:
            if re.search(pattern, clause.text, re.IGNORECASE):
                return clause
        return None

    def cover_fact(self) -> str:
        f = self.facts
        return self.book.facts(
            "Length of cover",
            f"Cover began on {day(f.cover_start)}. Admission was on {day(f.admission_date)}. "
            f"That is {self.months} completed months.",
        )


Rule = Callable[[Context], list[Finding]]
_BY_GROUND: dict[Ground, Rule] = {}


def rule(*grounds: Ground):
    def register(fn: Rule) -> Rule:
        for g in grounds:
            _BY_GROUND[g] = fn
        return fn

    return register


def waiting_months(clause: Clause | None) -> int | None:
    """The waiting period stated in a clause, or None if it lists several options."""
    if not clause:
        return None
    found = re.findall(r"(\d{1,2})\s*(?:\([a-z \-]+\)\s*)?(months|years)", clause.text, re.IGNORECASE)
    values = {int(n) * (12 if unit.lower() == "years" else 1) for n, unit in found}
    return values.pop() if len(values) == 1 else None


def _ask_dates(ctx: Context, ground: Ground, why: str) -> list[Finding]:
    f = ctx.facts
    needs = [n for n in ("cover_start", "admission_date") if getattr(f, n) is None]
    return [Finding(
        id=f"ask-dates-{ground}", title="Two dates decide this" if len(needs) == 2 else "One date decides this",
        detail=why, stance="ask", kind="substance", strength="strong", ground=ground,
        needs=needs or ["cover_start", "admission_date"], evidence=ctx.quote(ground),
    )]


@rule(Ground.PED_NONDISCLOSURE)
def nondisclosure(ctx: Context) -> list[Finding]:
    g = Ground.PED_NONDISCLOSURE
    if ctx.months is None:
        return _ask_dates(ctx, g, "After 60 months of continuous cover an insurer can no longer reject a claim "
                                  "for non-disclosure. Count cover you brought from an earlier insurer too.")
    ev = [*ctx.quote(g), ctx.cover_fact(), ctx.book.rule("HC-13")]
    clause = ctx.clause_containing(r"moratorium period\b.*\b(?:contest|look ?back)")
    if clause:
        ev.append(ctx.book.clause(clause))
    if ctx.months >= MORATORIUM_MONTHS:
        fraud = bool(re.search(r"\bfraud", ctx.letter, re.IGNORECASE))
        extra = (
            " The letter mentions fraud, which is the one exception. The insurer must establish it, not just allege it."
            if fraud else " The one exception is established fraud, and the letter does not allege any."
        )
        own = f" Clause {clause.ref} of my own policy says the same." if clause else ""
        return [Finding(
            id="moratorium", title="It is too late to reject this claim for non-disclosure",
            detail=f"You had {ctx.months} months of continuous cover when you were admitted. After "
                   f"{MORATORIUM_MONTHS} months, a claim cannot be contested for non-disclosure.{extra}",
            stance="you", kind="substance", strength="moderate" if fraud else "strong", ground=g, evidence=ev,
            argument=f"The claim has been rejected for alleged non-disclosure. My cover has been continuous since "
                     f"{day(ctx.facts.cover_start)}, which is {ctx.months} completed months before the admission on "
                     f"{day(ctx.facts.admission_date)}. After 60 months of continuous coverage, IRDAI does not permit a "
                     f"health policy or claim to be contested for non-disclosure or misrepresentation, except for "
                     f"established fraud.{own} "
                     + ("No fraud has been established." if fraud else "Your letter does not allege fraud."),
        )]
    return [Finding(
        id="moratorium-short", title="The insurer can still raise non-disclosure",
        detail=f"You had {ctx.months} months of cover. The protection starts at {MORATORIUM_MONTHS} months. If you "
               "moved from another insurer, use the date that earlier cover began: those months count. Otherwise your "
               "case rests on showing that you did disclose the condition, or did not know of it.",
        stance="insurer", kind="substance", strength="moderate", ground=g, evidence=ev,
    )]


@rule(Ground.PED_WAITING, Ground.SPECIFIC_WAITING)
def waiting(ctx: Context) -> list[Finding]:
    out = []
    for g in (Ground.PED_WAITING, Ground.SPECIFIC_WAITING):
        if g in ctx.grounds:
            out += _waiting_for(ctx, g)
    return out


def _waiting_for(ctx: Context, g: Ground) -> list[Finding]:
    clause = ctx.clause_for(g)
    limit = waiting_months(clause)
    from_letter = None
    if limit is None:
        text = " ".join(r.sentence for r in ctx.reasons if r.ground == g)
        if m := re.search(r"(\d{1,2})\s*(months?|years?)", text, re.IGNORECASE):
            from_letter = int(m[1]) * (12 if m[2].lower().startswith("year") else 1)
    limit = limit or from_letter
    if ctx.months is None:
        return _ask_dates(ctx, g, "A waiting period only matters if it was still running when you were admitted.")
    if limit is None:
        return [Finding(
            id=f"wait-unknown-{g}", title="We could not read the length of the waiting period",
            detail=f"You had {ctx.months} months of cover on admission. Compare that with the waiting period in your "
                   "policy schedule. If yours is longer, the reason fails.",
            stance="ask", kind="substance", strength="moderate", ground=g,
            evidence=[*ctx.quote(g), ctx.cover_fact()],
        )]
    ev = [*ctx.quote(g), ctx.cover_fact()] + ([ctx.book.clause(clause)] if clause else [])
    where = f"clause {clause.ref} of the policy" if clause and not from_letter else "your letter"
    out = []
    if ctx.months >= limit:
        out.append(Finding(
            id=f"wait-over-{g}", title="The waiting period was already over",
            detail=f"The waiting period is {limit} months. You had {ctx.months} months of continuous cover on the day "
                   "you were admitted.",
            stance="you", kind="substance", strength="strong", ground=g, evidence=ev,
            argument=f"The waiting period stated in {where} is {limit} months. My cover began on "
                     f"{day(ctx.facts.cover_start)} and the admission was on {day(ctx.facts.admission_date)}, so "
                     f"{ctx.months} months of continuous cover had been completed. The waiting period had ended "
                     "and cannot be a reason to reject this claim.",
        ))
    elif ctx.facts.accident and clause and re.search(r"accident", clause.text, re.IGNORECASE):
        out.append(Finding(
            id=f"wait-accident-{g}", title="The waiting period does not apply to accidents",
            detail=f"Clause {clause.ref} leaves out claims caused by an accident.",
            stance="you", kind="substance", strength="strong", ground=g, evidence=ev,
            argument=f"This treatment arose from an accident. Clause {clause.ref} of the policy states that the "
                     "waiting period does not apply to claims arising due to an accident.",
        ))
    else:
        out.append(Finding(
            id=f"wait-running-{g}", title="The waiting period was still running",
            detail=f"The waiting period is {limit} months and you had {ctx.months}. If you moved from another insurer, "
                   "use the date that earlier cover began, because time already served carries over.",
            stance="insurer", kind="substance", strength="strong", ground=g,
            evidence=[*ev, ctx.book.rule("HC-12")],
        ))
    if g is Ground.PED_WAITING and limit > 36:
        out.append(Finding(
            id="ped-cap", title=f"A {limit}-month wait may be longer than the law allows",
            detail="The 2024 regulations cap this waiting period at 36 months. Whether that covers your policy depends "
                   "on when it was issued or renewed, so ask the insurer to confirm which limit it applied.",
            stance="you", kind="process", strength="moderate", ground=g, evidence=[ctx.book.rule("PR-PED")],
            argument="The regulations in force since April 2024 cap the waiting period for pre-existing diseases at 36 "
                     "months. Please confirm which limit you have applied to this policy, and why.",
        ))
    return out


@rule(Ground.INITIAL_WAITING)
def first_month(ctx: Context) -> list[Finding]:
    g, f = Ground.INITIAL_WAITING, ctx.facts
    if ctx.months is None:
        return _ask_dates(ctx, g, "This reason only applies to illness in the first 30 days after cover first began.")
    days = (f.admission_date - f.cover_start).days
    clause = ctx.clause_for(g)
    ev = [*ctx.quote(g), ctx.cover_fact()] + ([ctx.book.clause(clause)] if clause else [])
    if days > 30 or f.accident:
        why = (f"You were admitted {days} days after cover began." if days > 30
               else "Accidents are covered from the first day.")
        return [Finding(
            id="first-month-over", title="The first-30-days rule does not apply", detail=why, stance="you",
            kind="substance", strength="strong", ground=g, evidence=ev,
            argument=("The 30-day waiting period runs from the first day of cover. "
                      f"Cover began on {day(f.cover_start)} and the admission was on {day(f.admission_date)}, which is "
                      f"after the 30 days had ended." if days > 30 else
                      "This treatment arose from an accident, and the 30-day waiting period does not apply to accidents."),
        )]
    return [Finding(
        id="first-month-running", title="You were admitted within the first 30 days",
        detail=f"Admission was {days} days after cover began. Illness this early is excluded, but accidents are not. "
               "Cover carried over from an earlier policy also removes this wait.",
        stance="insurer", kind="substance", strength="strong", ground=g, evidence=ev,
    )]


@rule(Ground.NOT_NECESSARY)
def necessity(ctx: Context) -> list[Finding]:
    g = Ground.NOT_NECESSARY
    definition = ctx.clause_containing(r"^medically necessary treatment\b")
    ev = [*ctx.quote(g)] + ([ctx.book.clause(definition)] if definition else []) + [ctx.book.rule("HC-17b")]
    test = f" Clause {definition.ref} of the policy sets the test." if definition else ""
    return [Finding(
        id="necessity", title="Ask your doctor to explain why you had to be admitted",
        detail="This is a medical opinion, and your treating doctor's opinion counts. Get a signed note saying why "
               f"home or clinic treatment was not safe, with the readings and treatment that show it.{test}",
        stance="you", kind="substance", strength="moderate", ground=g, evidence=ev,
        argument="The decision that hospitalisation was not required is a medical opinion that differs from that of the "
                 "doctor who examined and treated the patient. I enclose the treating doctor's certificate explaining why "
                 "admission was needed."
                 + (f" Clause {definition.ref} of the policy defines medically necessary treatment, and the treatment "
                    "meets that definition." if definition else "")
                 + " Please share the medical opinion you relied on, with the name and qualification of the doctor who gave it.",
        attach=["Certificate from the treating doctor explaining why admission was needed"],
    )]


@rule(Ground.EXCLUDED_TREATMENT, Ground.UNPROVEN_TREATMENT)
def exclusion(ctx: Context) -> list[Finding]:
    out = []
    for g in (Ground.EXCLUDED_TREATMENT, Ground.UNPROVEN_TREATMENT):
        if g not in ctx.grounds:
            continue
        cited = next((c.clause for c in ctx.citations
                      if c.reason_ground == g and c.clause and c.verdict == "supports"), None)
        clause = cited or ctx.clause_for(g)
        if not clause:
            out.append(Finding(
                id=f"exclusion-unseen-{g}", title="Find the exclusion in your policy",
                detail="An exclusion only counts if your policy contains it. Add your policy document to check.",
                stance="ask", kind="substance", strength="strong", ground=g, needs=["policy"],
                evidence=ctx.quote(g),
            ))
            continue
        ev = [*ctx.quote(g), ctx.book.clause(clause)]
        out.append(Finding(
            id=f"exclusion-{g}", title="Your policy does exclude this treatment",
            detail=f"Clause {clause.ref}, “{clause.title}”, covers the reason given. An exclusion that is clearly "
                   "written into the policy is hard to overturn.",
            stance="insurer", kind="substance", strength="strong", ground=g, evidence=ev,
        ))
        if exception := carve_out(clause):
            out.append(Finding(
                id=f"exception-{g}", title="The exclusion has exceptions. Does one fit?",
                detail=f"Clause {clause.ref} makes an exception: “{exception}”. If that describes the treatment, ask "
                       "your doctor to certify it. That would change this result.",
                stance="ask", kind="substance", strength="moderate", ground=g, evidence=[ctx.book.clause(clause)],
            ))
    return out


def carve_out(clause: Clause) -> str | None:
    m = re.search(r"\b((?:unless|except)\b[^.]{10,260})", clause.text, re.IGNORECASE)
    return m[1].strip(" ,;") if m else None


@rule(Ground.DOCUMENTS_MISSING)
def documents(ctx: Context) -> list[Finding]:
    g = Ground.DOCUMENTS_MISSING
    return [Finding(
        id="documents", title="Collecting hospital papers is the insurer's job",
        detail="Once you report a claim, the insurer or its administrator must collect the documents from the hospital. "
               "It still helps to attach any you already have.",
        stance="you", kind="substance", strength="strong", ground=g,
        evidence=[*ctx.quote(g), ctx.book.rule("HC-17c"), ctx.book.rule("PP-DOC")],
        argument="The claim has been closed because documents were not received. IRDAI requires the insurer or its third "
                 "party administrator to collect the required documents from the hospital once a claim is intimated, and "
                 "the policyholder is not required to submit them. Missing papers are therefore not a valid reason to "
                 "close this claim. Please obtain them from the hospital and decide the claim on its merits.",
    )]


@rule(Ground.LATE_INTIMATION)
def late(ctx: Context) -> list[Finding]:
    g = Ground.LATE_INTIMATION
    clause = ctx.clause_for(g)
    if clause and not re.search(r"\bmay accept\b|beyond (?:the )?control|condon", clause.text, re.IGNORECASE):
        clause = None
    ev = [*ctx.quote(g), ctx.book.rule("PP-DOC")] + ([ctx.book.clause(clause)] if clause else [])
    return [Finding(
        id="late", title="Late notice alone should not end a claim",
        detail="IRDAI is reported to bar rejection only because of delayed intimation. Explain the reason for the delay "
               "in a line or two, for example that the admission was an emergency."
               + (f" Clause {clause.ref} also lets the insurer accept late notice." if clause else ""),
        stance="you", kind="substance", strength="moderate", ground=g, evidence=ev,
        argument="As to the timing of the intimation, a claim should not be rejected only because it was intimated late. "
                 "The hospitalisation can be verified from the hospital's own records."
                 + (f" Clause {clause.ref} of the policy itself allows notice to be accepted after the stated period."
                    if clause else ""),
    )]


@rule(Ground.POLICY_LAPSED)
def lapsed(ctx: Context) -> list[Finding]:
    g, f = Ground.POLICY_LAPSED, ctx.facts
    if not (f.premium_due_date and f.premium_paid_date):
        return [Finding(
            id="lapse-dates", title="When was the premium due, and when was it paid?",
            detail="If you paid within 30 days of the due date, your continuity is protected. The dates decide it.",
            stance="ask", kind="substance", strength="strong", ground=g,
            needs=[n for n in ("premium_due_date", "premium_paid_date") if getattr(f, n) is None],
            evidence=[*ctx.quote(g), ctx.book.rule("HC-8")],
        )]
    gap = (f.premium_paid_date - f.premium_due_date).days
    fact = ctx.book.facts("Premium payment", f"Premium due on {day(f.premium_due_date)}, paid on "
                                             f"{day(f.premium_paid_date)}. That is {gap} days after the due date.")
    ev = [*ctx.quote(g), fact, ctx.book.rule("HC-8")]
    in_gap = f.admission_date and f.premium_due_date <= f.admission_date < f.premium_paid_date
    if gap > GRACE_DAYS:
        return [Finding(
            id="lapse-late", title="The premium was paid after the grace period",
            detail=f"You paid {gap} days after the due date. The grace period is {GRACE_DAYS} days.",
            stance="insurer", kind="substance", strength="strong", ground=g, evidence=ev)]
    if in_gap:
        return [Finding(
            id="lapse-gap", title="You were admitted between the due date and payment",
            detail="Cover continues through this gap only if you pay your premium in instalments. If you do, say so in "
                   "your appeal. If you pay once a year, the insurer has a point.",
            stance="ask", kind="substance", strength="strong", ground=g, evidence=[*ev, ctx.book.rule("HC-9")])]
    return [Finding(
        id="lapse-protected", title="You renewed in time, so there was no break",
        detail=f"You paid {gap} days after the due date, inside the {GRACE_DAYS}-day grace period. Your continuity is protected.",
        stance="you", kind="substance", strength="strong", ground=g, evidence=ev,
        argument=f"The renewal premium was due on {day(f.premium_due_date)} and was paid on {day(f.premium_paid_date)}, "
                 f"{gap} days later. This is within the 30-day grace period allowed by IRDAI, so all continuity benefits "
                 "are protected and there was no break in cover.",
        attach=["Premium receipt showing the payment date"],
    )]


@rule(Ground.DEDUCTION)
def deduction(ctx: Context) -> list[Finding]:
    g, f = Ground.DEDUCTION, ctx.facts
    ev = [*ctx.quote(g), ctx.book.rule("HC-17b")]
    clause = ctx.clause_containing(r"proportion[^.]*\.[^.]*does not apply")
    proportional = re.search(r"proportion|same ratio|pro[- ]?rata", ctx.letter, re.IGNORECASE)
    amount = ""
    if f.claimed_amount and f.approved_amount is not None and f.claimed_amount > f.approved_amount:
        cut = f.claimed_amount - f.approved_amount
        ev.append(ctx.book.facts("Amount in dispute", f"Claimed {rupees(f.claimed_amount)}, approved "
                                 f"{rupees(f.approved_amount)}, so {rupees(cut)} was cut."))
        amount = f" of {rupees(cut)}"
    out = [Finding(
        id="deduction", title="Ask for the deduction line by line",
        detail=f"For any amount it cuts, the insurer must name the exact policy term. Ask which clause supports each deduction{amount}.",
        stance="you", kind="substance", strength="moderate", ground=g, evidence=ev,
        argument=f"I do not accept the deduction{amount}. When a claim is partly disallowed, IRDAI requires the insurer to "
                 "give full details with reference to the specific terms of the policy. Please send a line-by-line "
                 "statement showing each amount cut and the clause that permits it, and release every amount that no "
                 "clause supports.",
    )]
    if clause and proportional:
        out.append(Finding(
            id="deduction-carveout", title="Some items cannot be cut in proportion to room rent",
            detail=f"Clause {clause.ref} protects certain costs from the proportionate cut. Check whether any were reduced.",
            stance="you", kind="substance", strength="strong", ground=g,
            evidence=[*ctx.quote(g), ctx.book.clause(clause)],
            argument=f"Clause {clause.ref} of the policy states that the proportionate reduction does not apply to certain "
                     "costs, including medicines, implants and diagnostics. Any such amounts that were reduced should be "
                     "restored.",
        ))
    return out


@rule(Ground.FACILITY)
def facility(ctx: Context) -> list[Finding]:
    g = Ground.FACILITY
    sentences = " ".join(r.sentence for r in ctx.reasons if r.ground == g)
    if re.search(r"\b24\b|hours|same (?:day|evening)|day ?care|duration", sentences, re.IGNORECASE):
        clause = ctx.clause_containing(r"covers all day care|day care (?:treatment|procedures?)[^.]*(?:covered|covers)")
        if clause:
            # Compare only with the procedures the clause names, not its boilerplate.
            named = set(tokens(" ".join(re.findall(r"includ\w*\b([^.]*)", clause.text))))
            shared = named & set(tokens(ctx.facts.diagnosis or "")) - set(tokens("surgery treatment procedure"))
            ev = [*ctx.quote(g), ctx.book.clause(clause)]
            if shared:
                return [Finding(
                    id="daycare", title="This is a day care procedure, so 24 hours is not needed",
                    detail=f"Clause {clause.ref} covers it even when the stay is shorter than 24 hours.",
                    stance="you", kind="substance", strength="strong", ground=g, evidence=ev,
                    argument=f"The length of stay is not a valid objection. Clause {clause.ref} of the policy covers day "
                             "care procedures, and names this one, even when the stay is shorter than 24 hours.",
                )]
            return [Finding(
                id="daycare-check", title="Was this a day care procedure?",
                detail=f"Clause {clause.ref} covers day care treatment without a 24-hour stay. Ask the hospital to "
                       "confirm in writing that yours was one.",
                stance="you", kind="substance", strength="moderate", ground=g, evidence=ev,
                argument=f"The length of stay is not a complete answer. Clause {clause.ref} of the policy covers day care "
                         "treatment even when the stay is shorter than 24 hours. Please assess the claim under that clause.",
            )]
    clause = ctx.clause_for(g)
    return [Finding(
        id="facility", title="Ask the hospital for its registration details",
        detail="Whether it counts as a hospital turns on registration, beds and staffing. A copy of the registration "
               "certificate usually settles it." + (f" Compare with clause {clause.ref}." if clause else ""),
        stance="you", kind="substance", strength="moderate", ground=g,
        evidence=[*ctx.quote(g)] + ([ctx.book.clause(clause)] if clause else []),
        argument="I enclose the hospital's registration details, including its bed strength and staffing. Please state "
                 "exactly which requirement of the policy definition you consider unmet, and the basis for that view.",
        attach=["Hospital registration certificate, with number of beds"],
    )]


def _process_findings(ctx: Context) -> list[Finding]:
    out = []
    for c in ctx.citations:
        if c.verdict == "mismatch":
            ev = [ctx.book.letter(c.reason_sentence)] if c.reason_sentence else []
            ev += [ctx.book.clause(x) for x in (c.clause, c.better_clause) if x]
            ev.append(ctx.book.rule("HC-17b"))
            what = f"clause {c.clause.ref}, which is about “{c.clause.title}”" if c.clause else c.raw
            out.append(Finding(
                id=f"mismatch-{c.ref}", title="The letter cites the wrong clause", detail=c.explanation,
                stance="you", kind="process", strength="strong", ground=c.reason_ground, evidence=ev,
                argument=f"Your letter relies on {what}. That clause does not deal with the reason you have given. IRDAI "
                         "requires a rejection to refer to the specific policy terms that apply, and this one does not.",
            ))
        elif c.verdict == "not_found":
            out.append(Finding(
                id=f"missing-{c.ref}", title=f"We could not find clause {c.ref} in your policy",
                detail=c.explanation, stance="ask", kind="process", strength="moderate", ground=c.reason_ground,
                evidence=[ctx.book.rule("HC-17b")],
                argument=f"Your letter relies on clause {c.ref}. I could not find that clause in my copy of the policy. "
                         "Please send me the full text of the clause and the page on which it appears.",
            ))
    if ctx.reasons and not ctx.citations:
        out.append(Finding(
            id="no-clause", title="The letter does not name any policy clause",
            detail="A rejection must refer to the specific policy terms it relies on. This one does not.",
            stance="you", kind="process", strength="strong", evidence=[ctx.book.rule("HC-17b")],
            argument="Your letter does not name any clause of the policy. IRDAI requires a rejection to give full details "
                     "with reference to the specific terms and conditions of the policy document.",
        ))
    partial = ctx.grounds == [Ground.DEDUCTION]
    committee = re.search(r"claims? review committee|product management committee|\b(?:CRC|PMC)\b", ctx.letter, re.IGNORECASE)
    if ctx.reasons and not committee and not partial:
        out.append(Finding(
            id="committee", title="No sign that a review committee approved this",
            detail="Every rejection needs approval from the insurer's Claims Review Committee or Product Management "
                   "Committee. The letter does not mention it, so ask for proof.",
            stance="you", kind="process", strength="moderate", evidence=[ctx.book.rule("HC-17a")],
            argument="IRDAI does not allow a claim to be repudiated without the approval of the Product Management Committee "
                     "or its Claims Review Committee. Your letter does not mention any such approval. Please send me the "
                     "date of the approval and a copy of the committee's decision.",
        ))
    return out


def run_rules(ctx: Context) -> list[Finding]:
    findings: list[Finding] = []
    done: set[Rule] = set()
    for ground in ctx.grounds:
        fn = _BY_GROUND[ground]
        if fn not in done:
            done.add(fn)
            findings += fn(ctx)
    findings += _process_findings(ctx)
    order = {("substance", "strong"): 0, ("substance", "moderate"): 1, ("process", "strong"): 2, ("process", "moderate"): 3}
    return sorted(findings, key=lambda f: order[(f.kind, f.strength)])


def judge(ctx: Context, findings: list[Finding]) -> Verdict:
    """Every reason in the letter has to be answered. One that stands is enough to lose."""
    if not ctx.reasons:
        return Verdict(level="incomplete", headline="We could not find a reason in this letter",
                       summary="Choose the reason the insurer gave and we will check it.")
    state: dict[Ground, str] = {}
    for g in ctx.grounds:
        mine = [f for f in findings if f.ground == g and f.kind == "substance"]
        if any(f.stance == "you" and f.strength == "strong" for f in mine):
            state[g] = "strong"
        elif any(f.stance == "insurer" for f in mine):
            state[g] = "lost"
        elif any(f.stance == "ask" for f in mine):
            state[g] = "ask"
        else:
            state[g] = "arguable"
    lost = [GROUND_LABELS[g].lower() for g, s in state.items() if s == "lost"]
    process = any(f.kind == "process" and f.stance == "you" for f in findings)
    if lost:
        tail = (" There are still faults in how the claim was rejected, and you can ask the insurer to answer them."
                if process else "")
        return Verdict(level="weak", headline="On these facts, the insurer looks right",
                       summary=f"This reason holds up against your policy: {', '.join(lost)}.{tail}")
    if "ask" in state.values():
        return Verdict(level="incomplete", headline="One more detail decides this",
                       summary="Answer the question below and the result will update.")
    if all(s == "strong" for s in state.values()):
        return Verdict(level="strong", headline="You have strong grounds to appeal",
                       summary="Every reason in the letter is answered by your policy or by IRDAI's rules.")
    return Verdict(level="arguable", headline="This is worth contesting",
                   summary="There are good arguments on your side. Some depend on supporting papers from your doctor or hospital.")


def build_timeline(ctx: Context) -> CoverTimeline | None:
    if ctx.months is None:
        return None
    markers = []
    relevant = {Ground.PED_NONDISCLOSURE, Ground.PED_WAITING, Ground.SPECIFIC_WAITING, Ground.INITIAL_WAITING}
    if not relevant & set(ctx.grounds):
        return None
    for g, label in ((Ground.SPECIFIC_WAITING, "Listed diseases"), (Ground.PED_WAITING, "Pre-existing diseases")):
        if g in ctx.grounds and (limit := waiting_months(ctx.clause_for(g))):
            markers.append(TimelineMarker(label=label, months=limit, passed=ctx.months >= limit, source="policy"))
    markers.append(TimelineMarker(label="Non-disclosure can no longer be raised", months=MORATORIUM_MONTHS,
                                  passed=ctx.months >= MORATORIUM_MONTHS, source="rule"))
    return CoverTimeline(start=ctx.facts.cover_start, event=ctx.facts.admission_date, months=ctx.months, markers=markers)
