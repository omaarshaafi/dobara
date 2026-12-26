from datetime import date

import pytest

from app.engine import llm
from app.engine.evidence import EvidenceBook
from app.engine.pipeline import analyse, locate
from app.engine.route import add_months, build_route
from app.engine.rules import rupees
from app.engine.verify import verify
from app.samples import sample_policy
from app.schemas import Evidence, Facts, Paragraph

LETTER = """Date: 10 December 2026
Claim No: KGI/1/20001
Date of first inception: {start}
Date of admission: {admission}

{reason}
"""


def letter(reason, start="01 January 2021", admission="01 February 2026"):
    return LETTER.format(reason=reason, start=start, admission=admission)


NONDISCLOSURE = "The insured had diabetes for ten years which was not disclosed in the proposal form."


def ids(case):
    return {f.id for f in case.analysis.findings}


@pytest.mark.parametrize("name,level", [
    ("moratorium", "strong"), ("wrong_clause", "strong"), ("documents", "arguable"), ("exclusion", "weak")])
def test_samples_reach_the_right_verdict(run, sample_text, name, level):
    case = run(sample_text(name))
    assert case.analysis.verdict.level == level
    assert all(c.ok for c in case.analysis.draft.checks)


def test_every_finding_and_paragraph_points_at_real_evidence(run, sample_text):
    for name in ("moratorium", "wrong_clause", "documents", "exclusion"):
        a = run(sample_text(name)).analysis
        known = {e.id for e in a.evidence}
        used = [i for f in a.findings for i in f.evidence] + [i for p in a.draft.paragraphs for i in p.cites]
        assert set(used) <= known


@pytest.mark.parametrize("admission,level", [("31 December 2025", "weak"), ("01 January 2026", "strong")])
def test_moratorium_turns_on_the_exact_day(run, admission, level):
    assert run(letter(NONDISCLOSURE, admission=admission)).analysis.verdict.level == level


def test_moratorium_is_softer_when_fraud_is_alleged(run):
    case = run(letter(NONDISCLOSURE + " This amounts to fraud by the insured."))
    assert case.analysis.verdict.level == "arguable"


def test_missing_date_is_asked_for_not_assumed(run):
    text = letter(NONDISCLOSURE).replace("Date of first inception: 01 January 2021\n", "")
    a = run(text).analysis
    assert a.verdict.level == "incomplete"
    assert any("cover_start" in f.needs for f in a.findings)


def test_wrong_clause_is_caught_and_the_right_one_named(run, sample_text):
    cites = {c.ref: c for c in run(sample_text("wrong_clause")).analysis.citations}
    assert cites["4.3"].verdict == "mismatch" and cites["4.3"].better_clause.ref == "4.2"
    assert cites["2.3"].verdict == "supports"


def test_clause_that_does_not_exist(run):
    a = run(letter(NONDISCLOSURE + " This is as per clause 9.9 of the policy.")).analysis
    assert a.citations[0].verdict == "not_found"


def test_standard_code_is_checked_without_a_policy(run):
    a = run(letter("Cataract surgery has a waiting period of 24 months and is rejected under Excl08."), with_policy=False).analysis
    assert a.citations[0].verdict == "mismatch" and "Cosmetic" in a.citations[0].explanation


def test_running_waiting_period_is_admitted(run):
    a = run(letter("Hernia repair is a listed procedure with a waiting period of 24 months, clause 4.2.",
                   start="01 January 2025")).analysis
    assert a.verdict.level == "weak" and "wait-running-specific_waiting" in ids(run(letter(
        "Hernia repair is a listed procedure with a waiting period of 24 months, clause 4.2.", start="01 January 2025")))


def test_committee_question_is_dropped_when_the_letter_answers_it(run, sample_text):
    assert "committee" not in ids(run(sample_text("exclusion")))
    assert "committee" in ids(run(sample_text("moratorium")))


def test_correcting_a_fact_changes_the_result(run, sample_text):
    case = run(sample_text("moratorium"))
    case.facts = case.facts.model_copy(update={"cover_start": date(2024, 9, 4)})
    analyse(case, sample_policy()[1], date(2026, 12, 26))
    assert case.analysis.verdict.level == "weak"


