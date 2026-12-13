"""Local, free embeddings. fastembed (ONNX, CPU, ~90 MB model) when installed; otherwise a
deterministic hashed n-gram embedding that needs no download and no network."""
from __future__ import annotations

import hashlib
import logging
import re
from functools import lru_cache

import numpy as np

from ..config import get_settings

log = logging.getLogger(__name__)
_WORD = re.compile(r"[a-z0-9]+")


class HashEmbedder:
    name = "hash-v1"
    dim = 768

    def _feats(self, text: str) -> list[tuple[str, float]]:
        t = text.lower()
        words = _WORD.findall(t)
        feats: list[tuple[str, float]] = [("w:" + w, 1.0) for w in words]
        feats += [("b:" + a + "_" + b, 0.8) for a, b in zip(words, words[1:])]
        for w in words:
            p = f"#{w}#"
            feats += [("c:" + p[i : i + 3], 0.35) for i in range(len(p) - 2)]
        return feats

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for f, w in self._feats(t):
                h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
                out[i, h % self.dim] += w if (h >> 63) & 1 else -w
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return out / norms


class FastEmbedder:
    name = "bge-small-en-v1.5"
    dim = 384

    def __init__(self) -> None:
        from fastembed import TextEmbedding  # type: ignore

        self._m = TextEmbedding("BAAI/bge-small-en-v1.5")

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        arr = np.array(list(self._m.embed(texts)), dtype=np.float32)
        return arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-9, None)


@lru_cache
def get_embedder() -> HashEmbedder | FastEmbedder:
    mode = get_settings().embeddings
    if mode in ("auto", "fastembed"):
        try:
            return FastEmbedder()
        except Exception as e:  # not installed / offline on first download
            if mode == "fastembed":
                raise
            log.warning("fastembed unavailable (%s); using hash embeddings", e.__class__.__name__)
    return HashEmbedder()


def cosine(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """a: (d,), b: (n, d) - both L2-normalised."""
    if b.size == 0:
        return np.zeros(0, dtype=np.float32)
    return b @ a
