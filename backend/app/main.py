from __future__ import annotations

import json
import logging
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from app import samples
from app.config import settings
from app.engine import llm, qa
from app.engine.pipeline import (
    analyse,
    analyse_new,
    load_text,
    pack_vectors,
    read_policy,
    unpack_index,
)
from app.engine.verify import verify
from app.export import appeal_docx
from app.ingest.reader import UnreadableDocument
from app.ml.embedder import get_embedder
from app.ml.grounds import get_classifier
from app.schemas import Answer, Case, Draft, DraftUpdate, FactSource, FactsUpdate, Question
from app.store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("dobara")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = Store(settings.db_path)
    # One case at a time: on a small instance, parallel embedding only makes everyone wait longer.
    app.state.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="case")
    app.state.locks = defaultdict(threading.Lock)
    app.state.pool.submit(_warm_up)
    yield
    app.state.pool.shutdown(wait=False, cancel_futures=True)
    app.state.store.close()


def _warm_up() -> None:
    try:
        get_embedder().encode(["ready"])
        get_classifier()
        samples.sample_policy()
        log.info("Models ready")
    except Exception:
        log.exception("Warm-up failed")


app = FastAPI(title="Dobara", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json",
              redoc_url=None)
api = APIRouter(prefix="/api")
COMPLAINT_DATES = {"complaint_date", "complaint_reply_date"}
_hits: dict[str, deque[float]] = defaultdict(deque)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH"} and request.url.path.startswith("/api/"):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > (2 * settings.max_upload_mb + 1) * 1024 * 1024:
            return JSONResponse({"detail": f"Files can be up to {settings.max_upload_mb} MB each."}, 413)
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        who = forwarded or (request.client.host if request.client else "unknown")
        now, hits = time.monotonic(), _hits[who]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= settings.rate_limit_per_minute:
            return JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, 429)
        hits.append(now)
        if len(_hits) > 5000:
            _hits.clear()
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(UnreadableDocument)
async def unreadable(_: Request, exc: UnreadableDocument):
    return JSONResponse({"detail": str(exc)}, 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on our side. Try again."}, 500)


def _store(request: Request) -> Store:
    return request.app.state.store


def _load(request: Request, case_id: str) -> tuple[Case, bytes | None]:
    found = _store(request).get(case_id)
    if not found:
        raise HTTPException(404, "This case does not exist or has been deleted.")
    return found


def _ready(case: Case) -> Case:
    if case.status != "ready" or not case.analysis:
        raise HTTPException(409, "This case is still being checked.")
    return case


async def _bytes(upload: UploadFile | None, text: str | None, what: str) -> tuple[bytes, str] | None:
    if upload is not None and upload.filename:
        data = await upload.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"The {what} is larger than {settings.max_upload_mb} MB.")
        return data, Path(upload.filename).name[:120]
    if text and text.strip():
        if len(text) > 400_000:
            raise HTTPException(413, f"The {what} text is too long.")
        return text.encode(), "Pasted text"
    return None


def _process(store: Store, case: Case, letter: bytes, policy: bytes | None, is_sample: bool) -> None:
    started = time.monotonic()

    def progress(stage: str) -> None:
        case.stage = stage
        if store.exists(case.id):  # the user may have deleted it while it was running
            store.save(case)

    vectors = None
    try:
        progress("Reading the letter")
        pages, scanned = load_text(letter, "letter")
        case.letter_text = "\n\n".join(p.text for p in pages)[:40_000]
        case.used_claude = scanned
        index = None
        if policy is not None:
            progress("Reading your policy, clause by clause")
            clauses, index, warnings = samples.sample_policy() if is_sample else read_policy(policy)
            case.clauses, case.warnings = clauses, list(warnings)
            vectors = pack_vectors(index)
        analyse_new(case, index, progress=progress)
        case.title = case.facts.diagnosis or case.letter_name or "Health claim"
        case.status, case.stage = "ready", "Done"
    except UnreadableDocument as exc:
        case.status, case.error = "failed", str(exc)
    except Exception:
        log.exception("Processing failed")
        case.status, case.error = "failed", "Something went wrong while checking this case. Try again."
    if store.exists(case.id):
        store.save(case, vectors)
    # Timings only. Letters and policies are never logged.
    log.info("Case finished status=%s clauses=%d seconds=%.1f", case.status, len(case.clauses), time.monotonic() - started)


