import io

import pytest
from docx import Document

from app.config import BACKEND_DIR, settings
from app.main import _hits


@pytest.fixture
def ready(client, finish):
    return finish(client.post("/api/samples/moratorium").json()["id"])


def test_upload_to_appeal(client, finish):
    letter = client.get("/api/samples/wrong_clause/letter").content
    policy = (BACKEND_DIR / "samples" / "policy.txt").read_bytes()
    r = client.post("/api/cases", files={"letter": ("letter.txt", letter), "policy": ("policy.txt", policy)})
    assert r.status_code == 202
    case = finish(r.json()["id"])
    assert case["status"] == "ready" and case["analysis"]["verdict"]["level"] == "strong"
    assert len(case["clauses"]) == 45


@pytest.mark.parametrize("key,level", [("moratorium", "strong"), ("exclusion", "weak"), ("documents", "arguable")])
def test_downloaded_pdfs_can_be_uploaded(client, finish, key, level):
    files = {n: (f"{n}.pdf", client.get(f"/api/samples/{k}.pdf").content) for n, k in (("letter", key), ("policy", "policy"))}
    case = finish(client.post("/api/cases", files=files).json()["id"])
    assert case["analysis"]["verdict"]["level"] == level
    assert len(case["clauses"]) == 45 and max(c["page"] for c in case["clauses"]) > 1


def test_letter_without_a_policy_still_works(client, finish):
    text = client.get("/api/samples/documents/letter").text
    case = finish(client.post("/api/cases", data={"letter_text": text}).json()["id"])
    assert case["status"] == "ready" and case["analysis"]["findings"]


def test_policy_can_be_added_later(client, finish):
    text = client.get("/api/samples/wrong_clause/letter").text
    case = finish(client.post("/api/cases", data={"letter_text": text}).json()["id"])
    assert case["analysis"]["citations"][0]["verdict"] == "no_policy"
    url = f"/api/cases/{case['id']}/policy"
    client.post(url, files={"policy": ("bad.pdf", b"%PDF-1.4 broken")})
    kept = finish(case["id"])
    assert kept["status"] == "ready" and kept["warnings"] and kept["analysis"] and not kept["clauses"]
    client.post(url, files={"policy": ("policy.txt", (BACKEND_DIR / "samples" / "policy.txt").read_bytes())})
    full = finish(case["id"])
    assert full["analysis"]["citations"][0]["verdict"] == "mismatch"
    assert not full["warnings"] and full["analysis"]["verdict"]["level"] == "strong"


def test_letter_is_required(client):
    assert client.post("/api/cases", data={"letter_text": "  "}).status_code == 422


def test_scan_without_a_key_explains_what_to_do(client, finish):
    r = client.post("/api/cases", files={"letter": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 99)})
    case = finish(r.json()["id"])
    assert case["status"] == "failed" and "Paste the text" in case["error"]


def test_oversized_file(client):
    big = b"a" * (settings.max_upload_mb * 1024 * 1024 + 5)
    assert client.post("/api/cases", files={"letter": ("a.txt", big)}).status_code == 413


def test_facts_update(client, ready):
    facts = {**ready["facts"], "cover_start": "2024-09-04"}
    r = client.put(f"/api/cases/{ready['id']}/facts", json={"facts": facts}).json()
    assert r["analysis"]["verdict"]["level"] == "weak"
    assert r["fact_sources"]["cover_start"]["method"] == "user"


def test_impossible_dates_are_refused(client, ready):
    facts = {**ready["facts"], "cover_start": "2027-01-01"}
    assert client.put(f"/api/cases/{ready['id']}/facts", json={"facts": facts}).status_code == 422


def test_edited_letter_is_checked(client, ready):
    d = ready["analysis"]["draft"]
    d["paragraphs"][1]["text"] += " You owe me Rs 9,99,999."
    r = client.put(f"/api/cases/{ready['id']}/draft", json={"subject": d["subject"], "paragraphs": d["paragraphs"]}).json()
    assert not r["checks"][1]["ok"] and "9,99,999" in r["checks"][1]["problem"]


def test_recording_a_complaint_keeps_the_edited_letter(client, ready):
    d = ready["analysis"]["draft"]
    d["paragraphs"][0]["text"] = "My own opening."
    client.put(f"/api/cases/{ready['id']}/draft", json={"subject": d["subject"], "paragraphs": d["paragraphs"]})
    facts = {**ready["facts"], "complaint_date": "2026-12-01"}
    r = client.put(f"/api/cases/{ready['id']}/facts", json={"facts": facts}).json()
    assert r["analysis"]["draft"]["paragraphs"][0]["text"] == "My own opening."
    assert r["analysis"]["route"][0]["state"] == "done"
    known = {e["id"] for e in r["analysis"]["evidence"]}
    assert all(set(p["cites"]) <= known for p in r["analysis"]["draft"]["paragraphs"])


def test_docx(client, ready):
    r = client.get(f"/api/cases/{ready['id']}/appeal.docx")
    text = "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)
    assert "73 completed months" in text and "References" in text and "para 13" in text


def test_ask(client, ready):
    url = f"/api/cases/{ready['id']}/ask"
    good = client.post(url, json={"question": "How much is paid for cataract surgery?"}).json()
    assert good["answered"] and "40,000" in good["text"] and good["evidence"][0]["clause_ref"] == "3.6"
    bad = client.post(url, json={"question": "Can you write a poem about my dog?"}).json()
    assert not bad["answered"] and bad["method"] == "abstain"


def test_delete_really_deletes(client, ready):
    assert client.delete(f"/api/cases/{ready['id']}").status_code == 204
    assert client.get(f"/api/cases/{ready['id']}").status_code == 404


def test_unknown_case_and_path_traversal(client):
    assert client.get("/api/cases/nope").status_code == 404
    r = client.get("/..%2f..%2fbackend/app/config.py")
    assert "BaseSettings" not in r.text


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-frame-options"] == "DENY" and "default-src 'self'" in h["content-security-policy"]


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    _hits.clear()
    codes = [client.post("/api/samples/none").status_code for _ in range(3)]
    _hits.clear()
    assert codes == [404, 404, 429]
