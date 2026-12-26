"""Hybrid search over clauses: BM25 for exact terms, embeddings for meaning."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from app.ml.embedder import get_embedder

STOP = set(
    "a an and are as at be been by for from has have if in into is it its of on or shall such that "
    "the their this to under was we were which will with you your our any".split()
)
CHUNK_CHARS = 700
RRF_K = 20


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z]+|\d+", text.lower())
    return [_stem(w) for w in words if w not in STOP and (len(w) > 1 or w.isdigit())]


def _stem(word: str) -> str:
    for suffix in ("ations", "ation", "ing", "ies", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


@dataclass
class Hit:
    index: int
    score: float
    cosine: float
    overlap: float


class Index:
    """Built once per policy. Long clauses are chunked; a clause scores as its best chunk."""

    def __init__(self, texts: list[str], vectors: np.ndarray | None = None) -> None:
        self.texts = texts
        self.chunks: list[str] = []
        self.owner: list[int] = []
        for i, text in enumerate(texts):
            for chunk in _chunk(text):
                self.chunks.append(chunk)
                self.owner.append(i)
        self.vectors = vectors if vectors is not None else get_embedder().encode(self.chunks)
        self._docs = [Counter(tokens(t)) for t in texts]
        self._lengths = [sum(d.values()) for d in self._docs]
        self._mean = (sum(self._lengths) / len(self._lengths)) if texts else 1.0
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(doc.keys())
        n = len(texts)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def bm25(self, query: str) -> np.ndarray:
        k1, b = 1.2, 0.6
        scores = np.zeros(len(self.texts))
        for term in set(tokens(query)):
            idf = self._idf.get(term)
            if idf is None:
                continue
            for i, doc in enumerate(self._docs):
                if tf := doc.get(term):
                    norm = k1 * (1 - b + b * self._lengths[i] / self._mean)
                    scores[i] += idf * tf * (k1 + 1) / (tf + norm)
        return scores

    def dense(self, vector: np.ndarray) -> np.ndarray:
        best = np.full(len(self.texts), -1.0)
        if len(self.chunks):
            sims = self.vectors @ vector
            np.maximum.at(best, np.array(self.owner), sims)
        return best

    def overlap(self, query: str) -> np.ndarray:
        """Share of the query's informative words each clause contains, weighted by rarity."""
        terms = set(tokens(query))
        default = math.log(1 + len(self.texts) + 0.5)
        total = sum(self._idf.get(t, default) for t in terms) or 1.0
        return np.array(
            [sum(self._idf.get(t, 0) for t in terms if t in doc) / total for doc in self._docs]
        )

    def search(self, query: str, k: int = 5, mode: str = "hybrid") -> list[Hit]:
        if not self.texts:
            return []
        dense = self.dense(get_embedder().encode([query])[0])
        lexical = self.bm25(query)
        if mode == "dense":
            fused = dense
        elif mode == "bm25":
            fused = lexical
        else:
            fused = np.zeros(len(self.texts))
            for ranking in (np.argsort(-dense), np.argsort(-lexical)):
                for rank, i in enumerate(ranking):
                    fused[i] += 1 / (RRF_K + rank)
        overlap = self.overlap(query)
        order = np.argsort(-fused)[:k]
        return [Hit(int(i), float(fused[i]), float(dense[i]), float(overlap[i])) for i in order]


def _chunk(text: str) -> list[str]:
    if len(text) <= CHUNK_CHARS:
        return [text]
    title = text[:80].rsplit(" ", 1)[0]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.;:])\s+", text):
        if current and len(current) + len(sentence) > CHUNK_CHARS:
            parts.append(current)
            current = f"{title}: "
        current += sentence + " "
    if current.strip():
        parts.append(current)
    return [p.strip()[: CHUNK_CHARS * 2] for p in parts]
