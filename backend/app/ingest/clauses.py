"""Split a policy wording into numbered clauses.

Indian health policies follow two numbering habits at once: decimal clause numbers
(4.2, 5.1.3) and the regulator's standard exclusion codes (Excl01 to Excl18), which mean
the same thing in every insurer's policy. Letters cite either one, so both are indexed.
"""

from __future__ import annotations

import re

from app.ingest.reader import Page
from app.schemas import Clause, Ground

HEADING = re.compile(
    r"^(?:(?:section|clause|article|para)\s+)?"
    r"(?P<ref>[A-Z]?\d{1,2}(?:\.\d{1,2}){0,3}|[A-Z]\.\d{1,2}(?:\.\d{1,2})*|[A-Z](?=[.)]\s))"
    r"\s*[.):\-]*\s+(?P<title>(?:[A-Z(\"']|\d{1,2}[- ]days?\b).*)$",
    re.IGNORECASE,
)
CODE = re.compile(r"\bexcl(?:usion)?\.?\s*(?:code)?\s*[-:.]?\s*(\d{1,2})\b", re.IGNORECASE)

# The regulator's standard codes, and the ground of rejection each one can support.
STANDARD_CODES: dict[str, tuple[str, Ground]] = {
    "EXCL01": ("Pre-existing diseases", Ground.PED_WAITING),
    "EXCL02": ("Specified disease or procedure waiting period", Ground.SPECIFIC_WAITING),
    "EXCL03": ("30-day waiting period", Ground.INITIAL_WAITING),
    "EXCL04": ("Investigation and evaluation", Ground.NOT_NECESSARY),
    "EXCL05": ("Rest cure, rehabilitation and respite care", Ground.EXCLUDED_TREATMENT),
    "EXCL06": ("Obesity or weight control", Ground.EXCLUDED_TREATMENT),
    "EXCL07": ("Change of gender treatments", Ground.EXCLUDED_TREATMENT),
    "EXCL08": ("Cosmetic or plastic surgery", Ground.EXCLUDED_TREATMENT),
    "EXCL09": ("Hazardous or adventure sports", Ground.EXCLUDED_TREATMENT),
    "EXCL10": ("Breach of law", Ground.EXCLUDED_TREATMENT),
    "EXCL11": ("Excluded providers", Ground.FACILITY),
    "EXCL12": ("Alcoholism or drug abuse", Ground.EXCLUDED_TREATMENT),
    "EXCL13": ("Health hydros, nature cure clinics, spas", Ground.EXCLUDED_TREATMENT),
    "EXCL14": ("Dietary supplements", Ground.EXCLUDED_TREATMENT),
    "EXCL15": ("Refractive error below 7.5 dioptres", Ground.EXCLUDED_TREATMENT),
    "EXCL16": ("Unproven treatments", Ground.UNPROVEN_TREATMENT),
    "EXCL17": ("Sterility and infertility", Ground.EXCLUDED_TREATMENT),
    "EXCL18": ("Maternity", Ground.EXCLUDED_TREATMENT),
}


def norm_ref(ref: str) -> str:
    """'Clause 4.2.' and '4.2' are the same reference; so are 'Excl 01' and 'Excl-1'."""
    code = CODE.search(ref)
    if code:
        return f"EXCL{int(code.group(1)):02d}"
    ref = re.sub(r"(?i)\b(section|clause|article|para(graph)?|no|condition|exclusion)\b\.?", "", ref)
    return re.sub(r"\s+", "", ref).strip(".()[]:-").upper()


def split_clauses(pages: list[Page]) -> list[Clause]:
    clauses: list[Clause] = []
    ref, title, body, page_no = "", "", [], 1

    def flush() -> None:
        text = " ".join(" ".join(body).split())
        if ref and (text or title):
            full = f"{title} {text}".strip()
            codes = sorted({f"EXCL{int(m):02d}" for m in CODE.findall(full)})
            # A clause that merely mentions many codes is a list, not that exclusion.
            clauses.append(
                Clause(
                    ref=ref,
                    title=_short_title(title),
                    text=full,
                    page=page_no,
                    codes=codes if len(codes) == 1 else [],
                )
            )

    for page in pages:
        for line in page.text.split("\n"):
            line = line.strip()
            if not line:
                continue
            match = HEADING.match(line)
            if match and _plausible(match, line, ref):
                flush()
                ref, title, body, page_no = (
                    match["ref"].upper(),
                    match["title"].strip(),
                    [],
                    page.number,
                )
            elif ref:
                body.append(line)
    flush()
    return _fold_empty_parents(clauses)


def _plausible(match: re.Match[str], line: str, current: str) -> bool:
    ref = match["ref"]
    if len(line) > 220 and "." not in ref:
        return False
    if "." not in ref:
        # "30 days from the date" and "2 lakh" start with a number but are running text.
        first = match["title"].split()[0]
        if not first[0].isupper():
            return False
        if ref.isdigit():
            previous = re.match(r"\d+", current)
            if previous and int(ref) < int(previous.group()):
                return False
            if int(ref) > 40:
                return False
        elif ref.isalpha():
            return line.isupper() or (len(line) < 70 and match["title"].istitle())
    return True


def _short_title(title: str) -> str:
    head = re.split(r"(?<=[a-z)])[.:] | means ", title, maxsplit=1)[0]
    head = re.sub(r"\s*[-(:]*\s*code\s*[-:]*\s*excl\s*\d+\)?", "", head, flags=re.IGNORECASE)
    head = head.strip(" .:-")
    return head if len(head) <= 90 else head[:87].rsplit(" ", 1)[0] + "..."


def _fold_empty_parents(clauses: list[Clause]) -> list[Clause]:
    """Drop headings that only introduce sub-clauses, and keep the first of any duplicates."""
    seen: dict[str, Clause] = {}
    for i, clause in enumerate(clauses):
        following = clauses[i + 1].ref if i + 1 < len(clauses) else ""
        is_parent = following.startswith(clause.ref + ".") and len(clause.text) < 120
        key = norm_ref(clause.ref)
        if key in seen:
            # A table of contents repeats every heading; the longer text is the real clause.
            if len(clause.text) > len(seen[key].text):
                seen[key] = clause
            continue
        if not is_parent:
            seen[key] = clause
    return list(seen.values())


def find_clause(clauses: list[Clause], ref: str) -> Clause | None:
    key = norm_ref(ref)
    for clause in clauses:
        if norm_ref(clause.ref) == key or key in clause.codes:
            return clause
    return None
