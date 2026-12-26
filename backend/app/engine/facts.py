"""Read the facts of the claim out of the letter with patterns.

Every value keeps the sentence it came from. Nothing is inferred: a field that is not in the
letter stays empty and the app asks for it.
"""

from __future__ import annotations

import re
from datetime import date

from app.schemas import Facts, FactSource, Span

MONTHS = {
    m: i + 1
    for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())
}
DATE = (
    r"(?:\d{1,2}[./-]\d{1,2}[./-]\d{2,4}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}(?:st|nd|rd|th)?[\s-]+[A-Za-z]{3,9}\.?,?[\s-]+\d{4}"
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})"
)
MONEY = r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(lakhs?|lacs?|crores?)?"
GAP = r"[^\n.;]{0,60}?"


def parse_date(raw: str) -> date | None:
    raw = raw.strip().lower().replace(",", " ")
    raw = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", raw)
    try:
        if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", raw):
            year = int(m[3]) + (2000 if int(m[3]) < 100 else 0)
            return date(year, int(m[2]), int(m[1]))  # Indian letters write day first
        if m := re.fullmatch(r"(\d{1,2})[\s-]+([a-z]{3})[a-z]*\.?[\s-]+(\d{4})", raw):
            return date(int(m[3]), MONTHS[m[2]], int(m[1]))
        if m := re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})\s+(\d{4})", raw):
            return date(int(m[3]), MONTHS[m[1]], int(m[2]))
    except (ValueError, KeyError):
        return None
    return None


def parse_money(number: str, unit: str | None) -> int:
    value = float(number.replace(",", ""))
    unit = (unit or "").lower()
    if unit.startswith(("lakh", "lac")):
        value *= 100_000
    elif unit.startswith("crore"):
        value *= 10_000_000
    return round(value)


def months_between(start: date, end: date) -> int:
    """Completed months, counting the anniversary day as complete."""
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - (1 if end.day < start.day else 0)


_TEXT_PATTERNS: dict[str, list[str]] = {
    "claim_number": [
        r"claim\s*(?:ref(?:erence)?|intimation)?\s*(?:no|number|id|#)?\s*\.?\s*[:\-]\s*([A-Z0-9][A-Z0-9/\-]{4,40})",
        r"claim\s+(?:no|number|id)\.?\s+([A-Z0-9][A-Z0-9/\-]{4,40})",
    ],
    "policy_number": [
        r"policy\s*(?:no|number|id|#)\s*\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,40})",
    ],
    "patient": [
        r"(?:patient|insured\s+person|insured|claimant)(?:'s)?\s*(?:name)?\s*[:\-]\s*([^\n,;]{3,60})",
        r"(?:name\s+of\s+(?:the\s+)?(?:patient|insured))\s*[:\-]\s*([^\n,;]{3,60})",
    ],
    "diagnosis": [
        r"(?:final\s+)?(?:diagnosis|ailment|illness|treatment\s+for|procedure)\s*[:\-]\s*([^\n;]{3,140})",
        r"(?:admitted|hospitali[sz]ed)\s+(?:with|for|due\s+to)\s+([^\n.;,]{4,120})",
    ],
    "hospital": [
        r"(?:name\s+of\s+(?:the\s+)?hospital|hospital(?:\s+name)?)\s*[:\-]\s*([^\n;]{3,100})",
    ],
}

_DATE_PATTERNS: dict[str, list[str]] = {
    "cover_start": [
        rf"(?:first\s+(?:policy\s+)?inception|inception\s+of\s+(?:the\s+)?(?:first\s+)?policy|"
        rf"date\s+of\s+(?:first\s+)?inception|(?:first\s+)?inception\s+date|"
        rf"(?:continuously\s+)?(?:insured|covered)\s+(?:with\s+us\s+)?since|"
        rf"cover(?:age)?\s+(?:first\s+)?(?:started|commenced|began))\s*(?:on|is|was|from|[:\-])?\s*({DATE})",
        rf"policy\s+(?:start|commencement)\s+date\s*[:\-]?\s*({DATE})",
    ],
    "admission_date": [
        rf"(?:date\s+of\s+admission|admission\s+date|\bDOA\b|admitted\s+on|"
        rf"hospitali[sz](?:ed|ation)\s+(?:on|from))\s*[:\-]?\s*({DATE})",
        rf"admitted\s+(?:to|at|in){GAP}\s+on\s+({DATE})",
        rf"(?:period\s+of\s+hospitali[sz]ation)\s*[:\-]?\s*(?:from\s+)?({DATE})",
    ],
    "letter_date": [
        rf"(?m)^\s*(?:date|dated)\s*[:\-]?\s*({DATE})",
    ],
    "premium_due_date": [
        rf"(?:renewal|premium)\s+(?:was\s+|fell\s+)?due\s+(?:date\s*[:\-]?\s*|on\s+)?({DATE})",
    ],
    "premium_paid_date": [
        rf"(?:premium\s+(?:was\s+)?(?:received|paid)|payment\s+(?:was\s+)?received)\s+(?:only\s+)?on\s+({DATE})",
    ],
}