@api.get("/health")
def health() -> dict:
    return {"ok": True, "claude": llm.available()}


@api.get("/samples")
def list_samples() -> list[dict]:
    return [{k: s[k] for k in ("key", "title", "summary")} for s in samples.SAMPLES]


@api.get("/samples/{key}/letter")
def sample_letter(key: str) -> Response:
    s = samples.sample(key)
    if not s:
        raise HTTPException(404, "There is no such sample.")
    return Response(samples.letter_bytes(s["file"]), media_type="text/plain; charset=utf-8")


@api.get("/samples/{key}.pdf")
def sample_pdf(key: str) -> FileResponse:
    """The samples as files, for trying the upload form."""
    s = samples.sample(key)
    if not s and key != "policy":
        raise HTTPException(404, "There is no such sample.")
    name = "policy" if key == "policy" else s["file"]
    return FileResponse(samples.pdf_path(name), media_type="application/pdf", filename=f"sample_{name}.pdf")


@api.post("/samples/{key}", status_code=202)
def start_sample(key: str, request: Request) -> dict:
    s = samples.sample(key)
    if not s:
        raise HTTPException(404, "There is no such sample.")
    store = _store(request)
    store.purge()
    case = store.new_case(title=s["title"], sample=key, letter_name="Sample letter", policy_name="Sample policy")
    request.app.state.pool.submit(_process, store, case, samples.letter_bytes(s["file"]), b"", True)
    return {"id": case.id}


@api.post("/cases", status_code=202)
async def create_case(
    request: Request,
    letter: UploadFile | None = File(None),
    letter_text: str | None = Form(None),
    policy: UploadFile | None = File(None),
    policy_text: str | None = Form(None),
) -> dict:
    letter_in = await _bytes(letter, letter_text, "letter")
    if not letter_in:
        raise HTTPException(422, "Add the rejection letter to start.")
    policy_in = await _bytes(policy, policy_text, "policy")
    store = _store(request)
    store.purge()
    case = store.new_case(title=letter_in[1], letter_name=letter_in[1], policy_name=policy_in[1] if policy_in else None)
    request.app.state.pool.submit(_process, store, case, letter_in[0], policy_in[0] if policy_in else None, False)
    return {"id": case.id}


@api.get("/cases/{case_id}")
def get_case(case_id: str, request: Request) -> Case:
    case = _load(request, case_id)[0]
    # The page polls this while a case runs. It needs the stage then, not the whole policy.
    return case.model_copy(update={"clauses": []}) if case.status == "processing" else case


def _process_policy(store: Store, case: Case, policy: bytes) -> None:
    vectors = None
    before = case.model_copy(deep=True)
    try:
        case.clauses, index, case.warnings = read_policy(policy)
        vectors = pack_vectors(index)
        analyse(case, index)
        case.status = "ready"
    except UnreadableDocument as exc:
        case = before.model_copy(update={"status": "ready", "policy_name": None, "warnings": [str(exc)]})
    except Exception:
        log.exception("Adding a policy failed")
        case = before.model_copy(update={
            "status": "ready", "policy_name": None, "warnings": ["We could not check that policy. Try adding it again."]})
    if store.exists(case.id):
        store.save(case, vectors)


@api.post("/cases/{case_id}/policy", status_code=202)
async def add_policy(case_id: str, request: Request, policy: UploadFile = File(...)) -> dict:
    case, _ = _load(request, case_id)
    _ready(case)
    received = await _bytes(policy, None, "policy")
    if not received:
        raise HTTPException(422, "Choose your policy document.")
    data, name = received
    case.policy_name, case.status, case.stage = name, "processing", "Reading your policy, clause by clause"
    _store(request).save(case)
    request.app.state.pool.submit(_process_policy, _store(request), case, data)
    return {"id": case.id}


