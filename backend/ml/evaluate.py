"""Score every learned or tuned part of Dobara on data it was not tuned on.

Run from backend/:  python -m ml.evaluate
Writes app/data/evaluation.json, which the "How it works" page reads, so the app can only show
numbers this script produced.
"""

from __future__ import annotations

import json
import re
import warnings
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
from sklearn.pipeline import make_pipeline

from app.engine import qa
from app.engine.audit import MISMATCH_GAP, REASON_MIN, SUPPORT_GAP, PolicyMatcher
from app.engine.pipeline import analyse_new
from app.engine.verify import verify
from app.ingest.reader import read_pages
from app.ml.grounds import get_classifier, spell_out
from app.samples import SAMPLES, letter_bytes, sample_policy
from app.schemas import GROUND_LABELS, Case, Ground
from ml.families import FAMILIES
from ml.train import load

HERE = Path(__file__).parent
OUT = HERE.parent / "app" / "data" / "evaluation.json"


def interval(correct: int, total: int) -> list[float]:
    """95% Wilson interval. The test sets are small, so the uncertainty is shown with the score."""
    z, p = 1.96, correct / total
    mid = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [round(float(mid - half), 3), round(float(mid + half), 3)]


def classifier() -> dict:
    train_x, train_y = load("train.tsv")
    x, y = load("test.tsv")
    predictions = get_classifier().predict(x)
    ours = [p.ground.value if p.ground else "none" for p in predictions]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        base = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
            LogisticRegression(alpha=0.03, class_weight="balanced", max_iter=3000),
        ).fit([spell_out(t) for t in train_x], train_y).predict([spell_out(t) for t in x])
    right = np.array([a == b for a, b in zip(ours, y, strict=True)])
    sure = np.array([p.confidence >= 0.6 for p in predictions])
    labels = sorted(set(y))
    _, _, f1, support = precision_recall_fscore_support(y, ours, labels=labels, zero_division=0)
    names = {g.value: label for g, label in GROUND_LABELS.items()} | {"none": "No reason stated"}
    return {
        "train": len(train_x), "test": len(x), "classes": len(labels),
        "accuracy": round(accuracy_score(y, ours), 3), "interval": interval(int(right.sum()), len(y)),
        "macro_f1": round(f1_score(y, ours, average="macro"), 3),
        "baseline_accuracy": round(accuracy_score(y, base), 3),
        "baseline_macro_f1": round(f1_score(y, base, average="macro"), 3),
        "confident_share": round(float(sure.mean()), 3), "confident_accuracy": round(float(right[sure].mean()), 3),
        "per_class": [{"label": names[c], "f1": round(float(f), 3), "n": int(n)}
                      for c, f, n in zip(labels, f1, support, strict=True)],
        "errors": [{"text": t, "expected": names[a], "got": names[b], "confidence": round(p.confidence, 2)}
                   for t, a, b, p in zip(x, y, ours, predictions, strict=True) if a != b],
    }


def clause_work() -> tuple[dict, dict]:
    """Clause search and citation audit, run as the app runs them: on the predicted reason.

    A sentence whose reason is missed counts as a failed search. The audit never sees it, because
    the app would not have found a reason to check.
    """
    clauses, index, _ = sample_policy()
    refs = [c.ref for c in clauses]
    matcher = PolicyMatcher(clauses, index)
    rows = [(t, g) for t, g in zip(*load("test.tsv"), strict=True) if g != "none"]
    hits: dict[str, int] = defaultdict(int)
    right_cited, wrong_cited = defaultdict(int), defaultdict(int)
    predictions = get_classifier().predict([t for t, _ in rows])
    audited = 0
    for (text, ground), predicted in zip(rows, predictions, strict=True):
        family = FAMILIES[ground]
        for mode in ("bm25", "dense", "hybrid"):
            hits[mode] += refs[index.search(spell_out(text), 1, mode)[0].index] in family
        hits["given_reason"] += refs[int(matcher.scores(text, Ground(ground)).argmax())] in family
        g = predicted.ground
        if g is None or predicted.confidence < REASON_MIN:
            continue
        audited += 1
        scores = matcher.scores(text, g)
        best = scores.max()
        hits["ours"] += refs[int(scores.argmax())] in family
        for i, clause in enumerate(clauses):
            gap = best - scores[i]
            if gap <= SUPPORT_GAP or matcher.is_about(clause, g):
                verdict = "supports"
            else:
                verdict = "mismatch" if gap >= MISMATCH_GAP else "unclear"
            if refs[i] not in family:
                wrong_cited[verdict] += 1
        in_family = [i for i, r in enumerate(refs) if r in family]
        top = max(in_family, key=lambda i: scores[i])
        gap = best - scores[top]
        if gap <= SUPPORT_GAP or matcher.is_about(clauses[top], g):
            right_cited["supports"] += 1
        else:
            right_cited["mismatch" if gap >= MISMATCH_GAP else "unclear"] += 1
    n, wrong = len(rows), sum(wrong_cited.values())
    search = {"queries": n, "clauses": len(clauses), "interval": interval(hits["ours"], n),
              **{k: round(v / n, 3) for k, v in hits.items()}}
    audit = {
        "right_citations": audited, "wrong_citations": wrong,
        "false_accusations": right_cited["mismatch"], "right_unclear": right_cited["unclear"],
        "caught": round(wrong_cited["mismatch"] / wrong, 3), "wrong_unclear": round(wrong_cited["unclear"] / wrong, 3),
        "missed": round(wrong_cited["supports"] / wrong, 3),
    }
    return search, audit


