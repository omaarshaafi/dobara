from datetime import date

import pytest
from fpdf import FPDF

from app.engine.facts import extract_facts, months_between, parse_date, parse_money, split_sentences
from app.ingest.clauses import find_clause, norm_ref, split_clauses
from app.ingest.reader import Page, ScannedDocument, UnreadableDocument, read_pages
from app.samples import sample_policy


def pdf(lines: list[str]) -> bytes:
    doc = FPDF()
    doc.set_font("Helvetica", size=11)
    doc.add_page()
    for line in lines:
        doc.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(doc.output())


@pytest.mark.parametrize("raw,expected", [
    ("05/03/2024", date(2024, 3, 5)), ("5-3-24", date(2024, 3, 5)), ("5th March 2024", date(2024, 3, 5)),
    ("05-Mar-2024", date(2024, 3, 5)), ("March 5, 2024", date(2024, 3, 5)), ("2024-03-05", date(2024, 3, 5)),
    ("31/02/2024", None), ("soon", None),
])
def test_dates_are_day_first(raw, expected):
    assert parse_date(raw) == expected


def test_money_units():
    assert parse_money("3,86,500", None) == 386500
    assert parse_money("2.5", "lakh") == 250000


def test_months_count_only_completed_ones():
    assert months_between(date(2021, 1, 15), date(2026, 1, 14)) == 59
    assert months_between(date(2021, 1, 15), date(2026, 1, 15)) == 60


def test_facts_keep_their_source():
    text = "Claim No: AB/12345\nDate of admission: 09 October 2026\nAmount claimed: Rs 3,86,500"
    facts, sources = extract_facts(text)
    assert facts.claim_number == "AB/12345" and facts.claimed_amount == 386500
    span = sources["admission_date"].span
    assert text[span.start:span.end] == "Date of admission: 09 October 2026"
    assert facts.cover_start is None  # not in the letter, so not guessed


def test_sentences_survive_abbreviations_and_clause_numbers():
    parts = [s for s, _ in split_sentences("Paid Rs. 1,20,000 under clause 4.2. The rest is refused. See Dr. Rao.")]
    assert parts == ["Paid Rs. 1,20,000 under clause 4.2.", "The rest is refused.", "See Dr. Rao."]


def test_pdf_text_is_read():
    assert "clause 4.3" in read_pages(pdf(["The claim is not admissible under clause 4.3 of the policy."]))[0].text


def test_running_headers_are_dropped():
    bodies = ["Hospital expenses are covered.", "Cataract has a sub-limit.", "Notice is due in a day.", "Renew on time."]
    doc = FPDF()
    doc.set_font("Helvetica", size=11)
    for i, body in enumerate(bodies):
        doc.add_page()
        for line in ("Parivar Shield UIN 12345", body, f"Page {i + 1}"):
            doc.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    assert [p.text for p in read_pages(bytes(doc.output()))] == bodies


@pytest.mark.parametrize("data", [b"", b"%PDF-1.4 broken", b"PK\x03\x04\x00\x00binary"])
def test_bad_files_get_a_clear_message(data):
    with pytest.raises(UnreadableDocument):
        read_pages(data)


def test_photo_is_recognised_as_a_scan():
    with pytest.raises(ScannedDocument):
        read_pages(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50)


def test_policy_splits_into_every_clause():
    clauses, _, _ = sample_policy()
    refs = [c.ref for c in clauses]
    assert len(refs) == 45 and "4.3" in refs and "5.12" in refs
    assert "cataract" not in find_clause(clauses, "4.3").text.lower()


def test_clause_references_are_normalised():
    assert norm_ref("Clause No. 4.2.") == "4.2"
    assert norm_ref("Excl 1") == norm_ref("Code Excl01") == "EXCL01"
    assert find_clause(sample_policy()[0], "Excl-03").ref == "4.3"


def test_numbers_in_running_text_are_not_headings():
    page = Page(1, "4.1 Waiting. Cover starts after\n30 days from the first policy\n4.2 Hernia. Two years.")
    assert [c.ref for c in split_clauses([page])] == ["4.1", "4.2"]