def test_choosing_reasons_by_hand(run):
    case = run(letter("We regret that we are unable to accept your claim."))
    assert case.analysis.verdict.level == "incomplete"
    case.ground_override = ["documents_missing"]
    analyse(case, sample_policy()[1], date(2026, 12, 26))
    assert "documents" in ids(case)


def test_route_dates():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    steps = build_route(Facts(complaint_date=date(2026, 10, 1)), EvidenceBook(), date(2026, 12, 26))
    assert [s.state for s in steps] == ["done", "done", "now", "later"]
    assert steps[2].opens == date(2026, 11, 1) and steps[2].due == date(2027, 11, 1)
    late = build_route(Facts(complaint_date=date(2024, 10, 1)), EvidenceBook(), date(2026, 12, 26))
    assert late[2].state == "closed"
    assert build_route(Facts(), EvidenceBook(), date(2026, 12, 26))[0].state == "now"


def test_large_disputes_get_a_warning():
    steps = build_route(Facts(claimed_amount=80_00_000), EvidenceBook(), date(2026, 12, 26))
    assert "Rs 80,00,000" in steps[2].detail


def test_indian_digit_grouping():
    assert [rupees(n) for n in (500, 38000, 386500, 12500000)] == ["Rs 500", "Rs 38,000", "Rs 3,86,500", "Rs 1,25,00,000"]


RULE = Evidence(id="R1", source="rule", label="Rule", text="After 60 months a claim cannot be contested.")


@pytest.mark.parametrize("text,cites,ok", [
    ("After 60 months IRDAI bars this.", ["R1"], True),
    ("After 48 months IRDAI bars this.", ["R1"], False),
    ("IRDAI bars this.", [], False),
    ("IRDAI bars this.", ["R7"], False),
    ("I was admitted on 9 October 2026.", [], True),
    ("I was admitted on 8 October 2026.", [], False),
    ("Please pay Rs 3,86,500.", [], True),
    ("Please pay Rs 9,00,000.", [], False),
])
def test_verifier(text, cites, ok):
    facts = Facts(admission_date=date(2026, 10, 9), claimed_amount=386500)
    assert verify([Paragraph(text=text, cites=cites)], [RULE], facts)[0].ok is ok


def test_a_made_up_draft_from_the_model_is_thrown_away(run, sample_text, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "extract", lambda _: (_ for _ in ()).throw(llm.LLMUnavailable("off")))
    monkeypatch.setattr(llm, "improve_draft", lambda *a: [Paragraph(text="IRDAI fined you Rs 5 crore in 2025.", cites=["R1"])])
    draft = run(sample_text("moratorium")).analysis.draft
    assert draft.written_by == "rules" and "73 completed months" in draft.paragraphs[1].text


def test_a_grounded_draft_from_the_model_is_kept(run, sample_text, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "extract", lambda _: (_ for _ in ()).throw(llm.LLMUnavailable("off")))
    monkeypatch.setattr(llm, "improve_draft", lambda *a: [Paragraph(text="I had 73 months of cover, so IRDAI bars this.", cites=["F1", "R1"])])
    assert run(sample_text("moratorium")).analysis.draft.written_by == "claude"


def test_model_facts_need_a_real_quote(run, sample_text, monkeypatch):
    empty = dict.fromkeys(llm.Extraction.model_fields)
    out = llm.Extraction(**{**empty, "reasons": [],
                            "patient": {"value": "Someone Else", "quote": "Patient: Someone Else"},
                            "hospital": {"value": "Sahyadri", "quote": "Hospital:  sahyadri lifeline"}})
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "extract", lambda _: out)
    monkeypatch.setattr(llm, "improve_draft", lambda *a: (_ for _ in ()).throw(llm.LLMUnavailable("off")))
    case = run(sample_text("moratorium"))
    assert case.facts.patient == "Sunita Deshmukh"  # the invented quote was ignored
    assert case.facts.hospital == "Sahyadri" and case.fact_sources["hospital"].method == "claude"


def test_locate_ignores_only_spacing_and_case():
    assert locate("Claim  no\n12", "x claim no 12 y").start == 2
    assert locate("claim no 13", "x claim no 12 y") is None