def questions() -> dict:
    clauses, index, _ = sample_policy()
    rows = [ln.split("\t") for ln in (HERE / "data" / "questions_test.tsv").read_text("utf-8").splitlines() if ln]
    found = answered = refused = 0
    inside = [r for r in rows if r[0] != "none"]
    outside = [r for r in rows if r[0] == "none"]
    for gold, q in inside:
        hits = qa.search(q, clauses, index, 3)
        found += any(gold in (e.clause_ref, e.id) for e, _ in hits[:3])
        answered += hits[0][1] >= qa.MIN_COSINE
    for _, q in outside:
        refused += qa.search(q, clauses, index, 1)[0][1] < qa.MIN_COSINE
    return {"answerable": len(inside), "found_in_top3": found, "answered": answered,
            "off_topic": len(outside), "refused": refused}


def tamper() -> dict:
    """Break correct letters in the ways a language model does, and count what the checker catches."""
    clauses, index, _ = sample_policy()
    total: dict[str, int] = defaultdict(int)
    caught: dict[str, int] = defaultdict(int)
    clean = false_alarms = 0
    for s in SAMPLES:
        case = Case(id="e", title="", status="processing", created_at="", expires_at="",
                    letter_text=read_pages(letter_bytes(s["file"]))[0].text, clauses=clauses)
        analyse_new(case, index, date(2026, 12, 26))
        a = case.analysis
        for p in a.draft.paragraphs:
            def problem(q, a=a, case=case):
                return not verify([q], a.evidence, case.facts, a.draft.subject)[0].ok
            clean += 1
            false_alarms += problem(p)
            edits = {}
            if re.search(r"\b\d{2}\b(?= (?:months|completed|hours))", p.text):
                edits["Changed a figure"] = p.model_copy(update={
                    "text": re.sub(r"\b\d{2}\b(?= (?:months|completed|hours))", "97", p.text, count=1)})
            if re.search(r"\b\d{1,2} [A-Z][a-z]+ 20\d\d", p.text):
                edits["Changed a date"] = p.model_copy(update={
                    "text": re.sub(r"\b\d{1,2} [A-Z][a-z]+ 20\d\d", "3 January 2019", p.text, count=1)})
            if p.cites:
                edits["Invented a source"] = p.model_copy(update={"cites": [*p.cites, "R99"]})
            if "IRDAI" in p.text or "lause" in p.text:
                edits["Legal claim with no source"] = p.model_copy(update={"cites": []})
            edits["Added an invented amount"] = p.model_copy(update={
                "text": p.text + " I am also owed Rs 7,77,000 in compensation."})
            edits["Added an uncited rule"] = p.model_copy(update={
                "text": p.text + " IRDAI has fined insurers for this under Regulation 88."})
            for name, broken in edits.items():
                total[name] += 1
                caught[name] += problem(broken)
    return {"clean": clean, "false_alarms": false_alarms, "tampered": sum(total.values()), "caught": sum(caught.values()),
            "by_kind": [{"label": k, "n": total[k], "caught": caught[k]} for k in total]}


def main() -> None:
    search, audit = clause_work()
    result = {"date": date.today().isoformat(), "classifier": classifier(), "search": search, "audit": audit,
              "questions": questions(), "verifier": tamper()}
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
