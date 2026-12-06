"""Embedding provider abstraction with deterministic local and optional Ollama support."""

import hashlib
import math
import re
from typing import Protocol

import httpx

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class EmbeddingProvider(Protocol):
    """Interface for generating vector embeddings for text chunks and queries."""

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class LocalHashEmbeddingProvider:
    """Zero-dependency, deterministic L2-normalized feature-hash embedding (128-dim)."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec

        # Unigrams + bigrams for robust technical term matching
        features = list(tokens) + [
            f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
        ]
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 1e-12:
            vec = [round(v / norm, 6) for v in vec]
        return vec

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of strings deterministically."""
        return [self._embed_one(t) for t in texts]


class OllamaEmbeddingProvider:
    """Optional Ollama embedding provider via local HTTP API."""

    def __init__(self, base_url: str, model: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Request embeddings from Ollama /api/embeddings."""
        results: list[list[float]] = []
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for text in texts:
                resp = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": self.model, "prompt": text},
                )
                resp.raise_for_status()
                results.append(list(resp.json()["embedding"]))
        return results


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))