_MONEY_PATTERNS: dict[str, list[str]] = {
    "claimed_amount": [
        rf"(?:amount\s+claimed|claimed?\s+amount|claim\s+for|claim\s+of|total\s+bill|bill\s+amount)\s*(?:of|is|was|[:\-])?\s*{MONEY}",
    ],
    "approved_amount": [
        rf"(?:amount\s+(?:approved|payable|settled|paid)|(?:approved|settled|payable|sanctioned)\s+(?:amount|for|at|sum))\s*(?:of|is|was|[:\-])?\s*{MONEY}",
    ],
}

_INSURER = re.compile(
    r"(?m)^\s*([A-Z][A-Za-z&.' ]{2,70}?\s(?:Insurance|Assurance)(?:\s(?:Company|Co\.?))?"
    r"(?:\s(?:Limited|Ltd\.?))?(?:\s\([^)\n]{2,40}\))?)"
)


def extract_facts(text: str) -> tuple[Facts, dict[str, FactSource]]:
    values: dict[str, object] = {}
    sources: dict[str, FactSource] = {}

    def record(name: str, value: object, match: re.Match[str]) -> None:
        values[name] = value
        start, end = match.span()
        start += len(match.group()) - len(match.group().lstrip())
        sources[name] = FactSource(
            quote=text[start:end], span=Span(start=start, end=end), method="pattern"
        )

    for name, patterns in _TEXT_PATTERNS.items():
        for pattern in patterns:
            if m := re.search(pattern, text, re.IGNORECASE):
                value = " ".join(m.group(1).split()).strip(" .,-")
                if name in {"claim_number", "policy_number"} and not re.search(r"\d", value):
                    continue
                record(name, value, m)
                break

    for name, patterns in _DATE_PATTERNS.items():
        for pattern in patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m and (parsed := parse_date(m.group(1))):
                record(name, parsed, m)
                break

    for name, patterns in _MONEY_PATTERNS.items():
        for pattern in patterns:
            if m := re.search(pattern, text, re.IGNORECASE):
                record(name, parse_money(m.group(1), m.group(2)), m)
                break

    if m := _INSURER.search(text):
        record("insurer", " ".join(m.group(1).split()), m)
    if m := re.search(r"(?i)\b(road traffic accident|accidental (?:injury|fall)|met with an accident)\b", text):
        record("accident", True, m)

    return Facts(**values), sources


_ABBREVIATIONS = re.compile(
    r"\b(Rs|No|Nos|Dr|Mr|Mrs|Ms|Ltd|Co|Pvt|Smt|Shri|St|viz|e\.g|i\.e|Cl|Sec|Excl|Hosp|Dept)\.$",
    re.IGNORECASE,
)


def split_sentences(text: str) -> list[tuple[str, Span]]:
    """Sentences with offsets. Safe around 'Rs. 1,20,000' and 'clause 4.2'."""
    out: list[tuple[str, Span]] = []
    start = 0

    def push(end: int) -> None:
        nonlocal start
        chunk = text[start:end]
        lead = len(chunk) - len(chunk.lstrip())
        clean = chunk.strip()
        if clean:
            out.append(
                (" ".join(clean.split()), Span(start=start + lead, end=start + lead + len(clean)))
            )
        start = end

    for m in re.finditer(r"[.!?;](?=\s)|\n(?=\s*\n)|\n(?=\s*(?:[-*•]|\(?[a-z0-9]{1,2}[.)])\s)|\n(?=[A-Z][A-Za-z ]{2,30}:)", text):
        if m.group() == "." and _ABBREVIATIONS.search(text[max(0, m.start() - 8) : m.end()]):
            continue
        # "4. The claim" is a list number, not a sentence end.
        if m.group() == "." and re.search(r"(?:^|\n)\s*\(?\d{1,2}$", text[start : m.start()]):
            continue
        push(m.end())
    push(len(text))
    return out
