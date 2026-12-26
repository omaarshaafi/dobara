"""Numbered evidence. Findings and letter paragraphs may only point at entries in here."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.schemas import Clause, Evidence

PROVISIONS = Path(__file__).resolve().parent.parent / "data" / "provisions.json"


@lru_cache(maxsize=1)
def provisions() -> dict[str, Evidence]:
    data = json.loads(PROVISIONS.read_text("utf-8"))
    out = {}
    for p in data["provisions"]:
        source = data["sources"][p["source"]]
        out[p["id"]] = Evidence(
            id=p["id"],
            source="rule",
            label=f"{source['name']}, {p['clause']}",
            text=f"{p['title']}. {p['text']}",
            url=source["url"],
            checked=p["checked"],
            clause_ref=p["clause"],
        )
    return out


class EvidenceBook:
    def __init__(self) -> None:
        self.items: list[Evidence] = []
        self._keys: dict[tuple[str, str], str] = {}

    def _add(self, prefix: str, key: tuple[str, str], build) -> str:
        if key not in self._keys:
            number = 1 + sum(e.id.startswith(prefix) for e in self.items)
            item = build(f"{prefix}{number}")
            self.items.append(item)
            self._keys[key] = item.id
        return self._keys[key]

    def letter(self, quote: str) -> str:
        return self._add("L", ("letter", quote), lambda i: Evidence(
            id=i, source="letter", label="Rejection letter", text=quote))

    def clause(self, clause: Clause) -> str:
        return self._add("P", ("policy", clause.ref), lambda i: Evidence(
            id=i, source="policy", label=f"Policy clause {clause.ref}, {clause.title}",
            text=clause.text, clause_ref=clause.ref, page=clause.page))

    def rule(self, provision_id: str) -> str:
        source = provisions()[provision_id]
        return self._add("R", ("rule", provision_id), lambda i: source.model_copy(update={"id": i}))

    def facts(self, label: str, text: str) -> str:
        return self._add("F", ("facts", label), lambda i: Evidence(
            id=i, source="facts", label=label, text=text))
