import os
import tempfile
import time
from datetime import date
from pathlib import Path

os.environ["DOBARA_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["DOBARA_RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["ANTHROPIC_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient

from app.engine.pipeline import analyse_new
from app.ingest.reader import read_pages
from app.main import app
from app.samples import letter_bytes, sample_policy
from app.schemas import Case

TODAY = date(2026, 12, 26)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def run():
    """Analyse a letter against the sample policy, without the API."""

    def _run(letter: str, with_policy: bool = True, today: date = TODAY) -> Case:
        clauses, index, _ = sample_policy()
        case = Case(id="t", title="", status="processing", created_at="", expires_at="", letter_text=letter,
                    clauses=clauses if with_policy else [])
        analyse_new(case, index if with_policy else None, today)
        return case

    return _run


@pytest.fixture
def sample_text():
    return lambda name: read_pages(letter_bytes(f"letter_{name}"))[0].text


@pytest.fixture
def finish(client):
    def _finish(case_id: str) -> dict:
        for _ in range(200):
            body = client.get(f"/api/cases/{case_id}").json()
            if body["status"] != "processing":
                return body
            time.sleep(0.05)
        raise AssertionError("case never finished")

    return _finish