@api.delete("/cases/{case_id}", status_code=204)
def delete_case(case_id: str, request: Request) -> None:
    if not _store(request).delete(case_id):
        raise HTTPException(404, "This case does not exist or has already been deleted.")


@api.put("/cases/{case_id}/facts")
def update_facts(case_id: str, body: FactsUpdate, request: Request) -> Case:
    with request.app.state.locks[case_id]:
        case, vectors = _load(request, case_id)
        _ready(case)
        f = body.facts
        if f.cover_start and f.admission_date and f.admission_date < f.cover_start:
            raise HTTPException(422, "The admission date is before cover began. Check both dates.")
        if f.complaint_date and f.complaint_reply_date and f.complaint_reply_date < f.complaint_date:
            raise HTTPException(422, "The reply date is before the date you complained. Check both dates.")
        changed = {n for n in type(f).model_fields if getattr(f, n) != getattr(case.facts, n)}
        for name in changed:
            case.fact_sources[name] = FactSource(quote="Entered by you", method="user")
            if getattr(f, name) is None:
                del case.fact_sources[name]
        case.facts = f
        if body.grounds is not None:
            case.ground_override = list(dict.fromkeys(body.grounds))
        index = unpack_index(case.clauses, vectors) if vectors and case.clauses else None
        # Complaint dates move the deadlines, not the arguments, so the letter and any edits to it stay.
        letter = case.analysis.draft if changed <= COMPLAINT_DATES and body.grounds is None else None
        analyse(case, index, use_llm=letter is None)
        if letter:
            case.analysis.draft = letter
        _store(request).save(case)
        return case


@api.put("/cases/{case_id}/draft")
def update_draft(case_id: str, body: DraftUpdate, request: Request) -> Draft:
    """Save the user's edits and check them against the evidence, like any other draft."""
    with request.app.state.locks[case_id]:
        case, _ = _load(request, case_id)
        _ready(case)
        draft = case.analysis.draft
        known = {e.id for e in case.analysis.evidence}
        draft.subject = body.subject
        draft.paragraphs = [p.model_copy(update={"cites": [c for c in p.cites if c in known]})
                            for p in body.paragraphs if p.text.strip()]
        draft.checks = verify(draft.paragraphs, case.analysis.evidence, case.facts, draft.subject)
        draft.written_by = "user"
        _store(request).save(case)
        return draft


@api.get("/cases/{case_id}/appeal.docx")
def download_appeal(case_id: str, request: Request) -> Response:
    case = _ready(_load(request, case_id)[0])
    return Response(
        appeal_docx(case, date.today()),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="appeal.docx"'})


@api.post("/cases/{case_id}/ask")
async def ask_question(case_id: str, body: Question, request: Request) -> Answer:
    case, vectors = _load(request, case_id)
    _ready(case)
    index = unpack_index(case.clauses, vectors) if vectors and case.clauses else None
    return await run_in_threadpool(qa.ask, body.question.strip(), case.clauses, index, case.facts)


@api.get("/evaluation")
def evaluation() -> dict:
    path = Path(__file__).parent / "data" / "evaluation.json"
    if not path.exists():
        raise HTTPException(404, "No evaluation has been run yet.")
    return json.loads(path.read_text("utf-8"))


app.include_router(api)


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str) -> Response:
    """Serve the built web app, and its index page for any client-side route."""
    root = settings.static_dir.resolve()
    if path.startswith("api/"):
        raise HTTPException(404, "Not found.")
    file = (root / path).resolve()
    if path and file.is_file() and file.is_relative_to(root):
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(file, headers={"Cache-Control": cache})
    index = root / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "The web app has not been built. Run npm run build in frontend/."}, 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
