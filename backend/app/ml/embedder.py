"""Sentence embeddings on ONNX Runtime. No PyTorch, so it fits in a 512 MB instance."""

from __future__ import annotations

import threading
from functools import lru_cache

import numpy as np

from app.config import settings

REPO = "Xenova/bge-small-en-v1.5"
REVISION = "ea104dacec62c0de699686887e3f920caeb4f3e3"
MAX_TOKENS = 256
BATCH = 16


def fetch_model() -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(
        REPO,
        revision=REVISION,
        local_dir=settings.model_dir / "embedder",
        allow_patterns=["onnx/model_quantized.onnx", "tokenizer.json"],
    )


class Embedder:
    def __init__(self) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        root = settings.model_dir / "embedder"
        if not (root / "onnx" / "model_quantized.onnx").exists():
            fetch_model()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self._session = ort.InferenceSession(
            str(root / "onnx" / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}
        self._tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.enable_padding()
        self._lock = threading.Lock()

    def encode(self, texts: list[str]) -> np.ndarray:
        """L2-normalised vectors, so a dot product is a cosine similarity."""
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.zeros((len(texts), 384), dtype=np.float32)
        for at in range(0, len(order), BATCH):
            idx = order[at : at + BATCH]
            with self._lock:
                enc = self._tokenizer.encode_batch([texts[i] for i in idx])
                feed = {
                    "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
                    "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64),
                }
                hidden = self._session.run(
                    None, {k: v for k, v in feed.items() if k in self._inputs}
                )[0]
            vectors = hidden[:, 0]  # BGE models are trained to use the [CLS] position
            vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
            out[idx] = vectors
        return out


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder()


if __name__ == "__main__":
    fetch_model()
    print(get_embedder().encode(["ready"]).shape)
