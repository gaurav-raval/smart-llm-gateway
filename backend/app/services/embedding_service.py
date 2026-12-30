"""Embedding provider interface for semantic caching.

Two implementations are provided:
1. `SentenceTransformerEmbeddingProvider` — uses a real local neural model
   (default: `all-MiniLM-L6-v2`) when `sentence-transformers` is installed.
2. `HashEmbeddingProvider` — a clearly labeled lightweight fallback that builds
   L2-normalized character/word n-gram hash vectors. It computes real cosine
   similarity (so minor phrasing overlaps score higher than unrelated text),
   but it does NOT understand deep semantic synonyms like a neural encoder.
   It is primarily for fast offline unit tests and resource-constrained setups.
"""

from __future__ import annotations

import hashlib
import logging
import re
from abc import ABC, abstractmethod
from typing import List

import numpy as np

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(ABC):
    """Abstract base class for text embedding providers."""

    name: str
    model_name: str

    @abstractmethod
    def embed(self, text: str) -> np.ndarray:
        """Return an L2-normalized 1D float32 vector for `text`."""


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Local neural embeddings powered by `sentence-transformers`."""

    name = "sentence-transformers"

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model = SentenceTransformer(model_name)

    def embed(self, text: str) -> np.ndarray:
        vector = self._model.encode(text, normalize_embeddings=True)
        return np.asarray(vector, dtype=np.float32)


class HashEmbeddingProvider(EmbeddingProvider):
    """Lightweight deterministic n-gram vector fallback (no ML model download).

    Uses feature hashing (the "hashing trick") over lowercased words, word
    bigrams, and character trigrams into a fixed-dimension vector, then
    L2-normalizes it so dot product equals cosine similarity.
    """

    name = "hash-fallback"

    def __init__(self, dimensions: int = 256) -> None:
        self.model_name = f"ngram-hash-{dimensions}"
        self.dimensions = dimensions

    def _add_feature(self, vec: np.ndarray, feature: str, weight: float = 1.0) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        index = value % self.dimensions
        sign = 1.0 if (value >> 63) == 0 else -1.0
        vec[index] += sign * weight

    def embed(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dimensions, dtype=np.float32)
        tokens: List[str] = _TOKEN_RE.findall(text.lower())

        for token in tokens:
            self._add_feature(vec, f"w:{token}", weight=1.5)
            if len(token) >= 3:
                for i in range(len(token) - 2):
                    self._add_feature(vec, f"c:{token[i:i + 3]}", weight=0.4)

        for i in range(len(tokens) - 1):
            self._add_feature(vec, f"b:{tokens[i]}_{tokens[i + 1]}", weight=1.0)

        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two 1D vectors."""
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def build_embedding_provider(provider_name: str, model_name: str) -> EmbeddingProvider:
    """Create the configured embedding provider, falling back explicitly if unavailable."""
    normalized = provider_name.strip().lower()
    if normalized == "hash":
        logger.warning(
            "Using HashEmbeddingProvider (lightweight n-gram fallback, not neural embeddings)."
        )
        return HashEmbeddingProvider()

    try:
        logger.info("Loading sentence-transformers model '%s'...", model_name)
        return SentenceTransformerEmbeddingProvider(model_name=model_name)
    except Exception as exc:
        logger.warning(
            "Could not load sentence-transformers (%s). Falling back to HashEmbeddingProvider "
            "(lightweight n-gram cosine similarity; not equivalent to neural semantic embeddings).",
            exc.__class__.__name__,
        )
        return HashEmbeddingProvider()
