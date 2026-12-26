"""Refuse any sentence in the appeal that the evidence does not back.

The same check runs on letters written by the rules, by Claude and by the user. It looks for the
three things a language model most often gets wrong: citations that do not exist, numbers and
dates that appear nowhere in the evidence, and claims about the law with nothing cited.
"""

from __future__ import annotations

import re

from app.engine.facts import DATE, parse_date
from app.engine.rules import day, rupees
from app.schemas import Check, Evidence, Facts, Paragraph

LEGAL = re.compile(
    r"\b(IRDAI|regulations?|circular|ombudsman rules?|the rules|moratorium|law requires|clause \d)", re.IGNORECASE)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)*")
WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "twelve": "12", "fifteen": "15", "thirty": "30", "sixty": "60",
}


def _numbers(text: str) -> set[str]:
    found = {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text)}
    return found | {WORDS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS}


def _dates(text: str) -> set:
    return {d for raw in re.findall(DATE, text) if (d := parse_date(raw))}


def _without_dates(text: str) -> str:
    return re.sub(DATE, " ", text)


def facts_text(facts: Facts) -> str:
    parts = []
    for name, value in facts.model_dump(exclude_none=True).items():
        if name.endswith("_amount"):
            parts.append(rupees(value))
        elif hasattr(value, "year"):
            parts.append(day(value))
        else:
            parts.append(str(value))
    return " | ".join(parts)


def verify(paragraphs: list[Paragraph], evidence: list[Evidence], facts: Facts, subject: str = "") -> list[Check]:
    by_id = {e.id: e for e in evidence}
    about_claim = f"{facts_text(facts)} {subject}"
    checks = []
    for i, p in enumerate(paragraphs):
        checks.append(Check(paragraph=i, ok=True))
        unknown = [c for c in p.cites if c not in by_id]
        if unknown:
            checks[-1] = Check(paragraph=i, ok=False, problem=f"It cites {', '.join(unknown)}, which does not exist.")
            continue
        support = " ".join(f"{by_id[c].label} {by_id[c].text}" for c in p.cites) + " " + about_claim
        stray_dates = _dates(p.text) - _dates(support)
        if stray_dates:
            shown = ", ".join(day(d) for d in sorted(stray_dates))
            checks[-1] = Check(paragraph=i, ok=False, problem=f"The date {shown} is not in the evidence cited.")
            continue
        body = _without_dates(p.text)
        known = _numbers(support)
        written = dict.fromkeys(n.rstrip(".,") for n in NUMBER.findall(body))
        stray = [n for n in written if n.replace(",", "") not in known]
        if stray:
            what = f"The figure {stray[0]} is" if len(stray) == 1 else f"The figures {' and '.join(stray)} are"
            checks[-1] = Check(paragraph=i, ok=False, problem=f"{what} not in the evidence cited.")
            continue
        if LEGAL.search(p.text) and not any(by_id[c].source in {"rule", "policy"} for c in p.cites):
            checks[-1] = Check(
                paragraph=i, ok=False, problem="It refers to a rule or a policy term but cites neither.")
    return checks
