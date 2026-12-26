"""Every shape that crosses a module or network boundary."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Ground(StrEnum):
    PED_NONDISCLOSURE = "ped_nondisclosure"
    PED_WAITING = "ped_waiting"
    SPECIFIC_WAITING = "specific_waiting"
    INITIAL_WAITING = "initial_waiting"
    NOT_NECESSARY = "not_necessary"
    EXCLUDED_TREATMENT = "excluded_treatment"
    UNPROVEN_TREATMENT = "unproven_treatment"
    DOCUMENTS_MISSING = "documents_missing"
    LATE_INTIMATION = "late_intimation"
    POLICY_LAPSED = "policy_lapsed"
    DEDUCTION = "deduction"
    FACILITY = "facility"


GROUND_LABELS: dict[Ground, str] = {
    Ground.PED_NONDISCLOSURE: "Illness not disclosed when buying",
    Ground.PED_WAITING: "Pre-existing disease waiting period",
    Ground.SPECIFIC_WAITING: "Waiting period for a listed disease",
    Ground.INITIAL_WAITING: "First 30 days of the policy",
    Ground.NOT_NECESSARY: "Hospital stay not medically necessary",
    Ground.EXCLUDED_TREATMENT: "Treatment excluded by the policy",
    Ground.UNPROVEN_TREATMENT: "Unproven or experimental treatment",
    Ground.DOCUMENTS_MISSING: "Documents not submitted",
    Ground.LATE_INTIMATION: "Insurer told too late",
    Ground.POLICY_LAPSED: "Policy lapsed or not in force",
    Ground.DEDUCTION: "Amount cut by a limit or deduction",
    Ground.FACILITY: "Hospital or length of stay does not qualify",
}


class Span(BaseModel):
    """Character offsets into the letter text, so the UI can highlight the source."""

    start: int
    end: int


class Clause(BaseModel):
    ref: str
    title: str
    text: str
    page: int
    codes: list[str] = []


class Facts(BaseModel):
    """What the claim is about. Every field can be corrected by the user."""

    insurer: str | None = Field(None, max_length=200)
    claim_number: str | None = Field(None, max_length=80)
    policy_number: str | None = Field(None, max_length=80)
    patient: str | None = Field(None, max_length=120)
    diagnosis: str | None = Field(None, max_length=300)
    hospital: str | None = Field(None, max_length=200)
    cover_start: date | None = None
    admission_date: date | None = None
    letter_date: date | None = None
    claimed_amount: int | None = Field(None, ge=0, le=10**10)
    approved_amount: int | None = Field(None, ge=0, le=10**10)
    accident: bool | None = None
    premium_due_date: date | None = None
    premium_paid_date: date | None = None
    complaint_date: date | None = None
    complaint_reply_date: date | None = None


class FactSource(BaseModel):
    quote: str
    span: Span | None = None
    method: Literal["pattern", "claude", "user"]


class Reason(BaseModel):
    ground: Ground
    label: str
    sentence: str
    span: Span | None = None
    confidence: float
    needs_review: bool = False


class Citation(BaseModel):
    """One clause the insurer relied on, checked against the policy itself."""

    raw: str
    ref: str
    span: Span | None = None
    verdict: Literal["supports", "mismatch", "not_found", "unclear", "no_policy"]
    explanation: str
    reason_ground: Ground | None = None
    reason_sentence: str | None = None
    clause: Clause | None = None
    better_clause: Clause | None = None
    support_score: float | None = None
    better_score: float | None = None


class Evidence(BaseModel):
    id: str
    source: Literal["letter", "policy", "rule", "facts"]
    label: str
    text: str
    url: str | None = None
    checked: Literal["official", "reported"] | None = None
    clause_ref: str | None = None
    page: int | None = None


class Finding(BaseModel):
    id: str
    title: str
    detail: str
    stance: Literal["you", "insurer", "ask"]
    kind: Literal["substance", "process"]
    strength: Literal["strong", "moderate"]
    evidence: list[str] = []
    ground: Ground | None = None
    needs: list[str] = []
    argument: str | None = Field(None, description="First-person paragraph for the appeal letter")
    attach: list[str] = Field([], description="Papers the user should enclose if they use the argument")


class Verdict(BaseModel):
    level: Literal["strong", "arguable", "weak", "incomplete"]
    headline: str
    summary: str


class RouteStep(BaseModel):
    title: str
    detail: str
    state: Literal["done", "now", "later", "closed"]
    opens: date | None = None
    due: date | None = None
    evidence: list[str] = []
    link: str | None = None


class CoverTimeline(BaseModel):
    start: date
    event: date
    months: int
    markers: list[TimelineMarker]


class TimelineMarker(BaseModel):
    label: str
    months: int
    passed: bool
    source: Literal["policy", "rule"]


class Paragraph(BaseModel):
    text: str = Field(max_length=4000)
    cites: list[str] = []


class Check(BaseModel):
    paragraph: int
    ok: bool
    problem: str | None = None


class Draft(BaseModel):
    subject: str
    paragraphs: list[Paragraph]
    checks: list[Check] = []
    attach: list[str] = []
    written_by: Literal["rules", "claude", "user"] = "rules"


class Analysis(BaseModel):
    reasons: list[Reason]
    citations: list[Citation]
    findings: list[Finding]
    evidence: list[Evidence]
    verdict: Verdict
    route: list[RouteStep]
    timeline: CoverTimeline | None
    draft: Draft


class Case(BaseModel):
    id: str
    title: str
    status: Literal["processing", "ready", "failed"]
    stage: str = "Reading the letter"
    error: str | None = None
    created_at: str
    expires_at: str
    sample: str | None = None
    letter_text: str = ""
    letter_name: str = ""
    policy_name: str | None = None
    clauses: list[Clause] = []
    facts: Facts = Facts()
    fact_sources: dict[str, FactSource] = {}
    ground_override: list[Ground] | None = None
    used_claude: bool = False
    warnings: list[str] = []
    analysis: Analysis | None = None


class FactsUpdate(BaseModel):
    facts: Facts
    grounds: list[Ground] | None = None


class DraftUpdate(BaseModel):
    subject: str = Field(max_length=300)
    paragraphs: list[Paragraph] = Field(max_length=40)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Answer(BaseModel):
    answered: bool
    text: str
    evidence: list[Evidence] = []
    method: Literal["extract", "claude", "abstain"]
    confidence: float


CoverTimeline.model_rebuild()
